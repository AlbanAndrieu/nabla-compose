#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

MODE="${1:---check}"
STATE_ROOT="${NABLA_REBOOT_STATE_ROOT:-/mnt/cpool/var/nabla/reboot}"
REPO_ROOT="${NABLA_REPO_ROOT:-/mnt/cpool/compose/nabla-compose}"
OPERATOR_USER="${NABLA_K8S_OPERATOR_USER:-albandrieu}"
CALL_TIMEOUT="${NABLA_MIDCLT_TIMEOUT_SECONDS:-180}"
APP_JOB_TIMEOUT="${NABLA_APP_JOB_TIMEOUT_SECONDS:-900}"
APP_WAIT="${NABLA_APP_START_WAIT_SECONDS:-600}"
EXTRA_RESUME_APPS="${NABLA_REBOOT_RESUME_STOPPED_APPS:-}"
PROFILE_PREVIEW="${NABLA_REBOOT_PROFILE_PREVIEW:-}"
ALLOW_BUNDLE_HOTFIX="${NABLA_REBOOT_ALLOW_BUNDLE_HOTFIX:-false}"
HOTFIX_NOTE="${NABLA_REBOOT_HOTFIX_NOTE:-}"
ACCEPTANCE_DEFERRED_APPS="${NABLA_REBOOT_DEFERRED_APPS:-${2:-}}"
ACCEPTANCE_NOTE="${NABLA_REBOOT_ACCEPTANCE_NOTE:-}"
MAX_MANIFEST_AGE="${NABLA_REBOOT_MAX_MANIFEST_AGE_SECONDS:-172800}"
AUTO_RECOVER_GHOSTS="${NABLA_REBOOT_AUTO_RECOVER_GHOSTS:-true}"
TALOS_WAIT="${NABLA_TALOS_SHUTDOWN_TIMEOUT:-15m}"
VM_START_WAIT="${NABLA_REBOOT_VM_START_WAIT_SECONDS:-600}"
VM_POLL_SECONDS="${NABLA_REBOOT_VM_POLL_SECONDS:-5}"
TALOS_ENDPOINT="${NABLA_TALOS_ENDPOINT:-172.17.0.50}"
TALOS_NODES=(172.17.0.51 172.17.0.52 172.17.0.50)
VM_NAMES=(taloscp01 taloswk01 taloswk02)

BUNDLE_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
PLANNER="${NABLA_REBOOT_PLANNER:-${SCRIPT_DIR}/plan-app-lifecycle-order.py}"
IPAM_CHECK="${NABLA_IPAM_CHECK_SCRIPT:-${SCRIPT_DIR}/migrate-docker-address-pool.sh}"
RESUME_RECONCILER="${NABLA_REBOOT_RESUME_RECONCILER:-${SCRIPT_DIR}/reconcile-reboot-resume.sh}"
ORPHAN_SHIMS="${NABLA_ORPHAN_SHIM_DIAGNOSTIC:-${SCRIPT_DIR}/diagnose-docker-orphan-shims.sh}"
GHOST_RECOVERY="${NABLA_APP_GHOST_RECOVERY_HELPER:-${SCRIPT_DIR}/recover-app-after-docker-ghost.sh}"
DOCKER_STORAGE_AUDIT="${NABLA_DOCKER_STORAGE_AUDIT:-${SCRIPT_DIR}/audit-docker-storage-debt.sh}"
HOST_READINESS="${NABLA_HOST_READINESS_CHECK:-${SCRIPT_DIR}/preflight-host-readiness.sh}"
TALOS_API_ATTEMPTS="${NABLA_TALOS_API_ATTEMPTS:-3}"
# Apps arrêtées en parallèle au sein d'une vague (aucune dépendance interne) ;
# 1 rétablit l'arrêt séquentiel. 13/12/2026 : ~20 s par App, 59 Apps en série.
STOP_PARALLEL="${NABLA_REBOOT_STOP_PARALLEL:-4}"
# FastAPI, DSOMM, Pyroscope and ingress gates need resumed Apps: they run in --verify only.
SERVICE_HEALTH_CHECK="${NABLA_SERVICE_HEALTH_CHECK:-${SCRIPT_DIR}/check-homelab-services.sh}"
[[ -f "${PLANNER}" ]] || PLANNER="${REPO_ROOT}/scripts/truenas/plan-app-lifecycle-order.py"
[[ -f "${IPAM_CHECK}" ]] || IPAM_CHECK="${REPO_ROOT}/scripts/truenas/migrate-docker-address-pool.sh"
[[ -f "${RESUME_RECONCILER}" ]] || RESUME_RECONCILER="${REPO_ROOT}/scripts/truenas/reconcile-reboot-resume.sh"
[[ -f "${ORPHAN_SHIMS}" ]] || ORPHAN_SHIMS="${REPO_ROOT}/scripts/truenas/diagnose-docker-orphan-shims.sh"
[[ -f "${GHOST_RECOVERY}" ]] || GHOST_RECOVERY="${REPO_ROOT}/scripts/truenas/recover-app-after-docker-ghost.sh"
[[ -f "${DOCKER_STORAGE_AUDIT}" ]] || DOCKER_STORAGE_AUDIT="${REPO_ROOT}/scripts/truenas/audit-docker-storage-debt.sh"
[[ -f "${HOST_READINESS}" ]] || HOST_READINESS="${REPO_ROOT}/scripts/truenas/preflight-host-readiness.sh"

usage() {
  cat <<'EOF'
usage:
  sudo env NABLA_REBOOT_PROFILE_PREVIEW=devsecops bash scripts/truenas/reboot-homelab.sh --check
  sudo bash scripts/truenas/reboot-homelab.sh [--check|--prepare|--continue-prepare|--post-reboot-check|--resume|--verify]
  sudo env NABLA_REBOOT_ACCEPTANCE_NOTE="<reason>" \
    bash scripts/truenas/reboot-homelab.sh --accept-deferred <app[,app...]>
EOF
}

case "${MODE}" in
  --check | --prepare | --continue-prepare | --post-reboot-check | --resume | --verify | --accept-deferred) ;;
  -h | --help)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac

if [[ -n "${PROFILE_PREVIEW}" && "${MODE}" != --check ]]; then
  fail "operational profile preview is read-only; use --check only"
fi

require_root "run as root on TrueNAS"
if [[ "${MODE}" != --check ]]; then
  # shellcheck source=operational-profile-guard.sh
  source "${SCRIPT_DIR}/operational-profile-guard.sh"
  nabla_profile_guard_legacy_mutation "${SCRIPT_DIR}" || fail "profile guard refused reboot mutation"
fi
require_commands midclt jq docker python3 timeout getent awk tr sha256sum cmp stat date
[[ "${STOP_PARALLEL}" =~ ^([1-9]|1[0-6])$ ]] || fail "NABLA_REBOOT_STOP_PARALLEL must be 1..16"
((BASH_VERSINFO[0] > 5 || (BASH_VERSINFO[0] == 5 && BASH_VERSINFO[1] >= 1))) ||
  fail "bash >= 5.1 required (wait -n -p)"
[[ -f "${PLANNER}" ]] || fail "lifecycle planner not found: ${PLANNER}"
[[ -f "${REPO_ROOT}/catalog/generated/operator-inventory.json" ]] || fail "services catalog not found under ${REPO_ROOT}"
[[ -f "${REPO_ROOT}/catalog/generated/operator-inventory.json" ]] || fail "topology catalog not found under ${REPO_ROOT}"

operator_home="$(getent passwd "${OPERATOR_USER}" | cut -d: -f6)"
[[ -n "${operator_home}" && -d "${operator_home}" ]] ||
  fail "cannot resolve persistent HOME for ${OPERATOR_USER}"
TALOSCONFIG="${NABLA_TALOSCONFIG:-${operator_home}/.config/nabla/talos/talosconfig}"
KUBECONFIG="${NABLA_KUBECONFIG:-${operator_home}/.config/nabla/talos/kubeconfig}"
TALOSCTL="${NABLA_TALOSCTL:-/mnt/cpool/tools/bin/talosctl}"
KUBECTL="${NABLA_KUBECTL:-/mnt/cpool/tools/bin/kubectl}"
[[ -x "${TALOSCTL}" ]] || fail "talosctl not executable: ${TALOSCTL}"
[[ -x "${KUBECTL}" ]] || fail "kubectl not executable: ${KUBECTL}"
[[ -r "${TALOSCONFIG}" ]] || fail "talosconfig not readable: ${TALOSCONFIG}"
[[ -r "${KUBECONFIG}" ]] || fail "kubeconfig not readable: ${KUBECONFIG}"

run_operator() {
  if command -v runuser >/dev/null 2>&1; then
    runuser -u "${OPERATOR_USER}" -- env \
      HOME="${operator_home}" \
      PATH="/mnt/cpool/tools/bin:/usr/bin:/bin" \
      TALOSCONFIG="${TALOSCONFIG}" \
      KUBECONFIG="${KUBECONFIG}" \
      "$@"
  elif command -v sudo >/dev/null 2>&1; then
    sudo -u "${OPERATOR_USER}" env \
      HOME="${operator_home}" \
      PATH="/mnt/cpool/tools/bin:/usr/bin:/bin" \
      TALOSCONFIG="${TALOSCONFIG}" \
      KUBECONFIG="${KUBECONFIG}" \
      "$@"
  else
    fail "neither runuser nor sudo is available to execute cluster clients as ${OPERATOR_USER}"
  fi
}

midclt_bounded() {
  timeout "${CALL_TIMEOUT}" midclt call "$@"
}

truenas_ready() {
  local raw
  raw="$(midclt_bounded system.ready | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
  [[ "${raw}" == "true" ]]
}

app_json() {
  midclt_bounded app.query "[[\"id\",\"=\",\"$1\"]]"
}

# A full app.query collects every workload's stats and hits "Call timeout" on a loaded host.
apps_snapshot() {
  midclt_bounded app.query '[]' '{"select":["id","name","state","version","custom_app"]}'
}

app_state() {
  app_json "$1" | jq -r 'if length == 1 then .[0].state else "UNKNOWN" end'
}

bundle_identity() {
  local source="workspace"
  [[ -f "${BUNDLE_ROOT}/SOURCE_COMMIT" ]] && source="$(cat "${BUNDLE_ROOT}/SOURCE_COMMIT")"
  printf '%s %s\n' "${source}" "$(sha256sum "${BASH_SOURCE[0]}" | awk '{print $1}')"
}

# Chaîne de hotfix : chaque reprise sur un bundle différent ajoute un maillon
# (le 14/12/2026, deux hotfix successifs ont dû renommer le sidecar à la main).
# L'ancien format à un seul enregistrement est lu comme une chaîne d'un maillon.
validate_or_record_resume_bundle_identity() {
  local dir="$1" prepared current sidecar chain operator recorded_at tmp

  prepared="$(cat "${dir}/orchestrator-identity.txt")"
  current="$(bundle_identity)"
  [[ "${prepared}" == "${current}" ]] && return 0

  sidecar="${dir}/resume-bundle-hotfix.json"
  chain='[]'
  if [[ -f "${sidecar}" ]]; then
    chain="$(jq -c 'if has("hotfixes") then .hotfixes else [.] end' "${sidecar}")" ||
      fail "unreadable resume bundle hotfix sidecar: ${sidecar}"
    jq -e --arg prepared "${prepared}" '.[0].preparedIdentity == $prepared' <<<"${chain}" >/dev/null ||
      fail "resume bundle hotfix sidecar does not start from the prepared identity: ${sidecar}"
    jq -e --arg current "${current}" '.[-1].resumeIdentity == $current' <<<"${chain}" >/dev/null &&
      return 0
  fi

  [[ "${ALLOW_BUNDLE_HOTFIX}" == "true" ]] ||
    fail "bundle identity changed since --prepare (or since the last recorded hotfix); set NABLA_REBOOT_ALLOW_BUNDLE_HOTFIX=true with NABLA_REBOOT_HOTFIX_NOTE to record an explicit resume hotfix"
  [[ -n "${HOTFIX_NOTE//[[:space:]]/}" ]] ||
    fail "NABLA_REBOOT_HOTFIX_NOTE is required when allowing a resume bundle hotfix"

  operator="${SUDO_USER:-${USER:-unknown}}"
  recorded_at="$(date -Iseconds)"
  tmp="$(mktemp "${dir}/.resume-bundle-hotfix.XXXXXX")"
  jq -n \
    --argjson chain "${chain}" \
    --arg recordedAt "${recorded_at}" \
    --arg operator "${operator}" \
    --arg note "${HOTFIX_NOTE}" \
    --arg preparedIdentity "${prepared}" \
    --arg resumeIdentity "${current}" \
    '{
      schemaVersion: 2,
      hotfixes: ($chain + [{
        recordedAt: $recordedAt,
        operator: $operator,
        note: $note,
        preparedIdentity: $preparedIdentity,
        resumeIdentity: $resumeIdentity
      }])
    }' >"${tmp}"
  chmod 600 "${tmp}"
  mv "${tmp}" "${sidecar}"
  printf 'RECORDED: resume bundle hotfix #%s evidence=%s\n' "$(jq '.hotfixes | length' "${sidecar}")" "${sidecar}"
}

verify_bundle_integrity() {
  [[ -f "${BUNDLE_ROOT}/SHA256SUMS" ]] || return 0
  (cd "${BUNDLE_ROOT}" && sha256sum --quiet -c SHA256SUMS) ||
    fail "bundle checksum verification failed under ${BUNDLE_ROOT}"
}

# Prepare-side bounded evidence only. app.start diagnostics are owned by the
# resume reconciler. Running/Restarting but pid=0 is a probable orphaned containerd shim
# and must only use the exact-container recovery helper.
diagnose_app_runtime() {
  local app="$1" project="ix-$1" id
  local -a ids=()
  printf 'DIAG app=%s state=%s\n' "${app}" "$(app_state "${app}")" >&2
  mapfile -t ids < <(docker ps -aq --filter "label=com.docker.compose.project=${project}")
  for id in "${ids[@]}"; do
    docker inspect "${id}" |
      jq -r '.[0] | "  container=\(.Name|ltrimstr("/")) status=\(.State.Status) running=\(.State.Running) restarting=\(.State.Restarting) pid=\(.State.Pid) restarts=\(.RestartCount) exit=\(.State.ExitCode)"' >&2 || true
  done
  if [[ -f "${ORPHAN_SHIMS}" ]]; then
    bash "${ORPHAN_SHIMS}" --check || true
  fi
}

# Talos is parked when all three VMs have autostart=false (28/11/2026: an idle cluster
# held RAM away from the ZFS ARC). Parked VMs stay STOPPED across the reboot and every
# Talos/Kubernetes step is skipped; a mix of autostart values is refused below.
talos_parked() {
  midclt_bounded vm.query | jq -e '
    [.[] | select(.name == "taloscp01" or .name == "taloswk01" or .name == "taloswk02")]
    | length == 3 and all(.[]; .autostart == false)
  ' >/dev/null
}

vm_policy_gate() {
  local payload name row shutdown_timeout
  if talos_parked; then
    talos_vms_all_in_state STOPPED || fail "Talos is parked (autostart=false) but a VM is not STOPPED"
    ok "Talos parked: all VMs STOPPED with autostart=false; Talos and Kubernetes steps skipped"
    return 0
  fi
  payload="$(midclt_bounded vm.query)"
  for name in "${VM_NAMES[@]}"; do
    row="$(
      jq -ce --arg name "${name}" \
        '[.[]|select(.name==$name)]|if length==1 then .[0] else error("VM count mismatch") end' \
        <<<"${payload}"
    )" || fail "unable to resolve ${name}"
    [[ "$(jq -r '.autostart' <<<"${row}")" == true ]] || fail "${name}: autostart=false"
    shutdown_timeout="$(jq -r '.shutdown_timeout // 0' <<<"${row}")"
    ((shutdown_timeout >= 120)) ||
      fail "${name}: shutdown_timeout=${shutdown_timeout}s; require >=120s"
  done
  ok "Talos VMs autostart=true and have graceful shutdown timeout >=120s"
}

talos_vm_state_summary() {
  local payload
  payload="$(midclt_bounded vm.query)"
  jq -c '
    [
      .[]
      | select(.name == "taloscp01" or .name == "taloswk01" or .name == "taloswk02")
      | {name, state: (.status.state // "UNKNOWN")}
    ]
    | sort_by(.name)
  ' <<<"${payload}"
}

talos_vms_all_in_state() {
  local expected="$1" summary
  summary="$(talos_vm_state_summary)"
  jq -e --arg expected "${expected}" '
    length == 3 and all(.[]; .state == $expected)
  ' <<<"${summary}" >/dev/null
}

wait_talos_vms_running() {
  local deadline summary last=""
  [[ "${VM_START_WAIT}" =~ ^[1-9][0-9]*$ ]] ||
    fail "NABLA_REBOOT_VM_START_WAIT_SECONDS must be a positive integer"
  [[ "${VM_POLL_SECONDS}" =~ ^[1-9][0-9]*$ ]] ||
    fail "NABLA_REBOOT_VM_POLL_SECONDS must be a positive integer"

  deadline=$((SECONDS + VM_START_WAIT))
  while ((SECONDS < deadline)); do
    summary="$(talos_vm_state_summary)"
    if [[ "${summary}" != "${last}" ]]; then
      printf 'Talos VM autostart convergence: %s\n' "${summary}"
      last="${summary}"
    fi
    if talos_vms_all_in_state RUNNING; then
      return 0
    fi
    sleep "${VM_POLL_SECONDS}"
  done

  printf 'Talos VM state after timeout:\n' >&2
  talos_vm_state_summary | jq . >&2
  fail "Talos VMs did not all become RUNNING within ${VM_START_WAIT}s"
}

vm_name_for_talos_node() {
  case "$1" in
    172.17.0.50) printf 'taloscp01\n' ;;
    172.17.0.51) printf 'taloswk01\n' ;;
    172.17.0.52) printf 'taloswk02\n' ;;
    *) fail "unknown Talos node address: $1" ;;
  esac
}

# Essais bornés : le 13/12/2026 un premier appel a expiré sous charge 20, puis a réussi.
talos_api_check() {
  local node="$1" seconds="${2:-30}" phase="${3:-preflight}" output attempt
  for ((attempt = 1; attempt <= TALOS_API_ATTEMPTS; attempt++)); do
    output="$(
      run_operator timeout "${seconds}" "${TALOSCTL}" \
        --endpoints "${TALOS_ENDPOINT}" \
        --nodes "${node}" \
        version 2>&1
    )" && return 0
    printf 'Talos API %s attempt %s/%s failed target=%s endpoint=%s\n%s\n' \
      "${phase}" "${attempt}" "${TALOS_API_ATTEMPTS}" "${node}" "${TALOS_ENDPOINT}" "${output}" >&2
  done
  return 1
}

host_readiness_preflight() {
  [[ -f "${HOST_READINESS}" ]] || fail "host readiness helper not found: ${HOST_READINESS}"
  bash "${HOST_READINESS}"
}

cluster_client_preflight() {
  local node summary
  summary="$(talos_vm_state_summary)"

  if talos_vms_all_in_state STOPPED; then
    warn "all Talos VMs are already STOPPED; skipping Kubernetes/Talos API reachability preflight for host shutdown"
    printf '%s\n' "${summary}" | jq .
    return 0
  fi

  if ! talos_vms_all_in_state RUNNING; then
    printf 'Talos VM runtime state is mixed/unexpected:\n' >&2
    printf '%s\n' "${summary}" | jq . >&2
    if jq -e '
      any(.[]; .name == "taloscp01" and .state == "STOPPED")
      and any(.[]; (.name == "taloswk01" or .name == "taloswk02") and .state == "RUNNING")
    ' <<<"${summary}" >/dev/null; then
      fail "control plane is STOPPED while a worker is RUNNING; start taloscp01 with the supported TrueNAS vm.start API, wait for Kubernetes/Talos readiness, then rerun --check"
    fi
    fail "require all Talos VMs RUNNING for cluster preflight or all STOPPED for shutdown-only preparation"
  fi

  run_operator "${KUBECTL}" get nodes -o wide
  for node in "${TALOS_NODES[@]}"; do
    talos_api_check "${node}" 30 preflight ||
      fail "Talos API preflight failed for ${node} via endpoint ${TALOS_ENDPOINT}"
  done
}

make_plans() {
  local apps="$1" dir="$2"
  python3 "${PLANNER}" \
    --apps "${apps}" \
    --states RUNNING,DEPLOYING,CRASHED,ERROR,STOPPING \
    --keep-inactive \
    --services "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
    --topology "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
    --pretty >"${dir}/shutdown-plan.json"
  python3 "${PLANNER}" \
    --apps "${apps}" \
    --states RUNNING,DEPLOYING \
    --include-apps "${EXTRA_RESUME_APPS}" \
    --services "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
    --topology "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
    --pretty >"${dir}/resume-plan.json"
}

print_plan_summary() {
  local dir="$1" explicit_resume="${EXTRA_RESUME_APPS:-}" plan unmapped
  local -a saved_explicit_resume=()
  if [[ -f "${dir}/explicit-resume.txt" ]]; then
    mapfile -t saved_explicit_resume <"${dir}/explicit-resume.txt"
    explicit_resume="${saved_explicit_resume[*]}"
  fi

  printf '\nApps that will resume after reboot:\n'
  jq -r \
    '.start_waves as $w|(.start_wave_phases//[]) as $p|range(0;$w|length) as $i|"  wave \($i+1) [\($p[$i]//"topology")]: \($w[$i]|join(" "))"' \
    "${dir}/resume-plan.json"
  printf '\nShutdown waves (exact reverse dependency/phase order):\n'
  jq -r '.stop_waves|to_entries[]|"  wave \(.key+1): \(.value|join(" "))"' \
    "${dir}/shutdown-plan.json"
  printf '\nExplicit maintenance-stopped Apps scheduled for resume: %s\n' \
    "${explicit_resume:-none}"

  for plan in shutdown-plan resume-plan; do
    unmapped="$(jq -r '.unmapped_apps|join(" ")' "${dir}/${plan}.json")"
    [[ -z "${unmapped}" ]] || warn "${plan}: no topology mapping for: ${unmapped}"
  done
  not_resumed="$(
    jq -r --slurpfile resume "${dir}/resume-plan.json" \
      '.selected_apps - $resume[0].selected_apps | join(" ")' "${dir}/shutdown-plan.json"
  )"
  [[ -z "${not_resumed}" ]] ||
    warn "stopped but NOT resumed (planned/disabled catalog status or CRASHED/ERROR); add reviewed ones to NABLA_REBOOT_RESUME_STOPPED_APPS: ${not_resumed}"
}

assert_manifest_fresh() {
  local dir="$1" snapshot="${1}/apps-before.json" now mtime age
  [[ "${MAX_MANIFEST_AGE}" =~ ^[1-9][0-9]*$ ]] ||
    fail "NABLA_REBOOT_MAX_MANIFEST_AGE_SECONDS must be a positive integer"
  [[ -f "${snapshot}" ]] || fail "apps-before snapshot missing: ${snapshot}"
  now="$(date +%s)"
  mtime="$(stat -c %Y "${snapshot}")"
  age=$((now - mtime))
  ((age >= 0)) || fail "reboot manifest has a future snapshot timestamp: ${dir}"
  ((age <= MAX_MANIFEST_AGE)) ||
    fail "stale reboot manifest age=${age}s exceeds max=${MAX_MANIFEST_AGE}s: ${dir}; refuse automatic post-reboot/resume actions"
}

latest_state_dir() {
  [[ -f "${STATE_ROOT}/latest" ]] || fail "no reboot state manifest at ${STATE_ROOT}/latest"
  local dir
  dir="$(cat "${STATE_ROOT}/latest")"
  [[ -d "${dir}" ]] || fail "recorded reboot state directory is missing: ${dir}"
  assert_manifest_fresh "${dir}"
  printf '%s\n' "${dir}"
}

validate_prepare_manifest() {
  local dir="$1" f
  for f in \
    apps-before.json \
    vms-before.json \
    docker-config-before.json \
    kubernetes-nodes-before.json \
    boot-id-before \
    shutdown-plan.json \
    resume-plan.json \
    resume-apps.txt \
    intentional-stopped.txt \
    preexisting-failed.txt; do
    [[ -f "${dir}/${f}" ]] || fail "incomplete reboot manifest: missing ${dir}/${f}"
  done
}

record_prepare_history() {
  printf '%s action=%s bundle=%s identity=%s\n' \
    "$(date -Iseconds)" "$2" "${BUNDLE_ROOT}" "$(bundle_identity)" \
    >>"$1/prepare-history.log"
}

print_operator_acceptance() {
  local dir="$1" annotation
  annotation="${dir}/operator-acceptance.json"

  [[ -f "${annotation}" ]] || return 0
  jq -e '
    .schemaVersion == 1
    and .decision == "accepted-with-deferred"
    and .strictVerification == "unchanged"
    and (.deferredApps | type == "array")
  ' "${annotation}" >/dev/null ||
    fail "invalid operator acceptance annotation: ${annotation}"

  warn "operator acceptance annotation exists; strict --verify still evaluates every saved App"
  jq -r '
    "  recordedAt=\(.recordedAt) operator=\(.operator) deferred=\([.deferredApps[].id] | join(",")) note=\(.note)"
  ' "${annotation}"
}

record_operator_acceptance() {
  local dir="$1" raw="${ACCEPTANCE_DEFERRED_APPS}" note="${ACCEPTANCE_NOTE}"
  local app state before current operator recorded_at tmp deferred_json
  local -a apps=()

  [[ -n "${raw//[[:space:],]/}" ]] ||
    fail "--accept-deferred requires one or more frozen resume App IDs"
  [[ -n "${note//[[:space:]]/}" ]] ||
    fail "--accept-deferred requires NABLA_REBOOT_ACCEPTANCE_NOTE"

  mapfile -t apps < <(
    printf '%s\n' "${raw}" |
      awk 'BEGIN{RS="[,[:space:]]+"} NF{print}' |
      sort -u
  )
  ((${#apps[@]} > 0)) || fail "no deferred Apps parsed"

  [[ ! -e "${dir}/operator-acceptance.json" ]] ||
    fail "operator acceptance already recorded; annotations are immutable"

  before="$(cat "${dir}/boot-id-before")"
  current="$(midclt_bounded system.boot_id | tr -d '"')"
  [[ "${current}" != "${before}" ]] ||
    fail "refusing operator acceptance before an actual reboot"

  for app in "${apps[@]}"; do
    grep -Fxq -- "${app}" "${dir}/resume-apps.txt" ||
      fail "${app}: not part of frozen resume membership"
  done

  deferred_json="$(
    for app in "${apps[@]}"; do
      state="$(app_state "${app}")"
      jq -n --arg id "${app}" --arg state "${state}" '{id: $id, state: $state}'
    done | jq -s '.'
  )"

  operator="${SUDO_USER:-${USER:-unknown}}"
  recorded_at="$(date -Iseconds)"
  tmp="$(mktemp "${dir}/.operator-acceptance.XXXXXX")"

  jq -n \
    --arg recordedAt "${recorded_at}" \
    --arg operator "${operator}" \
    --arg note "${note}" \
    --arg bootIdBefore "${before}" \
    --arg bootIdCurrent "${current}" \
    --arg appsBeforeSha256 "$(sha256sum "${dir}/apps-before.json" | awk '{print $1}')" \
    --arg resumePlanSha256 "$(sha256sum "${dir}/resume-plan.json" | awk '{print $1}')" \
    --arg resumeAppsSha256 "$(sha256sum "${dir}/resume-apps.txt" | awk '{print $1}')" \
    --argjson deferredApps "${deferred_json}" \
    '{
      schemaVersion: 1,
      recordedAt: $recordedAt,
      operator: $operator,
      decision: "accepted-with-deferred",
      note: $note,
      transaction: {
        bootIdBefore: $bootIdBefore,
        bootIdCurrent: $bootIdCurrent
      },
      frozenManifest: {
        appsBeforeSha256: $appsBeforeSha256,
        resumePlanSha256: $resumePlanSha256,
        resumeAppsSha256: $resumeAppsSha256
      },
      deferredApps: $deferredApps,
      strictVerification: "unchanged"
    }' >"${tmp}"
  chmod 600 "${tmp}"
  mv "${tmp}" "${dir}/operator-acceptance.json"
  record_prepare_history "${dir}" accept-deferred

  ok "recorded immutable operator acceptance annotation: ${dir}/operator-acceptance.json"
  warn "strict --verify semantics are unchanged; deferred Apps remain visible as verification debt"
  print_operator_acceptance "${dir}"
}

guard_no_incomplete_prepare() {
  [[ -d "${STATE_ROOT}" ]] || return 0
  local current dir before phase
  current="$(midclt_bounded system.boot_id | tr -d '"')"
  for dir in "${STATE_ROOT}"/*-"${current}"; do
    [[ -d "${dir}" && -f "${dir}/boot-id-before" ]] || continue
    before="$(cat "${dir}/boot-id-before")"
    [[ "${before}" == "${current}" ]] || continue
    phase="$(cat "${dir}/phase" 2>/dev/null || true)"
    if [[ "${phase}" == PREPARING || "${phase}" == PREPARED ]] ||
      {
        [[ -z "${phase}" ]] &&
          [[ -f "${dir}/shutdown-plan.json" ]] &&
          [[ -f "${dir}/resume-plan.json" ]]
      }; then
      fail "same-boot transaction exists at ${dir} phase=${phase:-legacy}; use --continue-prepare; never rerun --prepare"
    fi
  done
}

wait_app_stopped() {
  local app="$1" deadline=$((SECONDS + APP_WAIT))
  while ((SECONDS < deadline)); do
    [[ "$(app_state "${app}")" == STOPPED ]] && return 0
    sleep 5
  done
  diagnose_app_runtime "${app}"
  return 1
}

# Arrête une App ; tourne dans un sous-shell, donc fail() ne termine que cette App.
stop_one_app() {
  local app="$1" state started="${SECONDS}"
  state="$(app_state "${app}")"
  if [[ "${state}" == STOPPED ]]; then
    printf 'SKIP %s already STOPPED\n' "${app}"
    return 0
  fi
  printf '%s STOP %s state=%s\n' "$(date +%T)" "${app}" "${state}"
  if ! timeout "${APP_JOB_TIMEOUT}" midclt call -j app.stop "${app}" >/dev/null 2>&1; then
    diagnose_app_runtime "${app}"
    if [[ "${AUTO_RECOVER_GHOSTS}" == "true" && -f "${GHOST_RECOVERY}" ]]; then
      warn "${app}: attempting bounded App-scoped Docker ghost recovery"
      NABLA_GHOST_RECOVERY_ALLOW_ACTIVE=true bash "${GHOST_RECOVERY}" --recover-app "${app}" ||
        fail "${app}: app.stop and bounded ghost recovery failed"
    else
      fail "${app}: app.stop failed/timed out"
    fi
  fi
  wait_app_stopped "${app}" || fail "${app}: did not reach STOPPED"
  printf '%s STOPPED %s in %ss\n' "$(date +%T)" "${app}" "$((SECONDS - started))"
}

# Les vagues restent strictement séquentielles : une vague ne démarre qu'une fois
# la précédente entièrement STOPPED.
stop_apps_by_wave() {
  local dir="$1" line app index=0 limit reaped rc
  local -a wave failed pids
  local -A names
  while IFS= read -r line; do
    index=$((index + 1))
    read -r -a wave <<<"${line}"
    printf '%s stop wave %s: %s\n' "$(date +%T)" "${index}" "${line}"
    names=()
    failed=()
    # L'élément vide final vide la vague : plus aucun arrêt en cours à la sortie.
    for app in "${wave[@]}" ""; do
      limit="${STOP_PARALLEL}"
      [[ -n "${app}" ]] || limit=1
      while ((${#names[@]} >= limit)); do
        rc=0
        reaped=""
        wait -n -p reaped || rc=$?
        # bash 5.2 : un arrêt terminé avant l'appel peut échapper à `wait -n`, qui rend
        # alors 127 sans PID. Son vrai code reste lisible par `wait PID`.
        if [[ -z "${reaped:-}" ]]; then
          pids=("${!names[@]}")
          reaped="${pids[0]}"
          rc=0
          wait "${reaped}" || rc=$?
        fi
        [[ -n "${names[${reaped}]:-}" ]] || continue
        ((rc == 0)) || failed+=("${names[${reaped}]}")
        unset "names[${reaped}]"
      done
      [[ -n "${app}" ]] || break
      stop_one_app "${app}" &
      names[$!]="${app}"
    done
    ((${#failed[@]} == 0)) ||
      fail "stop wave ${index} failed for: ${failed[*]}; preserve manifest and use --continue-prepare"
  done < <(jq -r '.stop_waves[] | join(" ")' "${dir}/shutdown-plan.json")
}

continue_prepare() {
  local dir="$1" node deadline running
  local -a leftovers=()
  validate_prepare_manifest "${dir}"
  printf 'PREPARING\n' >"${dir}/phase"
  record_prepare_history "${dir}" continue-prepare

  printf '\nStopping TrueNAS Apps in reverse dependency/phase order (parallel=%s per wave)...\n' "${STOP_PARALLEL}"
  stop_apps_by_wave "${dir}"

  mapfile -t leftovers < <(docker ps --format '{{.Names}}')
  if ((${#leftovers[@]})); then
    printf 'Running Docker leftovers:\n  %s\n' "${leftovers[*]}" >&2
    if [[ -f "${ORPHAN_SHIMS}" ]]; then
      bash "${ORPHAN_SHIMS}" --check || true
    fi
    fail "refusing Talos/host shutdown while Docker containers still run"
  fi
  ok "no running Docker container remains"

  printf '\nGracefully shutting down Talos workers, then control plane...\n'
  vm_payload="$(midclt_bounded vm.query)"
  for node in "${TALOS_NODES[@]}"; do
    vm_name="$(vm_name_for_talos_node "${node}")"
    vm_state="$(
      jq -r --arg name "${vm_name}" '
        [.[] | select(.name == $name)]
        | if length == 1 then .[0].status.state // "UNKNOWN" else "UNKNOWN" end
      ' <<<"${vm_payload}"
    )"
    if [[ "${vm_state}" == "STOPPED" ]]; then
      printf 'SKIP Talos node %s VM=%s already STOPPED\n' "${node}" "${vm_name}"
      continue
    fi
    run_operator timeout 20m "${TALOSCTL}" \
      --endpoints "${TALOS_ENDPOINT}" \
      --nodes "${node}" \
      shutdown --wait --timeout "${TALOS_WAIT}" ||
      fail "${node}: graceful Talos shutdown failed; never force Talos shutdown"
  done

  deadline=$((SECONDS + 300))
  running=3
  while ((SECONDS < deadline)); do
    running="$(
      midclt_bounded vm.query |
        jq --args '[.[]|select((.name|IN($ARGS.positional[])) and (.status.state//"UNKNOWN")!="STOPPED")]|length' \
          "${VM_NAMES[@]}"
    )"
    ((running == 0)) && break
    sleep 5
  done
  ((running == 0)) || fail "Talos VMs did not all reach STOPPED"

  printf 'PREPARED\n' >"${dir}/phase"
  record_prepare_history "${dir}" prepared
  printf 'SUCCESS: homelab prepared for supported TrueNAS reboot. manifest=%s\n' "${dir}"
}

# Re-derive ordering from the original snapshot with the current planner while
# freezing membership. This repairs planner bugs without ever replacing the
# forensic resume-plan.json from the transaction.
build_effective_resume_plan() {
  local dir="$1" effective="${1}/resume-plan-effective.json" explicit=""
  local old_members new_members

  if [[ -f "${dir}/explicit-resume.txt" ]]; then
    explicit="$(tr '\n' ' ' <"${dir}/explicit-resume.txt")"
  fi

  python3 "${PLANNER}" \
    --apps "${dir}/apps-before.json" \
    --states RUNNING,DEPLOYING \
    --include-apps "${explicit}" \
    --services "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
    --topology "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
    --pretty >"${effective}"

  old_members="$(jq -cS '.selected_apps' "${dir}/resume-plan.json")"
  new_members="$(jq -cS '.selected_apps' "${effective}")"
  if [[ "${old_members}" != "${new_members}" ]]; then
    rm -f "${effective}"
    fail "refusing ordering repair because selected App membership changed"
  fi

  if ! cmp -s \
    <(jq -c '.start_order' "${dir}/resume-plan.json") \
    <(jq -c '.start_order' "${effective}"); then
    warn "resume order repaired; original resume-plan.json preserved and membership is identical"
    printf '%s derived-order=%s\n' \
      "$(date -Iseconds)" "$(jq -c '.start_waves' "${effective}")" \
      >>"${dir}/resume-order-history.log"
  fi
  printf '%s\n' "${effective}"
}

docker_storage_debt_preflight() {
  local output="${1:-}"
  [[ -f "${DOCKER_STORAGE_AUDIT}" ]] ||
    fail "Docker storage-debt audit helper not found: ${DOCKER_STORAGE_AUDIT}"
  printf 'Docker storage-debt preflight (read-only; before App shutdown):\n'
  if [[ -n "${output}" ]]; then
    bash "${DOCKER_STORAGE_AUDIT}" --check | tee "${output}"
  else
    bash "${DOCKER_STORAGE_AUDIT}" --check
  fi
}

run_resume_reconciler() {
  local dir="$1" effective tmp_root tmp_state rc
  [[ -f "${RESUME_RECONCILER}" ]] ||
    fail "resume reconciler not found: ${RESUME_RECONCILER}"
  effective="$(build_effective_resume_plan "${dir}")"
  tmp_root="$(mktemp -d)"
  tmp_state="${tmp_root}/state"
  mkdir -p "${tmp_state}"
  cp "${effective}" "${tmp_state}/resume-plan.json"
  cp "${dir}/apps-before.json" "${tmp_state}/apps-before.json"
  cp "${dir}/boot-id-before" "${tmp_state}/boot-id-before"
  printf '%s\n' "${tmp_state}" >"${tmp_root}/latest"

  if NABLA_REBOOT_STATE_ROOT="${tmp_root}" \
    NABLA_MIDCLT_TIMEOUT_SECONDS="${CALL_TIMEOUT}" \
    NABLA_APP_JOB_TIMEOUT_SECONDS="${APP_JOB_TIMEOUT}" \
    NABLA_APP_START_WAIT_SECONDS="${APP_WAIT}" \
    bash "${RESUME_RECONCILER}" --apply; then
    printf 'RESUMED\n' >"${dir}/phase"
    rm -rf "${tmp_root}"
    return 0
  else
    rc=$?
  fi

  rm -rf "${tmp_root}"
  fail "resume reconciler failed; original manifest preserved (rc=${rc})"
}

verify_bundle_integrity

if [[ "${MODE}" == --check ]]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "${tmp}"' EXIT
  apps_snapshot >"${tmp}/apps-before.json"
  make_plans "${tmp}/apps-before.json" "${tmp}"
  if [[ -n "${PROFILE_PREVIEW}" ]]; then
    python3 "${PLANNER}" --apps "${tmp}/apps-before.json" --states __NONE__ \
      --profile "${PROFILE_PREVIEW}" \
      --profiles-file "${REPO_ROOT}/config/truenas/operational-profiles.json" \
      --services "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
      --topology "${REPO_ROOT}/catalog/generated/operator-inventory.json" \
      --pretty >"${tmp}/profile-preview.json"
    printf "\nCandidate profile waves (preview only; not reboot resume membership):\n"
    jq '{profile_preview,start_waves,start_wave_phases}' "${tmp}/profile-preview.json"
  fi
  # Show the waves before the gates, so a failing gate never hides the plan review.
  print_plan_summary "${tmp}"
  vm_policy_gate
  cluster_client_preflight
  host_readiness_preflight
  docker_storage_debt_preflight
  printf 'READ-ONLY: reboot preflight passed; no App or VM changed.\n'
  exit 0
fi

if [[ "${MODE}" == --prepare ]]; then
  truenas_ready || fail "TrueNAS system.ready is not true"
  vm_policy_gate
  cluster_client_preflight
  host_readiness_preflight
  guard_no_incomplete_prepare

  mkdir -p "${STATE_ROOT}"
  chmod 700 "${STATE_ROOT}"
  boot_id="$(midclt_bounded system.boot_id | tr -d '"')"
  state_dir="${STATE_ROOT}/$(date +%Y%m%d-%H%M%S)-${boot_id}"
  mkdir -p "${state_dir}"
  chmod 700 "${state_dir}"

  docker_storage_debt_preflight "${state_dir}/docker-storage-debt-before.txt"
  apps_snapshot >"${state_dir}/apps-before.json"
  midclt_bounded vm.query >"${state_dir}/vms-before.json"
  midclt_bounded docker.config >"${state_dir}/docker-config-before.json"
  docker network ls >"${state_dir}/docker-networks-before.txt"
  if talos_vms_all_in_state STOPPED; then
    jq -n '{
      apiVersion: "v1",
      kind: "NodeList",
      items: [],
      metadata: {
        annotations: {
          "nabla.albandrieu.com/pre-reboot-snapshot":
            "unavailable-talOS-vms-preexisting-stopped"
        }
      }
    }' >"${state_dir}/kubernetes-nodes-before.json"
  else
    run_operator "${KUBECTL}" get nodes -o json >"${state_dir}/kubernetes-nodes-before.json"
  fi
  printf '%s\n' "${boot_id}" >"${state_dir}/boot-id-before"
  make_plans "${state_dir}/apps-before.json" "${state_dir}"
  printf '%s\n' "${EXTRA_RESUME_APPS}" |
    awk 'BEGIN{RS="[,[:space:]]+"} NF{print}' |
    sort -u >"${state_dir}/explicit-resume.txt"
  jq -r '.[]|select(.state=="STOPPED")|.id' "${state_dir}/apps-before.json" |
    sort -u |
    grep -Fvx -f "${state_dir}/explicit-resume.txt" >"${state_dir}/intentional-stopped.txt" || true
  jq -r '.[]|select(.state=="CRASHED" or .state=="ERROR")|.id' \
    "${state_dir}/apps-before.json" |
    sort -u >"${state_dir}/preexisting-failed.txt"
  jq -r '.selected_apps[]' "${state_dir}/resume-plan.json" >"${state_dir}/resume-apps.txt"
  bundle_identity >"${state_dir}/orchestrator-identity.txt"
  printf 'PREPARING\n' >"${state_dir}/phase"
  record_prepare_history "${state_dir}" prepare
  printf '%s\n' "${state_dir}" >"${STATE_ROOT}/latest"
  print_plan_summary "${state_dir}"
  continue_prepare "${state_dir}"
  exit 0
fi

if [[ "${MODE}" == --continue-prepare ]]; then
  truenas_ready || fail "TrueNAS system.ready is not true"
  state_dir="$(latest_state_dir)"
  validate_prepare_manifest "${state_dir}"
  before_boot_id="$(cat "${state_dir}/boot-id-before")"
  current_boot_id="$(midclt_bounded system.boot_id | tr -d '"')"
  [[ "${current_boot_id}" == "${before_boot_id}" ]] ||
    fail "boot_id changed; refusing pre-reboot continuation after reboot"
  phase="$(cat "${state_dir}/phase" 2>/dev/null || true)"
  [[ "${phase}" == PREPARING || -z "${phase}" ]] ||
    fail "manifest phase=${phase} cannot be continued safely"
  printf 'Continuing preserved reboot manifest: %s\n' "${state_dir}"
  print_plan_summary "${state_dir}"
  continue_prepare "${state_dir}"
  exit 0
fi

state_dir="$(latest_state_dir)"
validate_prepare_manifest "${state_dir}"
before_boot_id="$(cat "${state_dir}/boot-id-before")"
current_boot_id="$(midclt_bounded system.boot_id | tr -d '"')"

if [[ "${MODE}" == --accept-deferred ]]; then
  record_operator_acceptance "${state_dir}"
  exit 0
fi

if [[ "${MODE}" == --post-reboot-check ]]; then
  [[ "${current_boot_id}" != "${before_boot_id}" ]] || fail "boot_id did not change"
  truenas_ready || fail "TrueNAS has not completed boot"
  [[ -f "${IPAM_CHECK}" ]] || fail "IPAM post-reboot helper not found: ${IPAM_CHECK}"
  bash "${IPAM_CHECK}" --post-reboot-check

  vm_policy_gate
  if ! talos_parked; then
    printf 'Waiting for Talos VM autostart (timeout=%ss)...\n' "${VM_START_WAIT}"
    wait_talos_vms_running
    for node in "${TALOS_NODES[@]}"; do
      talos_api_check "${node}" 60 post-reboot || fail "Talos API not ready: ${node}"
    done
    run_operator "${KUBECTL}" wait --for=condition=Ready node --all --timeout=5m
    run_operator "${KUBECTL}" get nodes -o wide
  fi
  printf 'SUCCESS: post-reboot infrastructure gate passed; next: --resume\n'
  exit 0
fi

if [[ "${MODE}" == --resume ]]; then
  [[ "${current_boot_id}" != "${before_boot_id}" ]] ||
    fail "refusing resume before an actual reboot"
  truenas_ready || fail "TrueNAS is not ready"
  validate_or_record_resume_bundle_identity "${state_dir}"
  if ! talos_parked; then
    run_operator "${KUBECTL}" wait --for=condition=Ready node --all --timeout=5m
    mapfile -t nodes < <(run_operator "${KUBECTL}" get nodes -o name)
    for node in "${nodes[@]}"; do
      run_operator "${KUBECTL}" uncordon "${node}" >/dev/null 2>&1 || true
    done
    run_operator "${KUBECTL}" get nodes
  fi

  # app.start and DEPLOYING handling live in the idempotent reconciler.
  run_resume_reconciler "${state_dir}"
  exit 0
fi

# --verify
[[ "${current_boot_id}" != "${before_boot_id}" ]] || fail "reboot not observed"
truenas_ready || fail "TrueNAS is not ready"
validate_or_record_resume_bundle_identity "${state_dir}"
print_operator_acceptance "${state_dir}"
[[ -f "${RESUME_RECONCILER}" ]] || fail "resume reconciler not found: ${RESUME_RECONCILER}"
NABLA_REBOOT_STATE_ROOT="${STATE_ROOT}" bash "${RESUME_RECONCILER}" --check ||
  fail "saved Apps failed final RUNNING acceptance"
while IFS= read -r app; do
  [[ -n "${app}" ]] || continue
  state="$(app_state "${app}")"
  [[ "${state}" == STOPPED ]] ||
    warn "intentional pre-reboot STOPPED app ${app} is now ${state}"
done <"${state_dir}/intentional-stopped.txt"
vm_policy_gate
talos_parked || run_operator "${KUBECTL}" wait --for=condition=Ready node --all --timeout=60s
[[ -f "${SERVICE_HEALTH_CHECK}" ]] || fail "service health check not found: ${SERVICE_HEALTH_CHECK}"
bash "${SERVICE_HEALTH_CHECK}" || fail "post-resume service health gate failed"
printf '%s\n' "${current_boot_id}" >"${state_dir}/boot-id-after"
chmod 0600 "${state_dir}/boot-id-after"
printf 'VERIFIED\n' >"${state_dir}/phase"
record_prepare_history "${state_dir}" verified
printf 'SUCCESS: homelab reboot lifecycle acceptance passed. manifest=%s\n' "${state_dir}"
