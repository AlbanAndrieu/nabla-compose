#!/usr/bin/env bash
# Lance une tâche OpenHands (profil d'agent actif, LLM coder) et attend sa fin.
#
# Une conversation créée par l'API ne reçoit pas les secrets enregistrés
# (recette SF-05 du 20/12) : GITHUB_TOKEN et GH_TOKEN sont référencés par
# LookupSecret vers l'API locale du canvas, qui les résout au besoin. La clé de
# session n'est ni affichée ni écrite sur disque ; seule la réponse finale sort.
#
# Usage : start-openhands-task.sh <consigne.txt> [max_iterations]
set -euo pipefail

# The old Canvas launcher can only attest its global active profile. It must
# never be used for an explicit route; the canonical worker handles v1.
if [[ ${AGENT_PASS_ROUTING:-legacy} != legacy || ${OPENHANDS_ROUTING_V1:-0} == 1 ]]; then
  echo "OPENHANDS_STATUS=route_refused; use canonical pass-routing executor" >&2
  exit 2
fi

task=${1:?usage: $0 <consigne.txt> [max_iterations]}
max_iterations=${2:-60}
[[ -s ${task} ]] || { echo "consigne absente ou vide : ${task}" >&2; exit 2; }
port=${OPENHANDS_LOCAL_PORT:-18802}
base=http://127.0.0.1:${port}

kubectl -n openhands port-forward --address 127.0.0.1 svc/openhands "${port}:8000" >/dev/null 2>&1 &
pf=$!
trap 'kill "${pf}" 2>/dev/null || true' EXIT
for _ in $(seq 20); do
  curl -fsS -o /dev/null "${base}/alive" 2>/dev/null && break
  sleep 1
done

session=$(kubectl -n openhands get secret openhands-keys -o jsonpath='{.data.sessionApiKey}' | base64 -d)
api() { curl -fsS -K <(printf 'header = "X-Session-API-Key: %s"\n' "${session}") "$@"; }

profiles=$(api "${base}/api/agent-profiles")
profile=$(jq -er '.active_agent_profile_id' <<<"${profiles}")
# Jamais de modèle Claude (propriétaire, 23/12), ni de profil illisible : refuser avant toute dépense.
# Vérifier le modèle du profil d'agent actif, celui que la conversation utilise, pas un nom supposé ;
# un profil ACP (Claude Code, Codex) n'a pas de llm_profile_ref et choisit son modèle seul : refusé.
llm=$(jq -er --arg p "${profile}" '.profiles[] | select(.id == $p and .agent_kind == "openhands") | .llm_profile_ref
    | select(test("^[A-Za-z0-9][A-Za-z0-9._-]*$"))' <<<"${profiles}") \
  || { echo "profil d'agent actif sans modèle vérifiable : passe refusée" >&2; exit 4; }
model=$(api "${base}/api/profiles/${llm}" | jq -er '.config.model') \
  || { echo "modèle du profil ${llm} illisible : passe refusée" >&2; exit 4; }
echo "OPENHANDS_MODEL=${model}"
if grep -qiE 'claude|anthropic|sonnet|opus|haiku|fable' <<<"${model}"; then
  echo "modèle Claude refusé pour une passe : ${model}" >&2
  exit 4
fi
id=$(jq -n --rawfile t "${task}" --arg p "${profile}" --arg k "${session}" --argjson n "${max_iterations}" '{
    agent_profile_id: $p, workspace: {working_dir: "workspace/task"},
    max_iterations: $n, stuck_detection: true, autotitle: true,
    initial_message: {role: "user", content: [{type: "text", text: $t}]},
    secrets: (["GITHUB_TOKEN", "GH_TOKEN"] | map({key: ., value: {kind: "LookupSecret",
      url: ("http://127.0.0.1:8000/api/settings/secrets/" + .),
      headers: {"X-Session-API-Key": $k}}}) | from_entries)}' \
  | api -X POST -H 'Content-Type: application/json' --data-binary @- "${base}/api/conversations" \
  | jq -er '.id')
echo "OPENHANDS_CONVERSATION=${id}"

# La conversation démarre seule ; au-delà de 30 min, la laisser tourner et rendre la main.
status=unknown
turns=90
wait_end() {
  while ((turns-- > 0)); do
    # Le canvas se relance quand son agent-server ne répond plus : ne pas abandonner le suivi sur un
    # appel raté, relancer la redirection de port et réessayer au tour suivant.
    if ! status=$(api "${base}/api/conversations/${id}" | jq -r '.execution_status'); then
      status=unreachable
      kill "${pf}" 2>/dev/null || true
      kubectl -n openhands port-forward --address 127.0.0.1 svc/openhands "${port}:8000" >/dev/null 2>&1 &
      pf=$!
    fi
    [[ ${status} =~ ^(finished|error|stuck|paused|waiting_for_confirmation)$ ]] && return 0
    sleep "${OPENHANDS_POLL_SECONDS:-20}"
  done
}
final_response() { api "${base}/api/conversations/${id}/agent_final_response" | jq -r '.response'; }
delivered() { grep -qE '/pull/[0-9]+|AUCUNE_PR' <<<"$1"; }

wait_end
response=
[[ ${status} != finished ]] || response=$(final_response)
# Un message sans appel d'outil termine la conversation (23/12 17:16 : « je vais maintenant livrer »,
# branche poussée sans commit) : relancer la même conversation, deux fois au plus.
for _ in 1 2; do
  if [[ ${status} != finished ]] || delivered "${response}"; then break; fi
  echo "OPENHANDS_CONTINUE=1"
  jq -n '{role: "user", run: true, content: [{type: "text", text:
      "Continue : le travail annoncé n'"'"'est pas livré. Appelle les outils maintenant. N'"'"'écris un message sans outil que pour la réponse finale : URL de la PR, ou AUCUNE_PR avec la raison."}]}' \
    | api -X POST -H 'Content-Type: application/json' --data-binary @- "${base}/api/conversations/${id}/events" >/dev/null || break
  sleep "${OPENHANDS_POLL_SECONDS:-20}" # laisser l'exécution repartir avant de relire le statut
  wait_end
  [[ ${status} != finished ]] || response=$(final_response)
done
echo "OPENHANDS_STATUS=${status}"
# Cause d'un arrêt en erreur, lue par le CPU plutôt que par un modèle (23/12 : invalid_encrypted_content de LiteLLM).
if [[ ${status} == error ]]; then
  api "${base}/api/conversations/${id}/events/search?limit=100" \
    | jq -r '[.items[]? | select(.kind == "ConversationErrorEvent")] | last | select(.)
      | "OPENHANDS_ERROR=\(.code // "?") \((.detail // "") | gsub("\\s+"; " ") | .[:240])"' || true
fi
# Coût relevé par OpenHands, pour comparer les passes ; « inconnu » plutôt que zéro s'il manque.
stats=$(api "${base}/api/conversations/${id}") || stats='{}'
cost=$(jq -r '[.stats.usage_to_metrics // {} | .[].accumulated_cost // empty] | if length > 0 then add else "inconnu" end' <<<"${stats}") || cost=inconnu
echo "OPENHANDS_COST_USD=${cost}"
# Jetons détaillés : le coût ci-dessus suit le tarif plein du proxy, alors qu'une passe relit ~96 % de son
# contexte depuis le cache (passe du site du 23/12 : 2,1 M d'entrée dont 2,0 M en cache). On compare les passes là-dessus.
jq -r '[.stats.usage_to_metrics // {} | .[].accumulated_token_usage // empty] | if length == 0 then "inconnu" else
    (map(.prompt_tokens // 0) | add) as $p | (map(.cache_read_tokens // 0) | add) as $c
    | "entrée=\($p) cache=\($c) sortie=\(map(.completion_tokens // 0) | add) raisonnement=\(map(.reasoning_tokens // 0) | add) contexte_tour=\(map(.per_turn_token // 0) | max)" end' \
  <<<"${stats}" | sed 's/^/OPENHANDS_TOKENS=/' || echo "OPENHANDS_TOKENS=inconnu"
[[ ${status} == finished ]] || exit 1
printf '%s\n' "${response}"
delivered "${response}" || { echo "OPENHANDS_DELIVERY=NONE : fini sans PR ni raison" >&2; exit 5; }
