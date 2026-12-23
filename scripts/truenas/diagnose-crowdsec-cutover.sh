#!/usr/bin/env bash
# shellcheck shell=bash
set -euo pipefail

MODE="${1:---check}"
case "${MODE}" in
  --runtime | --check | --accept) ;;
  -h | --help)
    cat <<'EOF'
Usage: sudo bash scripts/truenas/diagnose-crowdsec-cutover.sh [--runtime|--check|--accept]

Read-only validation for the CrowdSec Security Engine/LAPI migration to TrueNAS.
--runtime Validate only the central TrueNAS runtime: image, scenario exclusion,
          LAPI/listeners and Suricata log acquisition (pfSense retired).
--check   Pre-cutover readiness. Adds canonical credential and bouncer
          registration checks. A missing last_pull is only a warning.
--accept  Post-cutover acceptance. Requires the pfSense bouncer to have polled
          the central LAPI at least once.

No service restart, app redeploy, bouncer creation, key rotation or pfSense
mutation is performed.
EOF
    exit 0
    ;;
  *)
    printf 'ERROR: unknown mode: %s\n' "${MODE}" >&2
    exit 2
    ;;
esac
(($# <= 1)) || {
  printf 'ERROR: unexpected arguments\n' >&2
  exit 2
}

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
# shellcheck source=../lib/truenas.sh
source "${ROOT}/scripts/lib/truenas.sh"

APP_ID="${CROWDSEC_APP_ID:-crowdsec}"
SERVICE="${CROWDSEC_SERVICE:-crowdsec}"
EXPECTED_IMAGE="${CROWDSEC_EXPECTED_IMAGE:-crowdsecurity/crowdsec:v1.8.3@sha256:37c8e8120838a18e1e27e1cd175764018143121972f3934ae801129fcc3c3c42}"
SECRET_FILE="${CROWDSEC_SECRET_FILE:-/mnt/cpool/secrets/runtime/crowdsec/.env.secrets}"
LAPI_HOST="${CROWDSEC_LAPI_BIND_ADDRESS:-172.17.0.24}"
LAPI_PORT="${CROWDSEC_LAPI_PORT:-8084}"
METRICS_HOST="${CROWDSEC_METRICS_BIND_ADDRESS:-172.17.0.24}"
METRICS_PORT="${CROWDSEC_METRICS_PORT:-6060}"
DISABLED_SCENARIO="firewallservices/pf-scan-multi_ports"
BOUNCER_NAME="${CROWDSEC_BOUNCER_NAME:-PFSENSE_FIREWALL}"
PFSENSE_BOUNCER_IP="${CROWDSEC_PFSENSE_BOUNCER_IP:-172.17.0.1}"
CUTOVER_REQUIRED=true
[[ "${MODE}" == "--runtime" ]] && CUTOVER_REQUIRED=false

failures=0
warnings=0

ok() { printf 'OK: %s\n' "$*"; }
warn() { warnings=$((warnings + 1)); printf 'WARNING: %s\n' "$*" >&2; }
error() { failures=$((failures + 1)); printf 'ERROR: %s\n' "$*" >&2; }

for command in curl docker jq midclt ss stat grep timeout sed awk tail; do
  command -v "${command}" >/dev/null 2>&1 || {
    printf 'ERROR: required command missing: %s\n' "${command}" >&2
    exit 2
  }
done

truenas_repo_provenance "${ROOT}"

printf '==> TrueNAS CrowdSec app\n'
app_state="$(truenas_app_state "${APP_ID}")"
printf 'crowdsec_app_state=%s\n' "${app_state}"
[[ "${app_state}" == "RUNNING" ]] || error "TrueNAS App ${APP_ID} must be RUNNING before cutover"

container_id="$(truenas_compose_container_id "${APP_ID}" "${SERVICE}")"
if [[ -z "${container_id}" ]]; then
  error "CrowdSec Compose container is missing"
else
  runtime_status="$(docker inspect "${container_id}" --format '{{.State.Status}}' 2>/dev/null || true)"
  runtime_health="$(docker inspect "${container_id}" --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' 2>/dev/null || true)"
  runtime_image="$(docker inspect "${container_id}" --format '{{.Config.Image}}' 2>/dev/null || true)"
  printf 'crowdsec_container_id=%s status=%s health=%s image=%s\n' \
    "${container_id:0:12}" "${runtime_status:-unknown}" "${runtime_health:-unknown}" "${runtime_image:-unknown}"
  [[ "${runtime_status}" == "running" ]] || error "CrowdSec container is not running"
  [[ "${runtime_health}" == "healthy" ]] ||
    error "CrowdSec container health is ${runtime_health:-unknown}; expected healthy"
  [[ "${runtime_image}" == "${EXPECTED_IMAGE}" ]] || error "CrowdSec runtime image is ${runtime_image:-unknown}; expected ${EXPECTED_IMAGE}"

  disabled_scenarios="$(docker inspect "${container_id}" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | sed -n 's/^DISABLE_SCENARIOS=//p' | tail -n 1)"
  case " ${disabled_scenarios} " in
    *" ${DISABLED_SCENARIO} "*) ok "problematic scenario disabled in runtime environment: ${DISABLED_SCENARIO}" ;;
    *) error "runtime does not disable ${DISABLED_SCENARIO}" ;;
  esac

  if timeout 12 docker exec "${container_id}" cscli lapi status >/dev/null 2>&1; then
    ok "central CrowdSec LAPI responds inside the container"
  else
    error "central CrowdSec LAPI status failed"
  fi

  if timeout 12 docker exec "${container_id}" sh -c 'test ! -e /etc/crowdsec/scenarios/pf-scan-multi_ports.yaml'; then
    ok "pf-scan-multi_ports scenario file is absent after container bootstrap"
  else
    error "pf-scan-multi_ports scenario is still installed in the central engine"
  fi
fi

printf '\n==> LAN-only listeners\n'
if ss -ltnH | awk -v endpoint="${LAPI_HOST}:${LAPI_PORT}" '$4 == endpoint {found=1} END {exit !found}'; then
  ok "LAPI listener is bound to ${LAPI_HOST}:${LAPI_PORT}"
else
  error "expected LAPI listener missing on ${LAPI_HOST}:${LAPI_PORT}"
fi
if ss -ltnH | awk -v endpoint="${METRICS_HOST}:${METRICS_PORT}" '$4 == endpoint {found=1} END {exit !found}'; then
  ok "metrics listener is bound to ${METRICS_HOST}:${METRICS_PORT}"
else
  warn "expected CrowdSec metrics listener missing on ${METRICS_HOST}:${METRICS_PORT}"
fi

printf '\n==> Cutover credential readiness\n'
if [[ "${CUTOVER_REQUIRED}" != true ]]; then
  printf 'crowdsec_cutover_credentials=deferred_runtime_only\n'
elif [[ ! -r "${SECRET_FILE}" ]]; then
  error "pfSense bouncer secret file is missing or unreadable: ${SECRET_FILE}"
else
  secret_mode="$(stat -c '%a' "${SECRET_FILE}" 2>/dev/null || true)"
  printf 'crowdsec_secret_file=%s mode=%s\n' "${SECRET_FILE}" "${secret_mode:-unknown}"
  [[ "${secret_mode}" == "600" ]] ||
    error "CrowdSec secret file must be mode 0600"
  if grep -Eq '^BOUNCER_KEY_PFSENSE_FIREWALL=.+$' "${SECRET_FILE}"; then
    ok "pfSense bouncer credential is present (value redacted)"
  else
    error "BOUNCER_KEY_PFSENSE_FIREWALL is missing or empty"
  fi
fi

printf '\n==> Log acquisition\n'
# pfSense was retired on 18/11/2026: its Loki stream is gone and must not be configured.
if [[ -n "${container_id:-}" ]]; then
  acquisition="$(timeout 12 docker exec "${container_id}" cat /etc/crowdsec/acquis.d/security.yaml 2>/dev/null || true)"
  if [[ -z "${acquisition}" ]]; then
    error "CrowdSec runtime acquisition is unreadable"
  elif grep -qi 'pfsense' <<<"${acquisition}"; then
    error "CrowdSec runtime still acquires the retired pfSense stream; redeploy the App"
  elif grep -q '/logs/suricata/eve.json' <<<"${acquisition}"; then
    ok "CrowdSec runtime acquires Suricata events and no retired pfSense stream"
  else
    error "CrowdSec runtime does not acquire Suricata events"
  fi
fi

crowdsec_metrics_probe="$(mktemp)"
trap 'rm -f "${crowdsec_metrics_probe:-}"' EXIT
if curl --silent --show-error --connect-timeout 4 --max-time 10 \
  --output "${crowdsec_metrics_probe}" \
  "http://${METRICS_HOST}:${METRICS_PORT}/metrics" 2>/dev/null &&
  grep -Eq '^cs_filesource_hits_total\{.*suricata.*\} [1-9]' "${crowdsec_metrics_probe}"; then
  ok "CrowdSec has read Suricata events since its start"
else
  warn "no Suricata event read since the CrowdSec start; NOT_VERIFIED, check eve.json freshness"
fi

printf '\n==> Central decisions\n'
if [[ -n "${container_id:-}" ]]; then
  decisions_json="$(timeout 12 docker exec "${container_id}" cscli decisions list -o json 2>/dev/null || true)"
  decisions_count="$(jq 'if type == "array" then length else 0 end' <<<"${decisions_json:-[]}" 2>/dev/null || printf '0')"
  printf 'crowdsec_active_decisions=%s\n' "${decisions_count}"
  if [[ "${decisions_count}" =~ ^[0-9]+$ ]] && ((decisions_count > 0)); then
    ok "central LAPI exposes ${decisions_count} active decision(s)"
  else
    warn "central LAPI currently exposes no active decisions; workstation PF tables may legitimately be empty"
  fi
fi

printf '\n==> Central LAPI bouncer registration\n'
if [[ "${CUTOVER_REQUIRED}" != true ]]; then
  printf 'crowdsec_bouncer_registration=deferred_runtime_only\n'
elif [[ -n "${container_id:-}" ]]; then
  bouncer_json="$(timeout 12 docker exec "${container_id}" cscli bouncers list -o json 2>/dev/null || true)"
  bouncer_count="$(jq --arg name "${BOUNCER_NAME}" '[.[]? | select(.name == $name)] | length' <<<"${bouncer_json:-[]}" 2>/dev/null || printf '0')"
  if [[ "${bouncer_count}" == "1" ]]; then
    bouncer_status="$(jq -r --arg name "${BOUNCER_NAME}" '.[] | select(.name == $name) | "name=\(.name) ip=\(.ip_address // "<none>") last_pull=\(.last_pull // "<none>")"' <<<"${bouncer_json}")"
    printf 'crowdsec_bouncer_%s\n' "${bouncer_status}"
    last_pull="$(jq -r --arg name "${BOUNCER_NAME}" '.[] | select(.name == $name) | (.last_pull // "")' <<<"${bouncer_json}")"
    if [[ -n "${last_pull}" ]]; then
      printf 'crowdsec_bouncer_last_pull_provenance=NOT_VERIFIED\n'
      warn "central registration has last_pull, but a credential preflight may set it; verify a post-cutover pfSense-origin pull and PF remediation separately"
      ok "central bouncer registration has at least one authenticated LAPI read"
    else
      # Base registration may remain untouched when the firewall bouncer
      # polls through the IP-suffixed registration. Do not fail acceptance
      # until the separate pfSense-origin record has been evaluated.
      warn "base bouncer registration has no pull; checking IP-suffixed pfSense firewall registration independently"
    fi
  else
    error "expected exactly one ${BOUNCER_NAME} bouncer registration, found ${bouncer_count}"
  fi

  # A TrueNAS curl credential preflight updates the base registration's
  # last_pull. Only a separate IP-suffixed registration with the pfSense LAN
  # source and firewall-bouncer User-Agent can attest a pfSense-origin read.
  pfsense_bouncer_name="${BOUNCER_NAME}@${PFSENSE_BOUNCER_IP}"
  pfsense_pull="$(jq -r --arg name "${pfsense_bouncer_name}" \
    '[.[]? | select(.name == $name) | (.last_pull // "")] |
     if length == 1 then .[0] else "" end' <<<"${bouncer_json:-[]}" 2>/dev/null || true)"
  printf 'crowdsec_pfsense_bouncer_name=%s last_pull=%s\n' \
    "${pfsense_bouncer_name}" "${pfsense_pull:-<none>}"
  if jq -e --arg name "${pfsense_bouncer_name}" \
    --arg ip "${PFSENSE_BOUNCER_IP}" \
    '[.[]? | select(.name == $name
       and .ip_address == $ip
       and .type == "crowdsec-firewall-bouncer"
       and .revoked == false
       and (.last_pull // "") != "")] | length == 1' \
    <<<"${bouncer_json:-[]}" >/dev/null 2>&1; then
    printf 'crowdsec_pfsense_bouncer_pull_provenance=LAN_IP_AND_FIREWALL_USER_AGENT_OBSERVED\n'
    ok "pfSense-origin firewall bouncer polled central LAPI (PF decision application not yet verified)"
  elif [[ "${MODE}" == "--accept" ]]; then
    printf 'crowdsec_pfsense_bouncer_pull_provenance=NOT_VERIFIED\n'
    error "pfSense-origin bouncer pull not proven; check revoked=false, IP, client type and last_pull (curl probe is insufficient)"
  else
    printf 'crowdsec_pfsense_bouncer_pull_provenance=NOT_VERIFIED\n'
    warn "pfSense-origin bouncer pull not yet proven; expected before cutover"
  fi
fi

printf '\nCrowdSec cutover summary: failures=%s warnings=%s mode=%s\n' "${failures}" "${warnings}" "${MODE}"
((failures == 0))
