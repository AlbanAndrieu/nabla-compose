#!/usr/bin/env bash
# ntopng control identities and configuration as code (check, then apply).
#
# Two administrator users, each with its own API token: ntopng's MCP endpoint and
# every REST write require administrator. A third, unprivileged, only reads:
#   - nabla-control: OpenTofu (infrastructure/ntopng) and API scripts,
#     Vaultwarden nabla/prod/ntopng-control, NTOPNG_CONTROL_TOKEN;
#   - nabla-mcp: the LiteLLM MCP gateway (scripts/litellm/mcp-gateway.sh, read-only
#     tool list), Vaultwarden nabla/prod/ntopng-mcp, NTOPNG_MCP_TOKEN;
#   - nabla-exporter (unprivileged, LAN networks only): apps/ntopng ntopng-exporter,
#     Vaultwarden nabla/prod/ntopng-exporter, NTOPNG_EXPORTER_TOKEN (runtime NTOPNG_TOKEN).
# apply creates a missing user with the admin password of nabla/prod/ntopng (the
# new user's own random password is never kept: its token is the credential),
# mints a token when Vaultwarden has none or ntopng rejects it, stores it straight
# into Vaultwarden, then applies infrastructure/ntopng with the nabla-control token.
# It also keeps NTOPNG_INFLUXDB_PASSWORD in nabla/prod/ntopng (InfluxDB time series, see
# scripts/truenas/bootstrap-ntopng-influxdb.sh) and a syslog endpoint: alerts go to Alloy (:1514),
# then the Loki ruler, Alertmanager and Apprise, like every other alert (H05, one path). The
# former direct Slack endpoint is removed.
# No value is ever printed, and none reaches a command line.
#
# Usage (owner terminal: Vaultwarden unlocked, Garage state keys exported):
#   scripts/ntopng/control.sh check
#   scripts/ntopng/control.sh apply
set -euo pipefail

MODE="${1:-}"
case "${MODE}" in
  check | apply) ;;
  *)
    echo "usage: $0 check|apply" >&2
    exit 2
    ;;
esac

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=scripts/mcp/lib.sh
source "${ROOT}/scripts/mcp/lib.sh"
# Fixed TrueNAS ntopng: an inherited URL must not redirect the admin credential.
NTOPNG_URL=http://172.17.0.24:31080
SYSLOG_ENDPOINT=nabla-syslog
SYSLOG_RECIPIENT=nabla-syslog-alerts
# RFC 5424 (app_name ntopng) to the Alloy listener of apps/grafana/config/alloy.alloy.
SYSLOG_HOST=172.17.0.24
SYSLOG_PORT=1514
LEGACY_SLACK_ENDPOINT=nabla-slack
LOKI_URL=http://172.17.0.24:3100
IMPORT=("python3" "${ROOT}/scripts/secrets/import_env_to_bitwarden.py" --manifest "${ROOT}/config/secrets/manifest.json")
# user|manifest app|Vaultwarden item|field (also the importEnv name)|role|allowed networks
IDENTITIES=(
  "nabla-control|ntopng-control|nabla/prod/ntopng-control|NTOPNG_CONTROL_TOKEN|administrator|0.0.0.0/0,::/0"
  "nabla-mcp|ntopng-mcp|nabla/prod/ntopng-mcp|NTOPNG_MCP_TOKEN|administrator|0.0.0.0/0,::/0"
  "nabla-exporter|ntopng-exporter|nabla/prod/ntopng-exporter|NTOPNG_EXPORTER_TOKEN|unprivileged|172.17.0.0/24,10.200.0.0/16"
)

die() {
  echo "❌ $*" >&2
  exit 1
}

[[ -n "${BW_SESSION:-}" ]] || die "unlock Vaultwarden in this terminal first (BW_SESSION is empty)"
# A stale BW_SESSION (vault locked since) made every bw_field fail as "has no <field>" (29/11).
[[ "$(bw status 2>/dev/null | jq -r .status)" == unlocked ]] ||
  die "Vaultwarden is locked: export BW_SESSION=\"\$(bw unlock --raw)\" in this terminal, then retry"
# A stale local cache hid NTOPNG_INFLUXDB_PASSWORD stored by another terminal, and apply then
# generated a new one that --update-existing would have written over the vault item (29/11).
bw sync >/dev/null || die "bw sync failed: the local Vaultwarden cache may be stale"

# ntopng REST API (LAN only). The credential goes through a curl config on a file
# descriptor and the JSON body through stdin: neither is ever in an argv.
api() { # CURL_AUTH_LINE METHOD PATH [JSON]; sets API_CODE, API_BODY and API_OK
  local out data=()
  [[ $# -lt 4 ]] || data=(--data-binary @-)
  out="$(printf '%s' "${4:-}" |
    curl -sS --noproxy '*' -K <(printf '%s\n' "$1") -X "$2" \
      -H 'Content-Type: application/json' "${data[@]}" \
      -w '\n%{http_code}' "${NTOPNG_URL}$3")" || die "curl $2 $3 failed (exit $?)"
  API_CODE="${out##*$'\n'}"
  API_BODY="${out%$'\n'*}"
  API_OK=false
  if [[ "${API_CODE}" == 200 ]] && jq -e '.rc == 0' <<<"${API_BODY}" >/dev/null 2>&1; then API_OK=true; fi
}

token_auth() { printf 'header = "Authorization: Token %s"' "$1"; }

tofu_run() { # terragrunt arguments
  local token key secret lan=172.17.0.24,.int.albandrieu.com
  token="$(bw_field nabla/prod/ntopng-control NTOPNG_CONTROL_TOKEN)" || die "nabla/prod/ntopng-control has no NTOPNG_CONTROL_TOKEN"
  # Garage state keys: the exported ones win, else Vaultwarden (as in terraform/nexus).
  key="${GARAGE_OPENTOFU_AWS_ACCESS_KEY_ID:-}" secret="${GARAGE_OPENTOFU_AWS_SECRET_ACCESS_KEY:-}"
  if [[ -z "${key}" || -z "${secret}" ]]; then
    key="$(bw_field nabla/prod/infrastructure-bootstrap AWS_ACCESS_KEY_ID)" || die "no Garage state key"
    secret="$(bw_field nabla/prod/infrastructure-bootstrap AWS_SECRET_ACCESS_KEY)" || die "no Garage state secret"
  fi
  # ntopng and the Garage state backend (s3.int) are LAN-only: bypass any shell proxy.
  TF_VAR_ntopng_token="${token}" GARAGE_OPENTOFU_AWS_ACCESS_KEY_ID="${key}" GARAGE_OPENTOFU_AWS_SECRET_ACCESS_KEY="${secret}" \
    NO_PROXY="${lan},${NO_PROXY:-}" no_proxy="${lan},${no_proxy:-}" \
    bash "${ROOT}/scripts/infra/terragrunt-safe.sh" infrastructure/ntopng "$@"
}

# OpenTofu never diffs ntopng answers (ignore_all_server_changes): read every value of
# terraform/ntopng/settings.json back and list the objects whose live value differs.
live_drift() { # CONTROL_TOKEN; sets DRIFTED
  local auth key want check settings="${ROOT}/terraform/ntopng/settings.json"
  auth="$(token_auth "$1")"
  DRIFTED=()
  api "${auth}" GET /lua/rest/v2/get/ntopng/get_preferences.lua
  [[ "${API_OK}" == true ]] || die "reading ntopng preferences failed (HTTP ${API_CODE})"
  while IFS=$'\t' read -r key want; do
    jq -e --arg k "${key}" --arg v "${want}" '(.rsp[$k] | tostring) == $v' <<<"${API_BODY}" >/dev/null ||
      DRIFTED+=("restapi_object.alert_preference[\"${key}\"]")
  done < <(jq -r '.alert_preferences | to_entries[] | [.key, .value.value] | @tsv' "${settings}")
  while read -r check; do
    api "${auth}" GET "/lua/rest/v2/get/checks/check_config.lua?check_subdir=flow&script_key=${check}"
    [[ "${API_OK}" == true ]] || die "reading flow check ${check} failed (HTTP ${API_CODE})"
    jq -e '.rsp.hooks.all.enabled == false' <<<"${API_BODY}" >/dev/null ||
      DRIFTED+=("restapi_object.disabled_flow_check[\"${check}\"]")
  done < <(jq -r '.disabled_flow_checks[]' "${settings}")
}

read_state() {
  local row user item field role probe token
  ADMIN_PW="$(bw_field nabla/prod/ntopng NTOPNG_ADMIN_PASSWORD 2>/dev/null)" || die "nabla/prod/ntopng has no NTOPNG_ADMIN_PASSWORD"
  [[ "${ADMIN_PW}" != *[\"\\]* ]] || die "NTOPNG_ADMIN_PASSWORD holds a quote or backslash; regenerate it"
  ADMIN_AUTH="user = \"admin:${ADMIN_PW}\""
  # Administrator-only endpoint: a token that reads it is valid and administrator.
  api "${ADMIN_AUTH}" GET /lua/rest/v2/get/ntopng/users.lua
  [[ "${API_OK}" == true ]] || die "ntopng refuses the Vaultwarden admin password (HTTP ${API_CODE})"
  USERS="${API_BODY}"
  STATES=()
  for row in "${IDENTITIES[@]}"; do
    IFS='|' read -r user _ item field role _ <<<"${row}"
    # users.lua is administrator-only: an unprivileged token is probed on a read it may do.
    probe=/lua/rest/v2/get/ntopng/users.lua
    [[ "${role}" == administrator ]] || probe=/lua/rest/v2/get/ntopng/interfaces.lua
    state=absent
    if jq -e --arg u "${user}" '.rsp | has($u)' <<<"${USERS}" >/dev/null; then state="no-token"; fi
    token="$(bw_field "${item}" "${field}" 2>/dev/null)" || token=""
    if [[ "${state}" != absent && -n "${token}" ]]; then
      api "$(token_auth "${token}")" GET "${probe}"
      if [[ "${API_OK}" == true ]]; then state=ok; else state="token-rejected"; fi
    fi
    STATES+=("${state}")
  done
  CONFIG=no-token
  DRIFTED=()
  if bw_field nabla/prod/ntopng-control NTOPNG_CONTROL_TOKEN >/dev/null 2>&1; then
    local rc=0
    tofu_run plan -detailed-exitcode -input=false -lock=false >/dev/null 2>&1 || rc=$?
    case "${rc}" in
      0) CONFIG=ok ;;
      2) CONFIG=drift ;;
      *) CONFIG=error ;;
    esac
    # IDENTITIES[0] is nabla-control: only a token ntopng accepts can read the values back.
    if [[ "${STATES[0]}" == ok ]]; then
      live_drift "$(bw_field nabla/prod/ntopng-control NTOPNG_CONTROL_TOKEN)"
      [[ ${#DRIFTED[@]} -eq 0 || "${CONFIG}" == error ]] || CONFIG=drift
    fi
  fi
  # Password of ntopng's InfluxDB v1 user (time series, scripts/truenas/bootstrap-ntopng-influxdb.sh).
  INFLUX=absent
  if bw_field nabla/prod/ntopng NTOPNG_INFLUXDB_PASSWORD >/dev/null 2>&1; then INFLUX=ok; fi
  read_notifications
}

# Notifications, matched by name in the exported configuration. Sets SYSLOG (absent,
# no-recipient, ok), SYSLOG_ENDPOINT_ID, SLACK (absent or present), SLACK_ENDPOINT_ID and POOLS.
read_notifications() {
  api "${ADMIN_AUTH}" GET /lua/rest/v2/export/notifications/config.lua
  [[ "${API_CODE}" == 200 ]] || die "reading ntopng notifications failed (HTTP ${API_CODE})"
  local endpoint
  endpoint_of() {
    jq -c --arg n "$1" '[.. | objects | select(.endpoint_conf_name? == $n and has("endpoint_id"))][0] // empty
      | {id: .endpoint_id, recipients: [.recipients[]?.recipient_name]}' <<<"${API_BODY}"
  }
  # The recipient covers the host pools of the built-in alert store recipient (all pools).
  POOLS="$(jq -r '[.. | objects | select(.recipient_name? == "builtin_recipient_alert_store_db")
    | .host_pools[]?] | unique | join(",")' <<<"${API_BODY}")"
  SLACK=absent SLACK_ENDPOINT_ID=
  endpoint="$(endpoint_of "${LEGACY_SLACK_ENDPOINT}")"
  if [[ -n "${endpoint}" ]]; then SLACK=present SLACK_ENDPOINT_ID="$(jq -r .id <<<"${endpoint}")"; fi
  SYSLOG=absent SYSLOG_ENDPOINT_ID=
  endpoint="$(endpoint_of "${SYSLOG_ENDPOINT}")"
  [[ -n "${endpoint}" ]] || return 0
  SYSLOG_ENDPOINT_ID="$(jq -r .id <<<"${endpoint}")"
  SYSLOG=no-recipient
  if jq -e --arg r "${SYSLOG_RECIPIENT}" '.recipients | index($r)' <<<"${endpoint}" >/dev/null; then SYSLOG=ok; fi
}

# The admin UI handlers take string parameters and answer {result: {status}}, without rc.
ui_ok() { [[ "${API_CODE}" == 200 ]] && jq -e '.result.status == "OK"' <<<"${API_BODY}" >/dev/null 2>&1; }
ui_error() { jq -c '.result.error? // .rc_str? // empty' <<<"${API_BODY}" 2>/dev/null; }

report() {
  local i status=CONVERGED line="NTOPNG_CONTROL"
  for i in "${!IDENTITIES[@]}"; do
    line+=" ${IDENTITIES[i]%%|*}=${STATES[i]}"
    [[ "${STATES[i]}" == ok ]] || status=DRIFT
  done
  [[ "${CONFIG}" == ok && "${INFLUX}" == ok && "${SYSLOG}" == ok && "${SLACK}" == absent ]] || status=DRIFT
  echo "${line} opentofu=${CONFIG} live_drift=${#DRIFTED[@]} influx_password=${INFLUX} syslog=${SYSLOG} slack=${SLACK} status=${status}"
  [[ "${status}" == CONVERGED ]]
}

read_state
if [[ "${MODE}" == check ]]; then
  report || exit 3
  exit 0
fi

for i in "${!IDENTITIES[@]}"; do
  IFS='|' read -r user app item field role nets <<<"${IDENTITIES[i]}"
  if [[ "${STATES[i]}" == absent ]]; then
    body="$(PW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" jq -nc --arg u "${user}" \
      --arg r "${role}" --arg n "${nets}" '{
      username: $u, full_name: ("Nabla " + $u), password: $ENV.PW, confirm_password: $ENV.PW,
      user_role: $r, allowed_networks: $n, allowed_interface: ""}')"
    api "${ADMIN_AUTH}" POST /lua/rest/v2/add/ntopng/user.lua "${body}"
    unset body
    [[ "${API_OK}" == true ]] || die "creating ntopng user ${user} failed (HTTP ${API_CODE})"
    echo "✅ ntopng user ${user} created (${role})"
  fi
  if [[ "${STATES[i]}" != ok ]]; then
    # Without a working Vaultwarden copy, mint a new token (the old one is lost).
    api "${ADMIN_AUTH}" POST /lua/rest/v2/create/ntopng/api_token.lua "$(jq -nc --arg u "${user}" '{username: $u}')"
    [[ "${API_OK}" == true ]] || die "minting the ${user} token failed (HTTP ${API_CODE})"
    token="$(jq -er '.rsp.api_token' <<<"${API_BODY}")" || die "ntopng returned no token for ${user}"
    # export is a builtin: the token reaches the importer environment, never an argv.
    (
      export "${field}=${token}"
      exec "${IMPORT[@]}" --app "${app}" --apply --update-existing
    )
    unset token
    echo "✅ ${user} token stored in ${item}"
  fi
done

if [[ "${INFLUX}" != ok ]]; then
  # The importer requires every mandatory field of the item: the admin password goes back unchanged.
  (
    export NTOPNG_ADMIN_PASSWORD="${ADMIN_PW}"
    NTOPNG_INFLUXDB_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
    export NTOPNG_INFLUXDB_PASSWORD
    exec "${IMPORT[@]}" --app ntopng --apply --update-existing
  )
  echo "✅ NTOPNG_INFLUXDB_PASSWORD stored in nabla/prod/ntopng (materialize ntopng, then bootstrap-ntopng-influxdb.sh)"
fi

if [[ "${SYSLOG}" == absent ]]; then
  api "${ADMIN_AUTH}" POST /lua/edit_endpoint.lua "$(jq -nc --arg e "${SYSLOG_ENDPOINT}" \
    --arg h "${SYSLOG_HOST}" --arg p "${SYSLOG_PORT}" '{
      action: "add", endpoint_conf_type: "syslog", endpoint_conf_name: $e,
      syslog_alert_format: "plaintextrfc", syslog_protocol: "udp", syslog_host: $h, syslog_port: $p}')"
  ui_ok || die "creating ntopng syslog endpoint ${SYSLOG_ENDPOINT} failed (HTTP ${API_CODE}: $(ui_error))"
  echo "✅ ntopng syslog endpoint ${SYSLOG_ENDPOINT} created (${SYSLOG_HOST}:${SYSLOG_PORT}/udp)"
  read_notifications
  [[ -n "${SYSLOG_ENDPOINT_ID}" ]] || die "ntopng syslog endpoint ${SYSLOG_ENDPOINT} missing after creation"
fi

if [[ "${SYSLOG}" == no-recipient ]]; then
  # Host, interface, network and system alerts of severity error (5) and above, categories
  # security, network, system and IDS; flow alerts stay off (same scope as the former Slack one).
  api "${ADMIN_AUTH}" POST /lua/edit_notification_recipient.lua "$(jq -nc \
    --arg id "${SYSLOG_ENDPOINT_ID}" --arg r "${SYSLOG_RECIPIENT}" --arg p "${POOLS}" '{
      action: "add", endpoint_id: $id, recipient_name: $r, recipient_minimum_severity: "5",
      recipient_check_categories: "1,3,4,5", recipient_check_entities: "0,1,2,9",
      recipient_host_pools: $p, recipient_notifications_type: "alerts"}')"
  ui_ok || die "creating ntopng syslog recipient ${SYSLOG_RECIPIENT} failed (HTTP ${API_CODE}: $(ui_error))"
  echo "✅ ntopng syslog recipient ${SYSLOG_RECIPIENT} created on endpoint ${SYSLOG_ENDPOINT}"
  read_notifications
fi

# The direct Slack endpoint goes only once syslog delivery and the Loki rule that turns it into
# an alert (apps/grafana/config/loki-rules/ntopng.yml, deployed with the checkout) are live.
ruler_has_ntopng() {
  curl -sS --noproxy '*' --max-time 10 "${LOKI_URL}/loki/api/v1/rules" 2>/dev/null | grep -q 'alert: NtopngAlert'
}
if [[ "${SLACK}" == present && "${SYSLOG}" == ok ]] && ! ruler_has_ntopng; then
  echo "⏸️ Loki ruler has no NtopngAlert yet: Slack endpoint ${LEGACY_SLACK_ENDPOINT} kept until the rule is deployed"
elif [[ "${SLACK}" == present && "${SYSLOG}" == ok ]]; then
  api "${ADMIN_AUTH}" POST /lua/edit_endpoint.lua "$(jq -nc --arg id "${SLACK_ENDPOINT_ID}" '{action: "remove", endpoint_id: $id}')"
  ui_ok || die "removing ntopng Slack endpoint ${LEGACY_SLACK_ENDPOINT} failed (HTTP ${API_CODE}: $(ui_error))"
  echo "✅ ntopng direct Slack endpoint ${LEGACY_SLACK_ENDPOINT} removed"
fi

# -replace sends again the objects whose live value drifted (destroy, then create).
tofu_run apply -auto-approve -input=false "${DRIFTED[@]/#/-replace=}"
read_state
report
