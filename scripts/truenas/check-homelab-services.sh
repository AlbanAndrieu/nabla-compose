#!/usr/bin/env bash
# Standalone read-only homelab health diagnostic; no reboot manifest required.
set -uo pipefail
DEEP=false
VERBOSE=false
for arg in "${@}"; do
  case "${arg}" in
    --deep) DEEP=true ;;
    --verbose) VERBOSE=true ;;
    *) printf 'usage: %s [--deep] [--verbose]\n' "${0}" >&2; exit 2 ;;
  esac
done
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${ROOT}/scripts/lib/common.sh"
nabla_ui_init
GREEN="${NABLA_UI_GREEN}" RED="${NABLA_UI_RED}"
YELLOW="${NABLA_UI_YELLOW}" RESET="${NABLA_UI_RESET}"

failed=0
warnings=0
# Chaque sonde est bornée : sous IO, le diagnostic entier dépassait 15 min et
# Pyroscope/FastAPI n'étaient jamais atteints (14/12/2026).
GATE_TIMEOUT="${NABLA_CHECK_GATE_TIMEOUT_SECONDS:-300}"
[[ "${GATE_TIMEOUT}" =~ ^[1-9][0-9]*$ ]] || { echo 'NABLA_CHECK_GATE_TIMEOUT_SECONDS must be a positive integer' >&2; exit 2; }

run_gate() {
  local name="${1}"
  shift
  local rc=0
  timeout "${GATE_TIMEOUT}" "${@}" >"${runtime_tmp}/${name}.log" 2>&1 || rc=$?
  if ((rc == 0)); then
    [[ "${VERBOSE}" == true ]] && cat "${runtime_tmp}/${name}.log"
    printf '%s✅ PASS %s%s\n' "${GREEN}" "${name}" "${RESET}"
  else
    ((rc == 124)) && printf '%s⏱️ TIMEOUT %s after %ss%s\n' "${RED}" "${name}" "${GATE_TIMEOUT}" "${RESET}"
    printf '%s❌ FAIL %s%s\n' "${RED}" "${name}" "${RESET}"
    tail -n 12 "${runtime_tmp}/${name}.log"
    failed=$((failed + 1))
  fi
}

if ! command -v midclt >/dev/null 2>&1 || ! command -v jq >/dev/null 2>&1; then
  echo 'ERROR: this diagnostic requires TrueNAS midclt and jq' >&2
  exit 2
fi

printf '🏠 Homelab health · topology-ordered checks\n'
# A full app.query collects every workload's stats and hits "Call timeout" on a loaded host.
apps_json="$(timeout 180 midclt call app.query '[]' '{"select":["id","name","state","version","custom_app"]}')" ||
  { echo 'FAIL app.query'; exit 2; }
if [[ "${DEEP}" == true ]]; then
  echo '🔗 Deep probes enabled'
fi
runtime_tmp="$(mktemp -d)"
trap 'rm -f "${runtime_tmp}"/apps.json "${runtime_tmp}"/plan.json "${runtime_tmp}"/*.log; rmdir "${runtime_tmp}" 2>/dev/null || true' EXIT
printf '%s\n' "${apps_json}" >"${runtime_tmp}/apps.json"
if python3 "${ROOT}/scripts/truenas/plan-app-lifecycle-order.py" \
  --apps "${runtime_tmp}/apps.json" --states RUNNING,DEPLOYING,CRASHED,ERROR \
  --services "${ROOT}/catalog/generated/operator-inventory.json" \
  --topology "${ROOT}/catalog/generated/operator-inventory.json" \
  >"${runtime_tmp}/plan.json"; then
  extra=()
  [[ "${DEEP}" == true ]] && extra+=(--deep)
  [[ "${VERBOSE}" == true ]] && extra+=(--verbose)
  python3 "${ROOT}/scripts/truenas/audit-homelab-service-dependencies.py" \
    --apps "${runtime_tmp}/apps.json" --plan "${runtime_tmp}/plan.json" "${extra[@]}" || failed=$((failed + 1))
else
  echo '❌ FAIL dependency plan unavailable'
  failed=$((failed + 1))
fi
unhealthy="$(jq -r '[.[] | select(.state == "CRASHED" or .state == "ERROR")] | length' <<<"${apps_json}")"
if ((unhealthy > 0)); then
  printf 'FAIL %d TrueNAS Apps in CRASHED/ERROR state\n' "${unhealthy}"
  failed=$((failed + 1))
fi

printf '\n🐳 Docker container health\n'
if command -v docker >/dev/null 2>&1; then
  if [[ "${VERBOSE}" == true ]]; then
    docker ps --format '{{.Names}}\t{{.Status}}'
  fi
  unhealthy_containers="$(docker ps --format '{{.Names}} {{.Status}}' | grep -Ei 'unhealthy|restarting' || true)"
  if [[ -n "${unhealthy_containers}" ]]; then
    printf '%s\n' "${unhealthy_containers}"
    printf '%s❌ FAIL Docker unhealthy/restarting containers detected%s\n' "${RED}" "${RESET}"
    failed=$((failed + 1))
  fi
  adapter_status="$(docker inspect --format '{{.State.Status}}' bitwarden-api 2>/dev/null || true)"
  if [[ "${adapter_status}" == exited || "${adapter_status}" == dead ]]; then
    printf '%s⚠️ WARN bitwarden-api adapter status=%s%s\n' "${YELLOW}" "${adapter_status}" "${RESET}"
    warnings=$((warnings + 1))
  fi
else
  echo 'WARN Docker CLI unavailable'
  warnings=$((warnings + 1))
fi

# Optional one-shot resource snapshot. Diagnostics only: no stop/restart actions.
if [[ "${DEEP}" == true ]]; then
  printf '\n📊 Docker resource consumers (CPU and memory)\n'
  if command -v docker >/dev/null 2>&1; then
    python3 "${ROOT}/scripts/truenas/diagnose-resource-consumers.py" --top 10 ||
      { echo '⚠️ WARN resource snapshot unavailable'; warnings=$((warnings + 1)); }
  else
    echo '⚠️ WARN resource snapshot skipped: Docker unavailable'
  fi
fi

if jq -e '.[] | select(.id == "dsomm" and .state == "RUNNING")' <<<"${apps_json}" >/dev/null; then
  run_gate dsomm python3 "${ROOT}/scripts/truenas/check-dsomm-post-reboot.py"
else
  echo 'WARN DSOMM not RUNNING; skipping DSOMM check'
  warnings=$((warnings + 1))
fi

# Observe profiling as a dependency, not just an open TCP port.
if jq -e '.[] | select(.id == "pyroscope" and .state == "RUNNING")' <<<"${apps_json}" >/dev/null; then
  if [[ -f "${ROOT}/scripts/truenas/diagnose-pyroscope.sh" ]]; then
    run_gate pyroscope bash "${ROOT}/scripts/truenas/diagnose-pyroscope.sh"
  else
    echo 'WARN Pyroscope diagnostic unavailable'
    warnings=$((warnings + 1))
  fi
fi

if [[ -f "${ROOT}/scripts/truenas/diagnose-fastapi-integrations.py" ]]; then
  run_gate fastapi-integrations python3 "${ROOT}/scripts/truenas/diagnose-fastapi-integrations.py"
else
  echo 'WARN FastAPI diagnostic unavailable'
  warnings=$((warnings + 1))
fi

if [[ -f "${ROOT}/scripts/ingress/audit-internal-routes.py" ]]; then
  run_gate ingress-routes python3 "${ROOT}/scripts/ingress/audit-internal-routes.py" --strict
else
  printf '%s⚠️ WARN ingress audit unavailable%s\n' "${YELLOW}" "${RESET}"
  warnings=$((warnings + 1))
fi

printf '\n📊 Homelab result: failures=%d warnings=%d\n' "${failed}" "${warnings}"
((failed == 0))
