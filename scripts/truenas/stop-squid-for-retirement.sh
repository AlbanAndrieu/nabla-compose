# shellcheck shell=bash
# Reversible stop only. Never delete App, images, volumes or ZFS data.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"
# shellcheck source=../lib/truenas.sh
source "${SCRIPT_DIR}/../lib/truenas.sh"
MODE="${1:---check}"
[[ "$#" -le 1 && ( "${MODE}" == --check || "${MODE}" == --apply ) ]] || fail "usage: stop-squid-for-retirement.sh [--check|--apply]"
[[ "${AGENT_EXECUTION_MODE:-offline}" == workstation && "${EUID}" -eq 0 ]] || fail "requires approved connected workstation mode and root on TrueNAS"
[[ "${ROOT}" == /mnt/cpool/compose/nabla-compose ]] || fail "requires canonical checkout"
truenas_repo_provenance "${ROOT}"

app_state() {
  truenas_app_query_by_id squid | jq -er '
    if type != "array" then error("invalid inventory")
    elif length == 0 then "MISSING"
    elif length == 1 and .[0].id == "squid" and (.[0].state == "STOPPED" or .[0].state == "RUNNING") then .[0].state
    elif length == 1 and .[0].id == "squid" then "REVIEW"
    else error("ambiguous inventory") end'
}

python3 "${SCRIPT_DIR}/plan-squid-retirement.py"
state="$(app_state)"
printf 'Squid App state=%s; consumers and resource gain NOT_VERIFIED by this script\n' "${state}"
[[ "${MODE}" == --apply ]] || exit 0

[[ "${NABLA_RUNTIME_CHANGE_APPROVED:-}" == yes &&
   "${NABLA_SQUID_CONSUMERS_REVIEWED:-}" == yes &&
   "${NABLA_SQUID_ROLLBACK_VERIFIED:-}" == yes ]] ||
  fail "review private consumer evidence, resource baseline and rollback first"
# shellcheck source=operational-profile-guard.sh
source "${SCRIPT_DIR}/operational-profile-guard.sh"
nabla_profile_guard_legacy_mutation "${SCRIPT_DIR}" || fail "profile guard refused Squid stop"
python3 "${SCRIPT_DIR}/plan-squid-retirement.py" --require-disabled >/dev/null ||
  fail "disable catalogue and restart paths in a reviewed commit first"
state="$(app_state)"
case "${state}" in
  RUNNING)
    midclt call -j app.stop squid >/dev/null 2>&1 || fail "Squid stop failed; inspect private middleware job"
    ;;
  STOPPED) ;;
  *) fail "Squid must be installed and in a known stable state" ;;
esac
[[ "$(app_state)" == STOPPED ]] || fail "Squid stop not confirmed"
printf 'STOPPED: Squid only; App, images and data preserved. Verify no restart and dependent health independently.\n'
