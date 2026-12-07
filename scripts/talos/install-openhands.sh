#!/usr/bin/env bash
# OpenHands pilot (H11 / SF-05) on nabla-talos, from a plan validated by
# prepare-openhands.py: namespace + deny-all, local PV/PVC on the factory node,
# generated keys, the validated render (no Helm release), then the agent-server
# workers. check is read-only; apply is idempotent and never rotates a key
# (OH_SECRET_KEY encrypts the stored settings).
# Rollback: kubectl delete -f <plan>/lan-access.yaml -f <plan>/agent-servers.yaml -f <plan>/rendered.yaml
# keeps the namespace, PVC/PV (Retain), data and keys.
# Usage: OPENHANDS_CHART_ROOT=<clone at the locked commit> scripts/talos/install-openhands.sh check|apply
set -euo pipefail
umask 077

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${ROOT}/scripts/lib/common.sh"
# shellcheck source=lib/client-config.sh
source "${ROOT}/scripts/talos/lib/client-config.sh"
nabla_resolve_talos_client_config "${ROOT}"

MODE="${1:-check}"
NODE="taloswk01"
NS="openhands"
CHART_ROOT="${OPENHANDS_CHART_ROOT:?set OPENHANDS_CHART_ROOT to an OpenHands clone at the locked commit}"
PLAN="${OPENHANDS_PLAN_DIR:-${HOME}/w/nabla-ops/openhands-plan-$(date +%Y%m%dT%H%M%S)}"
PY="${ROOT}/.venv/bin/python"
[[ -x "${PY}" ]] || PY=python3
[[ "${MODE}" == check || "${MODE}" == apply ]] || fail "usage: $0 check|apply"
require_commands kubectl jq openssl

kubectl get node "${NODE}" -o jsonpath='{.metadata.labels.node-role\.nabla/factory-control}' | grep -qx true ||
  fail "${NODE} lacks node-role.nabla/factory-control=true (just talos-factory-worker-apply)"
"${PY}" "${ROOT}/scripts/talos/prepare-openhands.py" --chart-root "${CHART_ROOT}" \
  --local-node "${NODE}" --output-dir "${PLAN}" >/dev/null
printf 'PLAN: %s (render %s)\n' "${PLAN}" "$(jq -r .render_sha256 "${PLAN}/receipt.json")"
mapfile -t WORKERS < <(jq -r '.agent_servers[]' "${PLAN}/receipt.json")

if [[ "${MODE}" == check ]]; then
  kubectl apply --dry-run=server -f "${PLAN}/local-storage.yaml"
  if kubectl get namespace "${NS}" >/dev/null 2>&1; then
    kubectl apply --dry-run=server -f "${PLAN}/namespace-policy.yaml" -f "${PLAN}/pvc.yaml" \
      -f "${PLAN}/rendered.yaml" -f "${PLAN}/agent-servers.yaml" -f "${PLAN}/lan-access.yaml"
  else
    echo "READ_ONLY: namespace ${NS} absent, namespaced objects not dry-run server-side"
  fi
  exit 0
fi

# Adds each missing key from a private temp file; existing keys are never rewritten.
# A key named <worker>.json holds an agent-server config file, never an env value.
ensure_secret_keys() {
  local name="$1" tmp key
  shift
  tmp="$(mktemp -d)"
  trap 'rm -rf "${tmp}"' RETURN
  if ! kubectl -n "${NS}" get secret "${name}" >/dev/null 2>&1; then
    kubectl -n "${NS}" create secret generic "${name}" >/dev/null
  fi
  for key in "$@"; do
    if [[ -z "$(kubectl -n "${NS}" get secret "${name}" -o "jsonpath={.data.${key//./\\.}}")" ]]; then
      if [[ "${key}" == *.json ]]; then
        jq -cn --arg s "$(openssl rand -hex 32)" '{session_api_keys: [$s]}' >"${tmp}/value"
      else
        openssl rand -hex 32 | tr -d '\n' >"${tmp}/value"
      fi
      jq -n --arg k "${key}" --arg v "$(base64 -w0 <"${tmp}/value")" '{data: {($k): $v}}' >"${tmp}/patch.json"
      kubectl -n "${NS}" patch secret "${name}" --type merge --patch-file "${tmp}/patch.json" >/dev/null
      printf 'KEY: %s/%s generated (not displayed)\n' "${name}" "${key}"
    fi
  done
}

kubectl apply -f "${PLAN}/namespace-policy.yaml"
kubectl apply -f "${PLAN}/local-storage.yaml" -f "${PLAN}/pvc.yaml"
ensure_secret_keys openhands-keys ohSecretKey sessionApiKey
ensure_secret_keys openhands-agent-servers "${WORKERS[@]/%/.json}"
kubectl apply -f "${PLAN}/rendered.yaml"
kubectl apply -f "${PLAN}/agent-servers.yaml"
kubectl apply -f "${PLAN}/lan-access.yaml"
kubectl -n "${NS}" rollout status statefulset/openhands --timeout=20m
for worker in "${WORKERS[@]}"; do
  kubectl -n "${NS}" rollout status "deployment/agent-server-${worker}" --timeout=20m
done
echo "NEXT: https://openhands.int.albandrieu.com (Traefik TrueNAS -> NodePort 30800 on ${NODE})"
