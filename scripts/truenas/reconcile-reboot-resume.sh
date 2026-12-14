#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

MODE="${1:---check}"
STATE_ROOT="${NABLA_REBOOT_STATE_ROOT:-/mnt/cpool/var/nabla/reboot}"
CALL_TIMEOUT="${NABLA_MIDCLT_TIMEOUT_SECONDS:-180}"
APP_JOB_TIMEOUT="${NABLA_APP_JOB_TIMEOUT_SECONDS:-900}"
APP_WAIT="${NABLA_APP_START_WAIT_SECONDS:-600}"
POLL_SECONDS="${NABLA_APP_POLL_SECONDS:-5}"
LOG_TAIL="${NABLA_APP_DIAGNOSTIC_LOG_TAIL:-80}"
RESTART_UNHEALTHY="${NABLA_RESUME_RESTART_UNHEALTHY:-true}"
MAX_MANIFEST_AGE="${NABLA_REBOOT_MAX_MANIFEST_AGE_SECONDS:-172800}"
HEALTH_GATE="${NABLA_APP_HEALTH_GATE:-${SCRIPT_DIR}/verify-app-runtime-health.sh}"
OPENSEARCH_PERMISSIONS="${NABLA_OPENSEARCH_PERMISSIONS_HELPER:-${SCRIPT_DIR}/repair-opensearch-security-permissions.sh}"
DOCKER_PROXY_NETWORK="${NABLA_DOCKER_PROXY_NETWORK_HELPER:-${SCRIPT_DIR}/ensure-docker-socket-proxy-intranet.sh}"
PIHOLE_SYNC_GATE="${NABLA_PIHOLE_SYNC_GATE:-${SCRIPT_DIR}/verify-pihole-dns-sync.sh}"

usage() {
  cat <<'EOF'
usage: sudo bash scripts/truenas/reconcile-reboot-resume.sh [--check|--apply]

--check  Read-only comparison of the frozen reboot resume manifest with live Apps.
--apply  Start missing Apps in frozen topology waves, aggregating failures inside
         each wave and stopping before the next dependency wave if one fails.

Timeouts:
  NABLA_MIDCLT_TIMEOUT_SECONDS      simple middleware calls, default 180
  NABLA_APP_JOB_TIMEOUT_SECONDS     app.start job, default 900
  NABLA_APP_START_WAIT_SECONDS      post-job RUNNING acceptance, default 600
  NABLA_APP_START_WAIT_OVERRIDES    optional "app=seconds app=seconds" overrides
  NABLA_RESUME_ALLOW_SAME_BOOT      true only for an App-only stop cycle (no reboot)
  NABLA_RESUME_RESTART_UNHEALTHY    one bounded restart of unhealthy containers, default true
EOF
}

case "${MODE}" in
  --check | --apply) ;;
  -h | --help)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac

require_root "run as root on TrueNAS"
if [[ "${MODE}" == --apply ]]; then
  # shellcheck source=operational-profile-guard.sh
  source "${SCRIPT_DIR}/operational-profile-guard.sh"
  nabla_profile_guard_legacy_mutation "${SCRIPT_DIR}" || fail "profile guard refused resume"
fi
require_commands midclt jq docker timeout sed tr stat date
[[ -x "${HEALTH_GATE}" || -f "${HEALTH_GATE}" ]] || fail "app health gate not found: ${HEALTH_GATE}"
[[ -f "${OPENSEARCH_PERMISSIONS}" ]] || fail "OpenSearch permissions helper not found: ${OPENSEARCH_PERMISSIONS}"
[[ -f "${DOCKER_PROXY_NETWORK}" ]] || fail "Docker proxy network helper not found: ${DOCKER_PROXY_NETWORK}"
[[ -f "${PIHOLE_SYNC_GATE}" ]] || fail "Pi-hole sync gate not found: ${PIHOLE_SYNC_GATE}"

for value in CALL_TIMEOUT APP_JOB_TIMEOUT APP_WAIT POLL_SECONDS LOG_TAIL MAX_MANIFEST_AGE; do
  current="${!value}"
  [[ "${current}" =~ ^[1-9][0-9]*$ ]] || fail "${value} must be a positive integer"
done

midclt_bounded() {
  timeout "${CALL_TIMEOUT}" midclt call "$@"
}

assert_manifest_fresh() {
  local dir="$1" snapshot="${1}/apps-before.json" now mtime age
  [[ -f "${snapshot}" ]] || fail "apps-before snapshot missing: ${snapshot}"
  now="$(date +%s)"
  mtime="$(stat -c %Y "${snapshot}")"
  age=$((now - mtime))
  ((age >= 0)) || fail "reboot manifest has a future snapshot timestamp: ${dir}"
  ((age <= MAX_MANIFEST_AGE)) ||
    fail "stale reboot manifest age=${age}s exceeds max=${MAX_MANIFEST_AGE}s: ${dir}; refuse automatic resume and reconstruct recovery intent explicitly"
}

latest_state_dir() {
  [[ -f "${STATE_ROOT}/latest" ]] || fail "no reboot state manifest at ${STATE_ROOT}/latest"
  local dir
  dir="$(cat "${STATE_ROOT}/latest")"
  [[ -d "${dir}" ]] || fail "recorded reboot state directory is missing: ${dir}"
  [[ -f "${dir}/resume-plan.json" ]] || fail "resume plan missing: ${dir}/resume-plan.json"
  [[ -f "${dir}/boot-id-before" ]] || fail "boot id missing: ${dir}/boot-id-before"
  assert_manifest_fresh "${dir}"
  printf '%s\n' "${dir}"
}

app_json() {
  local app="$1"
  midclt_bounded app.query "[[\"id\",\"=\",\"${app}\"]]"
}

app_state() {
  local app="$1"
  app_json "${app}" | jq -r 'if length == 1 then .[0].state else "UNKNOWN" end'
}

app_timeout() {
  nabla_app_start_wait "$1" "${APP_WAIT}"
}

diagnose_app() {
  local app="$1" state project id
  local -a ids=()

  state="$(app_state "${app}")"
  project="ix-${app}"
  printf 'DIAG app=%s state=%s\n' "${app}" "${state}" >&2
  app_json "${app}" |
    jq 'if length == 1 then .[0] | {id,state,active_workloads,upgrade_available} else . end' >&2 || true

  mapfile -t ids < <(docker ps -aq --filter "label=com.docker.compose.project=${project}")
  if ((${#ids[@]} == 0)); then
    warn "${app}: no Docker containers found for compose project ${project}"
    return 0
  fi

  for id in "${ids[@]}"; do
    docker inspect "${id}" |
      jq -r '.[0] | "  container=\(.Name|ltrimstr("/")) status=\(.State.Status // "unknown") health=\(.State.Health.Status // "none") running=\(.State.Running // false) restarting=\(.State.Restarting // false) pid=\(.State.Pid // 0) restarts=\(.RestartCount // 0) exit=\(.State.ExitCode // 0) error=\(.State.Error // "")"' >&2 || true
    printf '  recent logs (%s lines):\n' "${LOG_TAIL}" >&2
    docker logs --tail "${LOG_TAIL}" "${id}" 2>&1 | sed 's/^/    /' >&2 || true
  done
}

wait_running() {
  local app="$1" wait_seconds deadline state
  wait_seconds="$(app_timeout "${app}")"
  deadline=$((SECONDS + wait_seconds))
  while ((SECONDS < deadline)); do
    state="$(app_state "${app}")"
    case "${state}" in
      RUNNING) return 0 ;;
      CRASHED | ERROR)
        warn "${app}: converged to ${state} before timeout"
        return 1
        ;;
    esac
    sleep "${POLL_SECONDS}"
  done
  state="$(app_state "${app}")"
  warn "${app}: did not reach RUNNING within ${wait_seconds}s; final state=${state}"
  return 1
}

prepare_app_storage() {
  local app="$1"
  case "${app}" in
    opensearch)
      printf 'PREPARE %s storage ownership\n' "${app}"
      bash "${OPENSEARCH_PERMISSIONS}" --apply
      ;;
  esac
}

prepare_app_runtime() {
  local app="$1"
  case "${app}" in
    docker-socket-proxy)
      printf 'PREPARE %s shared intranet attachment\n' "${app}"
      bash "${DOCKER_PROXY_NETWORK}" --apply
      ;;
  esac
}

verify_app_contracts() {
  local app="$1"
  case "${app}" in
    opensearch)
      bash "${OPENSEARCH_PERMISSIONS}" --check
      ;;
    docker-socket-proxy)
      bash "${DOCKER_PROXY_NETWORK}" --check
      ;;
    pihole)
      printf 'VERIFY %s DNS sync dependency contract\n' "${app}"
      bash "${PIHOLE_SYNC_GATE}"
      ;;
  esac
}
# Un conteneur unhealthy figé se rétablit souvent par un redémarrage (langfuse-worker
# le 14/12/2026 : jamais à l'écoute, healthcheck en échec x51, sain après restart).
# Un seul essai par App, puis la porte de santé décide.
restart_unhealthy_once() {
  local app="$1"
  local -a names=()
  [[ "${RESTART_UNHEALTHY}" == "true" ]] || return 1
  mapfile -t names < <(docker ps --filter "label=com.docker.compose.project=ix-${app}" \
    --filter health=unhealthy --format '{{.Names}}')
  ((${#names[@]} > 0)) || return 1
  printf '%s RESTART %s unhealthy: %s\n' "$(date +%T)" "${app}" "${names[*]}"
  docker restart -t 60 "${names[@]}" >/dev/null || return 1
  NABLA_APP_HEALTH_TIMEOUT_SECONDS="$(app_timeout "${app}")" bash "${HEALTH_GATE}" "${app}"
}

start_or_wait_app() {
  local app="$1" state started="${SECONDS}"
  state="$(app_state "${app}")"
  case "${state}" in
    RUNNING)
      printf 'VERIFY %s already RUNNING\n' "${app}"
      ;;
    STOPPED)
      prepare_app_storage "${app}" || return 1
      printf '%s START %s\n' "$(date +%T)" "${app}"
      if ! timeout "${APP_JOB_TIMEOUT}" midclt call -j app.start "${app}" >/dev/null; then
        warn "${app}: app.start client/job did not complete within ${APP_JOB_TIMEOUT}s"
        diagnose_app "${app}"
        return 1
      fi
      ;;
    DEPLOYING)
      printf 'WAIT %s already DEPLOYING\n' "${app}"
      ;;
    CRASHED | ERROR)
      warn "${app}: state=${state}; refusing blind automatic restart"
      diagnose_app "${app}"
      return 1
      ;;
    *)
      warn "${app}: unexpected pre-resume state=${state}; waiting rather than issuing duplicate app.start"
      ;;
  esac

  if ! wait_running "${app}"; then
    diagnose_app "${app}"
    return 1
  fi

  if ! prepare_app_runtime "${app}"; then
    diagnose_app "${app}"
    return 1
  fi

  if ! NABLA_APP_HEALTH_TIMEOUT_SECONDS="$(app_timeout "${app}")"     bash "${HEALTH_GATE}" "${app}" && ! restart_unhealthy_once "${app}"; then
    warn "${app}: middleware RUNNING but container health did not converge"
    diagnose_app "${app}"
    return 1
  fi

  if ! verify_app_contracts "${app}"; then
    diagnose_app "${app}"
    return 1
  fi

  printf '%s READY %s in %ss\n' "$(date +%T)" "${app}" "$((SECONDS - started))"
  return 0
}

blocks_later_waves() {
  local app="$1"
  jq -e --arg app "${app}" \
    '.lifecycle_phase_by_app[$app].blocksLaterWaves != false' \
    "${state_dir}/resume-plan.json" >/dev/null
}

state_dir="$(latest_state_dir)"
before_boot_id="$(cat "${state_dir}/boot-id-before")"
current_boot_id="$(midclt_bounded system.boot_id | tr -d '"')"
[[ "${current_boot_id}" != "${before_boot_id}" || "${NABLA_RESUME_ALLOW_SAME_BOOT:-false}" == "true" ]] ||
  fail "refusing resume reconciliation before an actual reboot"

ready="$(midclt_bounded system.ready | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
[[ "${ready}" == "true" ]] || fail "TrueNAS system.ready is not true"

printf 'Reboot resume reconciliation mode=%s manifest=%s\n' "${MODE}" "${state_dir}"
wave_count="$(jq '.start_waves | length' "${state_dir}/resume-plan.json")"
total_failures=0

for ((i=0; i<wave_count; i++)); do
  mapfile -t wave < <(jq -r --argjson i "${i}" '.start_waves[$i][]' "${state_dir}/resume-plan.json")
  wave_failures=0
  blocking_failures=0
  non_blocking_failures=0
  printf '\n%s RESUME WAVE %s/%s (%s Apps)\n' "$(date +%T)" "$((i + 1))" "${wave_count}" "${#wave[@]}"

  for app in "${wave[@]}"; do
    app_failed=0
    state="$(app_state "${app}")"
    if [[ "${MODE}" == "--check" ]]; then
      printf '%-28s %s\n' "${app}" "${state}"
      if [[ "${state}" != "RUNNING" ]] ||
        ! NABLA_APP_HEALTH_TIMEOUT_SECONDS=1 \
          NABLA_APP_HEALTH_POLL_SECONDS=1 \
          bash "${HEALTH_GATE}" "${app}" >/dev/null 2>&1 ||
        ! verify_app_contracts "${app}" >/dev/null 2>&1; then
        app_failed=1
      fi
    elif ! start_or_wait_app "${app}"; then
      app_failed=1
    fi

    if ((app_failed == 0)); then
      continue
    fi

    wave_failures=$((wave_failures + 1))
    total_failures=$((total_failures + 1))
    if blocks_later_waves "${app}"; then
      blocking_failures=$((blocking_failures + 1))
    else
      non_blocking_failures=$((non_blocking_failures + 1))
      warn "${app}: lifecycle.blocksLaterWaves=false; recording failure but allowing unrelated later waves"
    fi
  done

  if ((wave_failures > 0)); then
    warn "wave $((i + 1)) has ${wave_failures} App failure(s): blocking=${blocking_failures} non_blocking=${non_blocking_failures}"
    if ((blocking_failures > 0 && i + 1 < wave_count)); then
      fail "dependency barrier: refusing to start later waves until blocking Apps in the current wave converge"
    fi
  fi
done

if ((total_failures > 0)); then
  fail "${total_failures} saved App(s) are not RUNNING"
fi

if [[ "${MODE}" == "--apply" ]]; then
  printf 'RESUMED\n' >"${state_dir}/phase"
fi
ok "all Apps from the frozen reboot resume manifest are RUNNING and container-stable"
