#!/usr/bin/env bash
# Secret Kubernetes des passes OpenHands lancées sur un worker (23/12/2026).
#
# Un worker agent-server n'a ni profil LLM ni secrets enregistrés (volumes emptyDir) : le lanceur
# des passes (nabla-openclaw scripts/coder/openhands-pass.py, cible worker) lit ce secret par
# kubectl et passe clé LiteLLM et jeton GitHub dans la requête de conversation. Le cron n'a ainsi
# pas besoin de Vaultwarden. Mêmes valeurs que le canvas (configure-openhands-llm-github.sh).
# Usage : bw-session run scripts/talos/sync-openhands-pass-secret.sh check|apply
# Rollback : kubectl -n openhands delete secret openhands-pass-runtime
# Aucune valeur n'est affichée ni passée en argument de commande.
set -euo pipefail

action=${1:-check}
name=openhands-pass-runtime
field() { bw get item "$1" | jq -er --arg f "$2" '.fields[] | select(.name == $f) | .value'; }

if kubectl -n openhands get secret "${name}" -o json 2>/dev/null |
  jq -e '.data.LITELLM_API_KEY and .data.GITHUB_TOKEN' >/dev/null; then
  state=PRESENT
else
  state=ABSENT
fi
echo "openhands_pass_secret=${state} ${name}"
[[ ${action} == apply ]] || { [[ ${state} == PRESENT ]] && exit 0 || exit 3; }

# Clé openhands-pass (23/12) : budget séparé de la clé openhands du canvas.
litellm_key=$(field nabla/prod/openhands OPENHANDS_PASS_LITELLM_API_KEY)
github_token=$(field nabla/prod/github GITHUB_ACCESS_TOKEN_OPENCLAW_DEVBOX)
[[ -n ${litellm_key} && -n ${github_token} ]] || { echo "secret manquant dans Vaultwarden" >&2; exit 3; }
# Manifeste sur stdin : les valeurs ne passent ni en argument ni sur disque.
jq -n --arg n "${name}" --arg k "${litellm_key}" --arg g "${github_token}" '{
    apiVersion: "v1", kind: "Secret", type: "Opaque",
    metadata: {name: $n, namespace: "openhands", labels: {"app.kubernetes.io/part-of": "openhands"}},
    stringData: {LITELLM_API_KEY: $k, GITHUB_TOKEN: $g}}' | kubectl apply -f - >/dev/null
unset litellm_key github_token
echo "openhands_pass_secret=APPLIED ${name}"
