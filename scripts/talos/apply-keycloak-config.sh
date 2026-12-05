#!/usr/bin/env bash
# Import the declarative Keycloak realms (kubernetes/keycloak/config-cli/realms)
# into Keycloak on Talos with the keycloak-config-cli Job.
#   --check (default)  render, validate the realm files and server-side dry-run; changes nothing
#   --apply            needs NABLA_RUNTIME_CHANGE_APPROVED=yes: replace the Job, wait, verify
# The admin password stays in the cluster Secret keycloak-runtime: never argv or output.
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
# shellcheck source=scripts/talos/lib/client-config.sh
source "${ROOT}/scripts/talos/lib/client-config.sh"
nabla_resolve_talos_client_config "${ROOT}"
# shellcheck source=scripts/lib/common.sh
source "${ROOT}/scripts/lib/common.sh"

MODE="${1:---check}"
KUSTOMIZATION="${ROOT}/kubernetes/keycloak/config-cli"
NAMESPACE=keycloak
# NodePort on the Talos node: the public route only serves /realms/ through Cloudflare.
KEYCLOAK_LAN_URL="${KEYCLOAK_LAN_URL:-http://172.17.0.50:30238}"

case "${MODE}" in
  --check | --apply) ;;
  *) fail "usage: bash $0 [--check|--apply]" ;;
esac
require_commands kubectl curl

for file in "${KUSTOMIZATION}"/realms/*.yaml; do
  grep -Eq '^realm: [a-z0-9-]+$' "${file}" || fail "${file##*/}: missing top-level realm"
  if grep -Eq '^realm: master$' "${file}"; then
    fail "${file##*/}: the master realm is administration-only and is not managed here"
  fi
done

kubectl -n "${NAMESPACE}" get secret keycloak-runtime -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' |
  grep -q . || fail "Secret keycloak-runtime has no KC_BOOTSTRAP_ADMIN_PASSWORD"
# A Job is immutable: name it after the realm ConfigMap hash so a changed realm
# gets a new Job and the server dry-run never collides with a finished one.
rendered="${TMPDIR:-/tmp}/keycloak-config-cli.$$.yaml"
trap 'rm -f "${rendered}"' EXIT
kubectl kustomize "${KUSTOMIZATION}" >"${rendered}"
hash="$(sed -n 's/^  name: keycloak-realms-\([a-z0-9]*\)$/\1/p' "${rendered}" | head -1)"
[[ -n "${hash}" ]] || fail "no generated keycloak-realms ConfigMap in the render"
JOB="keycloak-config-cli-${hash}"
sed -i "s/^  name: keycloak-config-cli\$/  name: ${JOB}/" "${rendered}"
grep -q "^  name: ${JOB}\$" "${rendered}" || fail "Job name not rewritten"
kubectl apply -f "${rendered}" --dry-run=server >/dev/null
ok "realm files valid, admin secret present (value not shown), server dry-run accepted"

if [[ "${MODE}" == "--check" ]]; then
  info "CHECK ONLY: nothing imported. Re-run with --apply and NABLA_RUNTIME_CHANGE_APPROVED=yes."
  exit 0
fi
[[ "${NABLA_RUNTIME_CHANGE_APPROVED:-}" == "yes" ]] ||
  fail "set NABLA_RUNTIME_CHANGE_APPROVED=yes after reviewing the realm files"

# Always re-import, even for an unchanged realm: it reverts admin-console drift.
kubectl -n "${NAMESPACE}" delete job -l app.kubernetes.io/managed-by=nabla-compose --ignore-not-found --wait=true
kubectl apply -f "${rendered}"
# Stop at the first terminal condition: `kubectl wait` would sit out the timeout on a failure.
state=""
for _ in $(seq 120); do
  state="$(kubectl -n "${NAMESPACE}" get job "${JOB}" -o jsonpath='{.status.conditions[?(@.status=="True")].type}')"
  [[ "${state}" == *Complete* || "${state}" == *Failed* ]] && break
  sleep 5
done
if [[ "${state}" != *Complete* ]]; then
  kubectl -n "${NAMESPACE}" logs "job/${JOB}" --tail=80 | grep -E 'ERROR|Caused by' || true
  fail "keycloak-config-cli did not complete (${state:-timeout})"
fi
kubectl -n "${NAMESPACE}" logs "job/${JOB}" --tail=20

mapfile -t realms < <(sed -n 's/^realm: //p' "${KUSTOMIZATION}"/realms/*.yaml)
for realm in "${realms[@]}"; do
  status="$(curl -sS -o /dev/null -m 10 -w '%{http_code}' \
    "${KEYCLOAK_LAN_URL}/realms/${realm}/.well-known/openid-configuration" || true)"
  [[ "${status}" == "200" ]] || fail "realm ${realm} not served after import (HTTP ${status:-none})"
  ok "realm ${realm} imported and served"
done
