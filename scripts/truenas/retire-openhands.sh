#!/usr/bin/env bash
# Retire only the legacy TrueNAS App; preserve images, ix volumes and ZFS data.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"
# shellcheck source=../lib/truenas.sh
source "${SCRIPT_DIR}/../lib/truenas.sh"
MODE="${1:---check}"
[[ "$#" -le 1 && ( "${MODE}" == --check || "${MODE}" == --apply ) ]] || fail "usage: retire-openhands.sh [--check|--apply]"
[[ "${AGENT_EXECUTION_MODE:-offline}" == workstation && "${EUID}" -eq 0 ]] || fail "requires approved connected workstation mode and root on TrueNAS"
[[ "${ROOT}" == /mnt/cpool/compose/nabla-compose ]] || fail "requires canonical checkout"
[[ ! -e "${ROOT}/apps/openhands/compose.yml" ]] || fail "retirement configuration not installed"
truenas_repo_provenance "${ROOT}"

# Filter before reporting; never emit config or environment/payload values.
app_state() {
  truenas_app_query_by_id openhands | jq -er '
    if type != "array" then error("invalid inventory")
    elif length == 0 then "MISSING"
    elif length == 1 and .[0].id == "openhands" and .[0].state == "STOPPED" then "STOPPED"
    elif length == 1 and .[0].id == "openhands" then "REVIEW"
    else error("ambiguous inventory") end'
}
project_count() {
  docker ps -aq --filter label=com.docker.compose.project=ix-openhands | awk 'NF { n++ } END { print n+0 }'
}
state="$(app_state)"
count="$(project_count)"
printf 'legacy App=%s; project containers=%s; data/images/ix volumes preserved\n' "${state}" "${count}"
if [[ "${MODE}" == --check ]]; then
  exit 0
fi
[[ "${NABLA_RUNTIME_CHANGE_APPROVED:-}" == yes && "${NABLA_OPENHANDS_BACKUP_VERIFIED:-}" == yes ]] || fail "review check and verify retained recovery data before apply"
# shellcheck source=operational-profile-guard.sh
source "${SCRIPT_DIR}/operational-profile-guard.sh"
nabla_profile_guard_legacy_mutation "${SCRIPT_DIR}" || fail "profile guard refused retirement"
state="$(app_state)"
if [[ "${state}" == STOPPED ]]; then
  # Deliberately never stop a running App or delete storage/images.
  midclt call -j app.delete openhands '{"remove_images": false, "remove_ix_volumes": false}' >/dev/null 2>&1 || fail "app.delete failed; review middleware job privately"
elif [[ "${state}" != MISSING ]]; then
  fail "legacy App must be STOPPED; no automatic stop"
fi
[[ "$(app_state)" == MISSING && "$(project_count)" == 0 ]] || fail "residual App/project containers require manual review; never prune"
printf 'RETIREMENT_CHECK: legacy App absent and project containers absent; inspect retained storage and orphan sandboxes separately\n'
