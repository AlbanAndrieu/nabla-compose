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

profile=$(api "${base}/api/agent-profiles" | jq -er '.active_agent_profile_id')
# Jamais de modèle Claude (propriétaire, 23/12), ni de profil illisible : refuser avant toute dépense.
model=$(api "${base}/api/profiles/coder" | jq -er '.config.model') \
  || { echo "modèle du profil coder illisible : passe refusée" >&2; exit 4; }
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
for _ in $(seq 90); do
  # Le canvas se relance quand son agent-server ne répond plus : ne pas abandonner le suivi sur un
  # appel raté, relancer la redirection de port et réessayer au tour suivant.
  if ! status=$(api "${base}/api/conversations/${id}" | jq -r '.execution_status'); then
    status=unreachable
    kill "${pf}" 2>/dev/null || true
    kubectl -n openhands port-forward --address 127.0.0.1 svc/openhands "${port}:8000" >/dev/null 2>&1 &
    pf=$!
  fi
  [[ ${status} =~ ^(finished|error|stuck|paused|waiting_for_confirmation)$ ]] && break
  sleep 20
done
echo "OPENHANDS_STATUS=${status}"
# Coût relevé par OpenHands, pour comparer les passes ; « inconnu » plutôt que zéro s'il manque.
cost=$(api "${base}/api/conversations/${id}" \
  | jq -r '[.stats.usage_to_metrics // {} | .[].accumulated_cost // empty] | if length > 0 then add else "inconnu" end') || cost=inconnu
echo "OPENHANDS_COST_USD=${cost}"
[[ ${status} == finished ]] || exit 1
api "${base}/api/conversations/${id}/agent_final_response" | jq -r '.response'
