#!/usr/bin/env bash
# Configure le canvas OpenHands (SF-05, décision du propriétaire du 17/12/2026) :
#   - profil LLM « coder » sur LiteLLM TrueNAS, groupe coder (gpt-5.3-codex puis relais
#     OpenAI ; ni Claude ni modèle local, contrairement à gpt-4.1 qui finit sur bonsai), clé openhands ;
#   - secrets GITHUB_TOKEN et GH_TOKEN = jeton fine-grained de la devbox OpenClaw
#     (5 dépôts, Contents + Pull requests, ni Workflows ni Administration).
# Prérequis : kubectl sur le cluster Talos, sortie GitHub (kubernetes/openhands/github-egress.yaml).
# Usage : bw-session run scripts/talos/configure-openhands-llm-github.sh check|apply
# Rollback : apply avec OPENHANDS_MODEL=litellm_proxy/gpt-4.1, puis
#   DELETE /api/settings/secrets/GITHUB_TOKEN et /GH_TOKEN (voir kubernetes/openhands/README.md).
# Aucune valeur secrète n'est affichée ni passée en argument de commande.
set -euo pipefail

action=${1:-check}
model=${OPENHANDS_MODEL:-litellm_proxy/coder}
port=${OPENHANDS_LOCAL_PORT:-18800}
base=http://127.0.0.1:${port}

field() { bw get item "$1" | jq -er --arg f "$2" '.fields[] | select(.name == $f) | .value'; }

kubectl -n openhands port-forward --address 127.0.0.1 svc/openhands "${port}:8000" >/dev/null 2>&1 &
pf=$!
trap 'kill "${pf}" 2>/dev/null || true' EXIT
for _ in $(seq 20); do
  curl -fsS -o /dev/null "${base}/alive" 2>/dev/null && break
  sleep 1
done

session=$(kubectl -n openhands get secret openhands-keys -o jsonpath='{.data.sessionApiKey}' | base64 -d)
# En-tête passé par un fichier de config curl (descripteur dédié, stdin reste au corps
# JSON) : jamais dans la ligne de commande.
api() { curl -fsS -K <(printf 'header = "X-Session-API-Key: %s"\n' "${session}") "$@"; }

if [[ ${action} == check ]]; then
  api "${base}/api/profiles/coder" | jq -c '{model: .config.model, base_url: .config.base_url, api_key_set: (.config.api_key != null)}'
  api "${base}/api/settings/secrets" | jq -c '[.secrets[]? | (.name // .)]'
  exit 0
fi
[[ ${action} == apply ]] || { echo "usage: $0 check|apply" >&2; exit 2; }

litellm_key=$(field nabla/prod/openhands OPENHANDS_LITELLM_API_KEY)
github_token=$(field nabla/prod/github GITHUB_ACCESS_TOKEN_OPENCLAW_DEVBOX)
[[ -n ${litellm_key} && -n ${github_token} ]] || { echo "secret manquant dans Vaultwarden" >&2; exit 3; }

# Profil : on repart de la config existante pour ne changer que modèle, URL et clé.
api "${base}/api/profiles/coder" \
  | jq --arg m "${model}" --arg k "${litellm_key}" \
      '{llm: (.config + {model: $m, base_url: "http://172.17.0.24:4000", api_key: $k})}' \
  | api -X POST -H 'Content-Type: application/json' --data-binary @- "${base}/api/profiles/coder" >/dev/null
api -X POST "${base}/api/profiles/coder/activate" >/dev/null

for name in GITHUB_TOKEN GH_TOKEN; do
  jq -n --arg n "${name}" --arg v "${github_token}" \
      '{name: $n, value: $v, description: "Jeton fine-grained devbox OpenClaw (5 dépôts, PR Draft)"}' \
    | api -X PUT -H 'Content-Type: application/json' --data-binary @- "${base}/api/settings/secrets" >/dev/null
done
unset litellm_key github_token
echo "OPENHANDS_CONFIGURED model=${model} secrets=GITHUB_TOKEN,GH_TOKEN"
