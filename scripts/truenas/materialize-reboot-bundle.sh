#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

DEFAULT_REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
REPO_ROOT="${NABLA_REPO_ROOT:-${DEFAULT_REPO_ROOT}}"
BUNDLE_ROOT="${NABLA_REBOOT_BUNDLE_ROOT:-/mnt/cpool/tools/nabla-reboot}"
REF="HEAD"
ACTIVATE=0

usage() {
  cat <<'EOF'
usage: sudo bash scripts/truenas/materialize-reboot-bundle.sh [--ref <git-ref>] [--activate]

Builds an immutable reboot bundle from one exact Git commit, verifies it, and
optionally updates /mnt/cpool/tools/nabla-reboot/current atomically.
EOF
}

while (($#)); do
  case "$1" in
    --ref)
      shift
      [[ $# -gt 0 ]] || {
        usage >&2
        exit 2
      }
      REF="$1"
      ;;
    --activate)
      ACTIVATE=1
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      usage >&2
      exit 2
      ;;
  esac
  shift
done

require_root "run as root on TrueNAS"
require_commands git install mktemp sha256sum grep bash python3 mv awk cmp
git -C "${REPO_ROOT}" rev-parse --is-inside-work-tree >/dev/null 2>&1 ||
  fail "repository/worktree not found: ${REPO_ROOT}"

mkdir -p "${BUNDLE_ROOT}"
chmod 755 "${BUNDLE_ROOT}"

COMMIT="$(git -C "${REPO_ROOT}" rev-parse --verify "${REF}^{commit}")"
# FILES below comes from this script: an older checkout would ship a bundle without the newer gates.
git -C "${REPO_ROOT}" show "${COMMIT}:scripts/truenas/materialize-reboot-bundle.sh" |
  cmp -s - "${BASH_SOURCE[0]}" ||
  fail "this materializer differs from ${COMMIT}; run it from a checkout of that commit"
FINAL="${BUNDLE_ROOT}/${COMMIT}"
STAGE="$(mktemp -d "${BUNDLE_ROOT}/.${COMMIT}.tmp.XXXXXX")"
chmod 755 "${STAGE}"
trap 'rm -rf "${STAGE}"' EXIT

FILES=(
  catalog/generated/operator-inventory.json
  config/truenas/operational-profiles.json
  scripts/lib/common.sh
  scripts/lib/diagnostic-ui.sh
  scripts/lib/diagnostic.sh
  scripts/lib/docker.sh
  scripts/lib/probe.sh
  scripts/lib/truenas.sh
  scripts/run-diagnostic.sh
  scripts/truenas/plan-app-lifecycle-order.py
  scripts/truenas/operational_profile_state.py
  scripts/truenas/operational-profile-guard.sh
  scripts/truenas/reconcile-talos-vm-policy.sh
  scripts/truenas/migrate-docker-address-pool.sh
  scripts/truenas/check-docker-address-pool.py
  scripts/truenas/audit-docker-network-migration.sh
  scripts/truenas/audit-docker-storage-debt.sh
  scripts/truenas/preflight-host-readiness.sh
  scripts/truenas/diagnose-docker-orphan-shims.sh
  scripts/truenas/recover-app-after-docker-ghost.sh
  scripts/truenas/recovery-reboot-homelab.sh
  scripts/truenas/diagnose-csi-orphans.sh
  scripts/truenas/collect-reboot-shutdown-evidence.sh
  scripts/truenas/archive-reboot-evidence.sh
  scripts/truenas/reconcile-reboot-resume.sh
  scripts/truenas/verify-app-runtime-health.sh
  scripts/truenas/repair-opensearch-security-permissions.sh
  scripts/truenas/ensure-docker-socket-proxy-intranet.sh
  scripts/truenas/verify-pihole-dns-sync.sh
  scripts/truenas/check-homelab-services.sh
  scripts/truenas/audit-homelab-service-dependencies.py
  scripts/truenas/check-dsomm-post-reboot.py
  scripts/truenas/diagnose-pyroscope.sh
  scripts/truenas/diagnose-fastapi-integrations.py
  scripts/truenas/reboot-homelab.sh
)

materialize_file() {
  local path="$1" mode=0644 tmp
  case "${path}" in
    scripts/truenas/*.sh | scripts/truenas/*.py) mode=0755 ;;
  esac
  install -d -m 0755 "${STAGE}/$(dirname -- "${path}")"
  tmp="$(mktemp)"
  git -C "${REPO_ROOT}" show "${COMMIT}:${path}" >"${tmp}"
  install -m "${mode}" "${tmp}" "${STAGE}/${path}"
  rm -f "${tmp}"
}

validate_stage() {
  local path
  for path in "${FILES[@]}"; do
    [[ "${path}" == *.sh ]] && bash -n "${STAGE}/${path}"
  done

  python3 -m py_compile "${STAGE}/scripts/truenas/plan-app-lifecycle-order.py"
  rm -rf "${STAGE}/scripts/truenas/__pycache__"

  grep -q -- '--continue-prepare' "${STAGE}/scripts/truenas/reboot-homelab.sh" ||
    fail "materialized reboot script lacks --continue-prepare"
  grep -q -- 'recover-app-after-docker-ghost.sh' "${STAGE}/scripts/truenas/reboot-homelab.sh" ||
    fail "materialized reboot script lacks bounded Docker ghost recovery"
  grep -q -- 'audit-docker-storage-debt.sh' "${STAGE}/scripts/truenas/reboot-homelab.sh" ||
    fail "materialized reboot script lacks pre-shutdown Docker storage-debt audit"
  grep -q -- 'preflight-host-readiness.sh' "${STAGE}/scripts/truenas/reboot-homelab.sh" ||
    fail "materialized reboot script lacks host disk/network readiness preflight"
  grep -q -- 'reboot transaction is not VERIFIED' "${STAGE}/scripts/truenas/archive-reboot-evidence.sh" ||
    fail "materialized evidence archive does not require VERIFIED lifecycle state"
  grep -q -- 'READY_TO_REBOOT' "${STAGE}/scripts/truenas/recovery-reboot-homelab.sh" ||
    fail "materialized recovery reboot helper lacks READY_TO_REBOOT gate"
  grep -q -- 'resume-approved.txt' "${STAGE}/scripts/truenas/recovery-reboot-homelab.sh" ||
    fail "materialized recovery reboot helper lacks reviewed resume contract"
  grep -q -- 'build_effective_resume_plan' "${STAGE}/scripts/truenas/reboot-homelab.sh" ||
    fail "materialized reboot script lacks ordering-only resume repair"
  grep -q -- 'reconcile-reboot-resume.sh' "${STAGE}/scripts/truenas/reboot-homelab.sh" ||
    fail "materialized reboot script does not delegate resume reconciliation"
  grep -q -- 'verify-app-runtime-health.sh' "${STAGE}/scripts/truenas/reconcile-reboot-resume.sh" ||
    fail "materialized resume reconciler does not require the container health gate"
  grep -q -- 'repair-opensearch-security-permissions.sh' "${STAGE}/scripts/truenas/reconcile-reboot-resume.sh" ||
    fail "materialized resume reconciler lacks OpenSearch storage recovery"
  grep -q -- 'ensure-docker-socket-proxy-intranet.sh' "${STAGE}/scripts/truenas/reconcile-reboot-resume.sh" ||
    fail "materialized resume reconciler lacks Docker proxy network recovery"
  grep -q -- 'verify-pihole-dns-sync.sh' "${STAGE}/scripts/truenas/reconcile-reboot-resume.sh" ||
    fail "materialized resume reconciler lacks Pi-hole DNS sync acceptance"
  grep -q -- 'start_wave_phases' "${STAGE}/scripts/truenas/plan-app-lifecycle-order.py" ||
    fail "materialized lifecycle planner lacks phased startup ordering"
  grep -q -- 'sourcePath' "${STAGE}/scripts/truenas/plan-app-lifecycle-order.py" ||
    fail "materialized lifecycle planner lacks TrueNAS App ownership inference"
  grep -q -- 'catalog_to_app' "${STAGE}/scripts/truenas/plan-app-lifecycle-order.py" ||
    fail "materialized lifecycle planner does not consume service/topology runtime bindings"
  grep -q -- 'declared_lifecycle' "${STAGE}/scripts/truenas/plan-app-lifecycle-order.py" ||
    fail "materialized lifecycle planner does not consume declarative lifecycle metadata"
}

verify_bundle() {
  local bundle="$1"
  [[ -f "${bundle}/SOURCE_COMMIT" ]] || fail "bundle has no SOURCE_COMMIT: ${bundle}"
  [[ "$(cat "${bundle}/SOURCE_COMMIT")" == "${COMMIT}" ]] ||
    fail "bundle identity mismatch: ${bundle}"
  [[ -f "${bundle}/SHA256SUMS" ]] || fail "bundle has no SHA256SUMS: ${bundle}"
  (cd "${bundle}" && sha256sum --quiet -c SHA256SUMS) ||
    fail "bundle checksum mismatch: ${bundle}"
}

for path in "${FILES[@]}"; do
  materialize_file "${path}"
done
validate_stage

printf '%s\n' "${COMMIT}" >"${STAGE}/SOURCE_COMMIT"
(
  cd "${STAGE}"
  sha256sum "${FILES[@]}" >SHA256SUMS
  sha256sum --quiet -c SHA256SUMS
)

if [[ -e "${FINAL}" ]]; then
  verify_bundle "${FINAL}"
  cmp -s "${STAGE}/SHA256SUMS" "${FINAL}/SHA256SUMS" ||
    fail "existing bundle contents do not match commit ${COMMIT}; refusing silent overwrite"
  rm -rf "${STAGE}"
  trap - EXIT
  chmod 755 "${FINAL}"
  ok "verified existing immutable bundle ${FINAL}"
else
  mv "${STAGE}" "${FINAL}"
  chmod 755 "${FINAL}"
  trap - EXIT
  ok "materialized immutable bundle ${FINAL}"
fi

if ((ACTIVATE)); then
  pointer_tmp="$(mktemp "${BUNDLE_ROOT}/.current.XXXXXX")"
  printf '%s\n' "${FINAL}" >"${pointer_tmp}"
  chmod 0644 "${pointer_tmp}"
  mv "${pointer_tmp}" "${BUNDLE_ROOT}/current"
  ok "activated ${FINAL}"
fi

printf 'SOURCE_COMMIT=%s\n' "${COMMIT}"
printf 'BUNDLE=%s\n' "${FINAL}"
printf 'SCRIPT_SHA256=%s\n' \
  "$(sha256sum "${FINAL}/scripts/truenas/reboot-homelab.sh" | awk '{print $1}')"
