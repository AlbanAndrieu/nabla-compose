#!/usr/bin/env bash
# agent-pass-gate — porte shell avant une passe roadmap planifiée (23/12/2026).
#
# Le CPU décide, le modèle n'est appelé que s'il y a du travail : une passe à vide
# (ACTIONABLE : non) coûtait ~0,65M token de contexte relu pour recopier le verdict du triage.
# Chaque passe actionnable démarre une session Claude neuve et courte (pas de /loop dans
# une session longue), avec le résultat du triage en entrée, et un modèle adapté au travail.
#
# Usage : agent-pass-gate.sh <clone>          (cron ou timer, toutes les 2 h)
# Variables : AGENT_PASS_MODEL (force le modèle), AGENT_PASS_CODE_MODEL (défaut opus),
#             AGENT_PASS_LIGHT_MODEL (défaut sonnet), AGENT_PASS_PERMISSION_MODE (défaut auto),
#             AGENT_PASS_OPS_DIR (défaut ~/w/nabla-ops), AGENT_PASS_DRY_RUN=1 (n'appelle pas claude).
set -euo pipefail

root=$(cd "${1:?usage: agent-pass-gate.sh <clone>}" && pwd)
ops=${AGENT_PASS_OPS_DIR:-${HOME}/w/nabla-ops}
mkdir -p "${ops}/logs" "${ops}/tmp"
run_id=pass-$(date +%Y%m%dT%H%M%S)
log=${ops}/logs/agent-pass-$(basename "${root}")-${run_id#pass-}.log

# Une seule passe à la fois par clone : un cron qui chevauche une passe longue sort sans rien faire.
exec 9>"${ops}/tmp/agent-pass-gate-$(basename "${root}").lock"
flock -n 9 || { echo "agent-pass-gate : passe déjà en cours" >>"${log}"; exit 0; }

triage() { python3 "${root}/scripts/agent-pass-triage.py" "$@" --repo-root "${root}" --run-id "${run_id}"; }

# La porte de qualité tourne en arrière-plan : `start` répond EN_COURS jusqu'à son verdict (borné).
for _ in $(seq 1 "${AGENT_PASS_GATE_POLLS:-12}"); do
  rc=0
  out=$(triage start 2>&1) || rc=$?
  grep -q '^EN_COURS' <<<"${out}" || break
done
printf '%s\n' "${out}" >>"${log}"

# Branche protégée, arbre non commité (une autre session travaille dans ce clone) ou échec
# d'automatisation : rien que le modèle puisse trancher seul, le journal suffit.
if ((rc != 0)) || grep -q '^EN_COURS' <<<"${out}"; then
  echo "agent-pass-gate : triage non exploitable (rc=${rc}), modèle non appelé" >>"${log}"
  exit 0
fi

if grep -q '^ACTIONABLE : non' <<<"${out}"; then
  triage report >>"${log}" 2>&1 || true
  echo "agent-pass-gate : rien d'actionnable, modèle non appelé" >>"${log}"
  exit 0
fi

# Du code à écrire (ligne de roadmap, CI rouge, porte en échec) : modèle fort ; sinon
# (conflit, rebase, reprise de PR) un modèle plus léger suffit.
if [[ -n ${AGENT_PASS_MODEL:-} ]]; then
  model=${AGENT_PASS_MODEL}
elif grep -qE '^[0-9]+\. (ROADMAP_H|MASTER_CI_RED|PR_RED|GATE_)' <<<"${out}"; then
  model=${AGENT_PASS_CODE_MODEL:-opus}
else
  model=${AGENT_PASS_LIGHT_MODEL:-sonnet}
fi
echo "agent-pass-gate : passe confiée à ${model}" >>"${log}"

prompt="/nabla-roadmap-loop
PASS_RUN_ID=${run_id}. Le triage est déjà fait (ne pas relancer start) :
${out}"

if [[ ${AGENT_PASS_DRY_RUN:-} == 1 ]]; then
  echo "agent-pass-gate : DRY_RUN, claude non appelé" >>"${log}"
  exit 0
fi

cd "${root}"
AGENT_PASS_OWNER=${run_id} PASS_RUN_ID=${run_id} claude -p "${prompt}" --model "${model}" \
  --permission-mode "${AGENT_PASS_PERMISSION_MODE:-auto}" --output-format text >>"${log}" 2>&1 || {
  echo "agent-pass-gate : claude a échoué (rc=$?)" >>"${log}"
  exit 1
}
