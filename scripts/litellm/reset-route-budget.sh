#!/usr/bin/env bash
# Remet à zéro le compteur 7 jours d'une route LiteLLM (max_budget d'un déploiement), sans redémarrage :
# LiteLLM relit ce compteur dans Redis. Le plafond lui-même (config.yaml) et le budget des clés ne changent pas.
# Usage : bw-session run -- scripts/litellm/reset-route-budget.sh <route> [check|apply]
# Décision du propriétaire à chaque apply : la dépense réelle de la fenêtre peut alors dépasser le plafond.
set -euo pipefail
route=${1:?usage: reset-route-budget.sh <route> [check|apply]}
mode=${2:-check}
[[ ${mode} == check || ${mode} == apply ]] || { echo "mode inconnu : ${mode}" >&2; exit 2; }
url=${LITELLM_URL:-http://172.17.0.24:4000}

item=$(bw list items --search nabla/prod/litellm | jq '.[] | select(.name=="nabla/prod/litellm")')
field() { jq -r --arg n "$1" '.fields[] | select(.name==$n) | .value' <<<"${item}"; }
redis_url=$(field REDIS_URL)
master=$(field LITELLM_TRUENAS_MASTER_KEY)
# redis://[utilisateur]:motdepasse@hôte:port[/base] ; mot de passe par l'environnement, jamais en argument.
[[ ${redis_url} =~ ^redis://[^:@/]*:([^@]+)@([^:/]+):([0-9]+)(/([0-9]+))?$ ]] || { echo "REDIS_URL non reconnue" >&2; exit 1; }
REDISCLI_AUTH=$(python3 -c 'import sys,urllib.parse; print(urllib.parse.unquote(sys.stdin.read().strip()))' <<<"${BASH_REMATCH[1]}")
export REDISCLI_AUTH
cli=(redis-cli --no-auth-warning -h "${BASH_REMATCH[2]}" -p "${BASH_REMATCH[3]}" -n "${BASH_REMATCH[5]:-0}")

ids=$(curl -fsS -m 60 -K <(printf 'header = "Authorization: Bearer %s"\n' "${master}") "${url}/model/info" |
  jq -r --arg r "${route}" '.data[] | select(.model_name==$r and .litellm_params.max_budget!=null) | "\(.model_info.id) \(.litellm_params.budget_duration) \(.litellm_params.max_budget)"')
[[ -n ${ids} ]] || { echo "route ${route} : aucun déploiement plafonné" >&2; exit 1; }
while read -r id window cap; do
  key=deployment_spend:${id}:${window}
  before=$("${cli[@]}" get "${key}")
  echo "${route} ${id:0:12} ${window} : ${before:-absent} / ${cap} USD, expire dans $("${cli[@]}" ttl "${key}") s"
  [[ ${mode} == apply && -n ${before} ]] || continue
  "${cli[@]}" set "${key}" 0 keepttl xx >/dev/null
  echo "remis à zéro ; retour arrière : set ${key} ${before} keepttl xx"
done <<<"${ids}"
