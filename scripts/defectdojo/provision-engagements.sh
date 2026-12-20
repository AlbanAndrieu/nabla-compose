#!/usr/bin/env bash
# DefectDojo products and engagements as code (check, then apply).
#
# Desired state: config/security/defectdojo-engagements.json. check only reads
# and exits 3 on drift; apply creates what is missing (product, engagement) and
# lists the import user on the product (authorized_users, through the Django ORM
# on TrueNAS: open-source DefectDojo 3.4 has no API for it). It never modifies or
# deletes an existing object. apply authenticates as the admin (nabla/prod/defectdojo
# DD_ADMIN_USER and DD_ADMIN_PASSWORD, HTTP Basic through a curl config on a file
# descriptor: no secret is ever in an argv or printed). The ids it prints are not
# secrets. An engagement that declares importEnv and engagementId in the config is
# then imported without exporting that variable; the script exits 3 if the declared
# id is not the live one. Others: DEFECTDOJO_<REPO>_ENGAGEMENT_ID on TrueNAS.
#
# Usage (Vaultwarden unlocked, TrueNAS ControlMaster open):
#   bw-session run scripts/defectdojo/provision-engagements.sh check
#   bw-session run scripts/defectdojo/provision-engagements.sh apply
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
CONFIG="${DEFECTDOJO_ENGAGEMENTS_CONFIG:-${ROOT}/config/security/defectdojo-engagements.json}"
DD_URL="${DEFECTDOJO_URL:-http://172.17.0.24:31085}"
SSH_HOST="${TRUENAS_SSH_HOST:-truenas}"
SAFE='^[A-Za-z0-9][A-Za-z0-9 ._()-]*$'
DRIFT=0
STALE=0

die() {
  echo "❌ $*" >&2
  exit 1
}

[[ -n "${BW_SESSION:-}" ]] || die "unlock Vaultwarden first (BW_SESSION is empty; use bw-session run)"
jq -e '.schemaVersion == 1' "${CONFIG}" >/dev/null || die "unsupported config schema"

# Names reach the Django shell through a heredoc: keep them to a safe alphabet.
while IFS= read -r name; do
  [[ "${name}" =~ ${SAFE} ]] || die "unsafe name in ${CONFIG}: ${name}"
done < <(jq -r '.productType, .importUser, (.products[] | .name, (.engagements[].name))' "${CONFIG}")

# DefectDojo API (LAN only). Credentials go through a curl config on a file
# descriptor and the JSON body through stdin: neither is ever in an argv.
api() { # METHOD PATH [JSON]; sets API_CODE and API_BODY
  local out data=()
  [[ $# -lt 3 ]] || data=(--data-binary @-)
  out="$(printf '%s' "${3:-}" |
    curl -sS --noproxy '*' -m 30 -K <(printf '%s\n' "${ADMIN}") -X "$1" \
      -H 'Content-Type: application/json' "${data[@]}" \
      -w '\n%{http_code}' "${DD_URL}$2")" || die "curl $1 $2 failed (exit $?)"
  API_CODE="${out##*$'\n'}"
  API_BODY="${out%$'\n'*}"
}

# Whether the import user is listed on the product (granted first when GRANT=True).
importer_listed() { # PRODUCT_NAME True|False
  local out
  # shellcheck disable=SC2087 # names expand on the client on purpose: validated against SAFE above
  out="$(ssh -o BatchMode=yes "${SSH_HOST}" "sudo -n docker exec -i defectdojo-uwsgi python manage.py shell" 2>/dev/null <<PY
from dojo.models import Dojo_User, Product
user = Dojo_User.objects.get(username="${IMPORT_USER}")
product = Product.objects.get(name="$1")
if $2 and user not in product.authorized_users.all():
    product.authorized_users.add(user)
print("LISTED" if user in product.authorized_users.all() else "UNLISTED")
PY
  )" || out=ERROR
  grep -qx LISTED <<<"${out}"
}

drift() {
  DRIFT=1
  echo "DRIFT $*"
}

admin_user="$(bw_field nabla/prod/defectdojo DD_ADMIN_USER 2>/dev/null || true)"
admin_secret="$(bw_field nabla/prod/defectdojo DD_ADMIN_PASSWORD 2>/dev/null || true)"
[[ -n "${admin_user}" && -n "${admin_secret}" ]] || die "nabla/prod/defectdojo lacks the admin login"
[[ "${admin_user}${admin_secret}" != *[\"\\]* ]] || die "the admin login holds a quote or backslash"
ADMIN="user = \"${admin_user}:${admin_secret}\""
unset admin_user admin_secret

IMPORT_USER="$(jq -r '.importUser' "${CONFIG}")"
TYPE_NAME="$(jq -r '.productType' "${CONFIG}")"

api GET "/api/v2/product_types/?limit=200"
[[ "${API_CODE}" == 200 ]] || die "DefectDojo refused the admin login (HTTP ${API_CODE})"
TYPE_ID="$(jq -r --arg n "${TYPE_NAME}" '[.results[] | select(.name == $n)][0].id // empty' <<<"${API_BODY}")"
[[ -n "${TYPE_ID}" ]] || die "product type '${TYPE_NAME}' does not exist (this script never creates one)"

while IFS= read -r product; do
  pname="$(jq -r '.name' <<<"${product}")"
  api GET "/api/v2/products/?limit=500"
  [[ "${API_CODE}" == 200 ]] || die "product lookup failed (HTTP ${API_CODE})"
  pid="$(jq -r --arg n "${pname}" '[.results[] | select(.name == $n)][0].id // empty' <<<"${API_BODY}")"
  if [[ -z "${pid}" ]]; then
    drift "product ${pname} absent"
    if [[ "${MODE}" == apply ]]; then
      api POST /api/v2/products/ "$(jq -cn --argjson p "${product}" --argjson t "${TYPE_ID}" \
        '{name: $p.name, description: $p.description, prod_type: $t}')"
      [[ "${API_CODE}" == 201 ]] || die "product creation failed (HTTP ${API_CODE})"
      pid="$(jq -er '.id' <<<"${API_BODY}")"
      echo "✅ product ${pname} created id=${pid}"
    fi
  fi
  [[ -z "${pid}" ]] || echo "PRODUCT ${pname} id=${pid}"

  while IFS= read -r engagement; do
    ename="$(jq -r '.name' <<<"${engagement}")"
    eid=""
    if [[ -n "${pid}" ]]; then
      api GET "/api/v2/engagements/?product=${pid}&limit=500"
      [[ "${API_CODE}" == 200 ]] || die "engagement lookup failed (HTTP ${API_CODE})"
      eid="$(jq -r --arg n "${ename}" '[.results[] | select(.name == $n)][0].id // empty' <<<"${API_BODY}")"
    fi
    if [[ -z "${eid}" ]]; then
      drift "engagement ${ename} absent on ${pname}"
      if [[ "${MODE}" == apply ]]; then
        api POST /api/v2/engagements/ "$(jq -cn --argjson e "${engagement}" --argjson p "${pid}" \
          '{name: $e.name, description: $e.description, product: $p, engagement_type: $e.engagementType,
            status: $e.status, target_start: $e.targetStart, target_end: $e.targetEnd,
            deduplication_on_engagement: $e.deduplicationOnEngagement}')"
        [[ "${API_CODE}" == 201 ]] || die "engagement creation failed (HTTP ${API_CODE})"
        eid="$(jq -er '.id' <<<"${API_BODY}")"
        echo "✅ engagement ${ename} created id=${eid}"
      fi
    fi
    [[ -z "${eid}" ]] || echo "ENGAGEMENT ${ename} id=${eid}"
    # L'id déclaré en IaC doit être celui de l'instance : un écart fausserait l'import.
    declared="$(jq -r '.engagementId // empty' <<<"${engagement}")"
    if [[ -n "${declared}" && -n "${eid}" && "${declared}" != "${eid}" ]]; then
      STALE=1
      echo "DRIFT engagement ${ename}: engagementId ${declared} déclaré, ${eid} sur l'instance (corriger ${CONFIG##*/})"
    fi
  done < <(jq -c '.engagements[]' <<<"${product}")

  if [[ -n "${pid}" ]]; then
    grant=False
    [[ "${MODE}" != apply ]] || grant=True
    if importer_listed "${pname}" "${grant}"; then
      echo "AUTHORIZED ${IMPORT_USER} on ${pname}"
    else
      drift "${IMPORT_USER} not listed on ${pname} (or TrueNAS unreachable)"
    fi
  fi
done < <(jq -c '.products[]' "${CONFIG}")

if ((STALE)) || { ((DRIFT)) && [[ "${MODE}" == check ]]; }; then
  echo "DEFECTDOJO_ENGAGEMENTS status=DRIFT"
  exit 3
fi
echo "DEFECTDOJO_ENGAGEMENTS status=CONVERGED"
