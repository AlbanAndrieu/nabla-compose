#!/usr/bin/env bash
# ntopng time series in InfluxDB (ntopng Community speaks the InfluxDB 1.x API): bucket "ntopng"
# (30 days), DBRP ntopng/autogen and a v1 user "ntopng" limited to that bucket, whose password
# is NTOPNG_INFLUXDB_PASSWORD of the ntopng runtime secret (scripts/ntopng/control.sh apply, then
# scripts/secrets/materialize_runtime.py --app ntopng). apps/ntopng/entrypoint.sh switches the
# ntopng driver to InfluxDB when that password is present.
#
# Usage on TrueNAS (canonical checkout):
#   sudo bash scripts/truenas/bootstrap-ntopng-influxdb.sh --check
#   sudo INFLUXDB_ADMIN_TOKEN=... bash scripts/truenas/bootstrap-ntopng-influxdb.sh --apply
# Neither the token nor the password is ever printed or put on a command line.
set -euo pipefail

MODE="${1:---check}"
INFLUX_HOST="${NTOPNG_INFLUX_HOST:-http://127.0.0.1:31055}"
INFLUX_ORG="${NTOPNG_INFLUX_ORG:-nabla}"
BUCKET=ntopng
USERNAME=ntopng
RETENTION_SECONDS=$((30 * 24 * 3600))
SECRET_FILE="${NTOPNG_SECRET_FILE:-/mnt/cpool/secrets/runtime/ntopng/.env.secrets}"

# shellcheck source=../lib/common.sh
source "$(dirname -- "${BASH_SOURCE[0]}")/../lib/common.sh"
# shellcheck source=../lib/secrets.sh
source "$(dirname -- "${BASH_SOURCE[0]}")/../lib/secrets.sh"

case "${MODE}" in
  --check | --apply) ;;
  *) fail "usage: sudo bash scripts/truenas/bootstrap-ntopng-influxdb.sh [--check|--apply]" ;;
esac
[[ "${EUID}" -eq 0 ]] || fail "run with sudo"
for command in curl jq base64 sed; do
  command -v "${command}" >/dev/null 2>&1 || fail "${command} is required"
done

curl -fsS --connect-timeout 3 --max-time 8 "${INFLUX_HOST}/health" | jq -e '.status == "pass"' >/dev/null ||
  fail "InfluxDB is not healthy at ${INFLUX_HOST}"

[[ -f "${SECRET_FILE}" && ! -L "${SECRET_FILE}" && "$(stat -c '%a' "${SECRET_FILE}")" == "600" ]] ||
  fail "missing or unsafe ${SECRET_FILE}; materialize nabla/prod/ntopng first"
password="$(sed -n 's/^NTOPNG_INFLUXDB_PASSWORD=//p' "${SECRET_FILE}" | tail -n 1)"
case "${password}" in
  \'*\') password=${password#\'} password=${password%\'} ;;
  \"*\") password=${password#\"} password=${password%\"} ;;
esac
[[ "${#password}" -ge 24 ]] ||
  fail "NTOPNG_INFLUXDB_PASSWORD missing or shorter than 24 characters in ${SECRET_FILE}; run scripts/ntopng/control.sh apply, then materialize ntopng"

# ntopng's own credential reads back what it writes: that is the acceptance test.
v1_query() { # INFLUXQL; prints the JSON answer
  curl -fsS --connect-timeout 3 --max-time 10 -G \
    --header @<(secrets_curl_headers Authorization "Basic $(printf '%s:%s' "${USERNAME}" "${password}" | base64 -w0)") \
    --data-urlencode "db=${BUCKET}" --data-urlencode "q=$1" "${INFLUX_HOST}/query"
}

if [[ "${MODE}" == "--check" ]]; then
  if answer="$(v1_query 'SHOW MEASUREMENTS LIMIT 5')"; then
    count="$(jq '[.results[0].series[0].values // [] | .[]] | length' <<<"${answer}")"
    printf 'NTOPNG_INFLUXDB status=OK bucket=%s user=%s measurements_sample=%s\n' "${BUCKET}" "${USERNAME}" "${count}"
    exit 0
  fi
  printf 'NTOPNG_INFLUXDB status=DRIFT (the v1 user cannot read bucket %s); run --apply\n' "${BUCKET}"
  exit 3
fi

[[ -n "${INFLUXDB_ADMIN_TOKEN:-}" ]] || fail "INFLUXDB_ADMIN_TOKEN is required for --apply and is never printed"

api() { # METHOD PATH [JSON]; the JSON goes through stdin, the token through a header file
  local data=()
  [[ $# -lt 3 ]] || data=(--header "Content-Type: application/json" --data-binary @-)
  printf '%s' "${3:-}" |
    curl -fsS --connect-timeout 3 --max-time 10 -X "$1" \
      --header @<(secrets_curl_headers Authorization "Token ${INFLUXDB_ADMIN_TOKEN}") \
      "${data[@]}" "${INFLUX_HOST}$2"
}

# InfluxDB 2.9 answers 404, not an empty list, for a bucket or legacy user that does not exist
# yet (first --apply, 29/11): 404 prints {}, any other error still fails.
lookup() { # PATH; prints the JSON answer
  local out code
  out="$(curl -sS --connect-timeout 3 --max-time 10 -w '\n%{http_code}' \
    --header @<(secrets_curl_headers Authorization "Token ${INFLUXDB_ADMIN_TOKEN}") "${INFLUX_HOST}$1")"
  code="${out##*$'\n'}"
  case "${code}" in
    200) printf '%s' "${out%$'\n'*}" ;;
    404) printf '{}' ;;
    *) fail "InfluxDB GET ${1%%\?*} failed (HTTP ${code})" ;;
  esac
}

org_id="$(api GET "/api/v2/orgs?org=${INFLUX_ORG}" | jq -r '.orgs[0].id // empty')"
[[ -n "${org_id}" ]] || fail "the admin token cannot resolve organization ${INFLUX_ORG}"

bucket_id="$(lookup "/api/v2/buckets?orgID=${org_id}&name=${BUCKET}" | jq -r '.buckets[0].id // empty')"
if [[ -z "${bucket_id}" ]]; then
  bucket_id="$(api POST /api/v2/buckets "$(jq -nc --arg o "${org_id}" --arg n "${BUCKET}" --argjson s "${RETENTION_SECONDS}" \
    '{orgID: $o, name: $n, retentionRules: [{type: "expire", everySeconds: $s}]}')" | jq -er '.id')"
  printf '✅ bucket %s created (30 days)\n' "${BUCKET}"
fi

if [[ "$(api GET "/api/v2/dbrps?orgID=${org_id}&db=${BUCKET}" | jq '.content | length')" == 0 ]]; then
  api POST /api/v2/dbrps "$(jq -nc --arg o "${org_id}" --arg b "${bucket_id}" --arg d "${BUCKET}" \
    '{orgID: $o, bucketID: $b, database: $d, retention_policy: "autogen", default: true}')" >/dev/null
  printf '✅ DBRP %s/autogen -> bucket %s\n' "${BUCKET}" "${BUCKET}"
fi

# Filter on the username here too: another legacy user must never get this password.
auth_id="$(lookup "/private/legacy/authorizations?orgID=${org_id}&token=${USERNAME}" |
  jq -r --arg u "${USERNAME}" '[.authorizations[]? | select(.token == $u)][0].id // empty')"
if [[ -z "${auth_id}" ]]; then
  auth_id="$(api POST /private/legacy/authorizations "$(jq -nc --arg o "${org_id}" --arg b "${bucket_id}" --arg u "${USERNAME}" '{
    orgID: $o, token: $u, description: "ntopng time series (v1 API)",
    permissions: [
      {action: "read", resource: {type: "buckets", id: $b, orgID: $o}},
      {action: "write", resource: {type: "buckets", id: $b, orgID: $o}}
    ]}')" | jq -er '.id')"
  printf '✅ v1 user %s created (read/write on bucket %s only)\n' "${USERNAME}" "${BUCKET}"
fi
# Always align the v1 password with the runtime secret (Vaultwarden stays the source).
api POST "/private/legacy/authorizations/${auth_id}/password" \
  "$(PW="${password}" jq -nc '{password: $ENV.PW}')" >/dev/null
printf '✅ v1 user %s password synchronized from %s\n' "${USERNAME}" "${SECRET_FILE}"
unset INFLUXDB_ADMIN_TOKEN

v1_query 'SHOW MEASUREMENTS LIMIT 1' >/dev/null || fail "the ntopng v1 user still cannot query bucket ${BUCKET}"
printf 'NTOPNG_INFLUXDB status=OK; restart ntopng so its entrypoint switches the driver to InfluxDB\n'
