#!/usr/bin/env bash
# agent-pass-gate — porte shell avant une passe roadmap planifiée (23/12/2026).
#
# Le CPU décide, le modèle n'est appelé que s'il y a du travail : une passe à vide
# (ACTIONABLE : non) coûtait ~0,65M token de contexte relu pour recopier le verdict du triage.
# Jamais de modèle Claude pour les passes (propriétaire, 23/12) : la passe part vers OpenHands sur
# Talos (LLM LiteLLM), par scripts/talos/start-openhands-task.sh, qui refuse tout profil Claude.
# Une passe = au plus une réparation et une tâche OpenSpec `[hors-ligne]`, donc un contexte court.
#
# Usage : agent-pass-gate.sh <clone>          (cron ou timer, toutes les 2 h)
# Variables : AGENT_PASS_MAX_ITEMS (défaut 2), AGENT_PASS_OPENHANDS_ITERATIONS (défaut 60),
#             AGENT_PASS_OPS_DIR (défaut ~/w/nabla-ops), AGENT_PASS_DRY_RUN=1 (écrit la consigne, ne lance rien).
set -euo pipefail

root=$(cd "${1:?usage: agent-pass-gate.sh <clone>}" && pwd)
ops=${AGENT_PASS_OPS_DIR:-${HOME}/w/nabla-ops}
mkdir -p "${ops}/logs" "${ops}/tmp"
run_id=pass-$(date +%Y%m%dT%H%M%S)
log=${ops}/logs/agent-pass-$(basename "${root}")-${run_id#pass-}.log

# Une seule passe à la fois par clone : un cron qui chevauche une passe longue sort sans rien faire.
exec 9>"${ops}/tmp/agent-pass-gate-$(basename "${root}").lock"
flock -n 9 || { echo "agent-pass-gate : passe déjà en cours" >>"${log}"; exit 0; }

export AGENT_PASS_OFFLINE=1 AGENT_PASS_MAX_ITEMS="${AGENT_PASS_MAX_ITEMS:-2}"

# Branche de passe : sur master ou sur une branche déjà fusionnée (amont supprimé), le triage
# refuse (PROTECTED_BRANCH) et chaque passe resterait vide ; repartir d'origin/master si l'arbre est propre.
if [[ -z $(git -C "${root}" status --porcelain) ]] && git -C "${root}" fetch -q --prune origin 2>>"${log}"; then
  branch=$(git -C "${root}" symbolic-ref --quiet --short HEAD || true)
  track=$(git -C "${root}" for-each-ref --format='%(upstream:track)' "refs/heads/${branch}")
  if [[ ${branch} == master || ${branch} == main || ${track} == "[gone]" ]]; then
    pass=feat/roadmap-pass-$(date +%Y%m%d)
    git -C "${root}" switch -q "${pass}" 2>/dev/null || git -C "${root}" switch -q -c "${pass}" origin/master
    echo "agent-pass-gate : ${branch} fusionnée ou protégée, passe sur ${pass}" >>"${log}"
  fi
fi

triage() { python3 "${root}/scripts/agent-pass-triage.py" "$@" --repo-root "${root}" --run-id "${run_id}"; }

# `start` marque les lignes proposées comme vues (sautées 24 h) : si le modèle ne tourne pas,
# rendre l'état d'avant, sinon un échec d'authentification fait perdre une journée de passes.
seen=$(git -C "${root}" rev-parse --absolute-git-dir 2>/dev/null || true)/agent-pass/roadmap-seen.json
if [[ -f ${seen} ]]; then cp -p "${seen}" "${seen}.gate"; else rm -f "${seen}.gate"; fi
restore_seen() { if [[ -f ${seen}.gate ]]; then mv -f "${seen}.gate" "${seen}"; else rm -f "${seen}"; fi; }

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

cd "${root}"
# L'agent du pod ne voit ni ce clone ni la workstation : la consigne embarque le résultat
# des commandes des ITEMS (lecture seule, produites par notre triage), bornées en taille.
slug=$(git remote get-url origin 2>/dev/null | sed -E 's#^.*github\.com[:/]##; s#\.git$##' || true)
[[ ${slug} =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || slug=AlbanAndrieu/$(basename "${root}")
# Branche au nom de la tâche : le triage saute la tâche tant que cette PR est ouverte.
key=$(sed -nE 's/^[0-9]+\. TASK_([a-z0-9-]+) : .*/\1/p' <<<"${out}" | head -1)
branch=openhands/${key:-roadmap-pass-$(date +%Y%m%d)}
task=${ops}/tmp/openhands-${run_id}.txt
{
  cat <<EOF
Passe roadmap ${run_id} du dépôt GitHub ${slug}, langue : français.
1. git clone --depth 50 --no-recurse-submodules https://github.com/${slug} (GITHUB_TOKEN), branche
   ${branch} depuis master. Lire AGENTS.md avant tout changement ; pour un élément TASK_, lire aussi
   proposal.md, design.md et la spec du même dossier, rien d'autre au départ.
   Conteneur : 2 CPU et 4 Gio partagés avec le serveur de l'agent, sortie réseau vers GitHub seulement
   (ni PyPI ni téléchargement d'interpréteur). Tests uniquement par
   « timeout 600 ${AGENT_PASS_OPENHANDS_PYTHON:-/home/openhands/workspace/.nabla/venv-test/bin/python} -m pytest -q <fichiers ciblés> »
   (venv hors ligne de scripts/talos/seed-openhands-test-venv.sh) ; jamais pip/uv install, ni la suite
   complète, ni mise/just/pre-commit : un conteneur saturé tue la passe (23/12).
2. Traiter les éléments ci-dessous, dans l'ordre.
   - TASK_ : se code et se teste ici. Test ciblé qui échoue, correction minimale, test qui passe, puis
     cocher la tâche dans tasks.md avec la preuve. Trop large : livrer une première tranche utile et
     laisser la tâche ouverte avec le reste précisé.
   - PR_ : corriger sur la branche de cette PR, sans force-push ; claim d'un autre agent : sauter.
   - ROADMAP_ : extraire la plus petite part codable ici, l'ajouter comme tâche « [hors-ligne] » au
     tasks.md du changement lié et la livrer.
3. L'absence de TrueNAS, SSH ou coffre ne bloque jamais la livraison : coder, tester hors ligne, pousser,
   et écrire DEPLOYED/ACCEPTED NOT_RUN avec la commande de réception exacte.
4. Personne ne répond pendant la passe : ne poser aucune question. Une décision semble nécessaire ?
   La contester d'abord : si un choix réversible, gratuit et sûr existe, l'appliquer et continuer.
   Seuls restent au propriétaire : dépense nouvelle, perte de données, exposition WAN ou authentification
   affaiblie, secret ou clé matérielle, merge et déploiement. Dans ce cas, livrer tout le reste et noter
   dans la PR, section « Décisions différées » : question, défaut appliqué, pourquoi lui seul peut trancher.
5. Un commit par élément, message conventionnel en français ; pousser et ouvrir une PR Draft (gh) avec
   Résumé, Preuves (sorties de tests), Risque de fusion, Décisions différées, statut CODED/TESTED.
   La porte complète agent-pre-push ne tourne pas ici : la déclarer NOT_RUN.
Interdits : merge, push sur master, PR Ready, contourner un hook, afficher un secret, affaiblir un test.
Un message sans appel d'outil termine la passe : n'en écrire qu'un, à la toute fin, jamais une annonce.
Réponse finale : URL de la PR (ou AUCUNE_PR avec la raison) et une ligne par élément.

Triage :
${out}

Contenu des éléments :
EOF
  grep -E '^[0-9]+\. [A-Za-z_0-9#-]+ : ' <<<"${out}" | while IFS= read -r line; do
    printf -- '--- %s\n' "${line%% : *}"
    timeout 60 bash -c "${line#* : }" 2>&1 | head -c 3000 || true
    printf '\n'
  done
} >"${task}"

if [[ ${AGENT_PASS_DRY_RUN:-} == 1 ]]; then
  echo "agent-pass-gate : DRY_RUN, OpenHands non appelé (${task})" >>"${log}"
  restore_seen
  exit 0
fi

echo "agent-pass-gate : passe confiée à OpenHands (${task})" >>"${log}"
rc=0
bash "${root}/scripts/talos/start-openhands-task.sh" "${task}" "${AGENT_PASS_OPENHANDS_ITERATIONS:-60}" >>"${log}" 2>&1 || rc=$?
# Conversation créée et ni en erreur ni bloquée : travail en cours ou fini, garder l'état « vu ».
if grep -q '^OPENHANDS_CONVERSATION=' "${log}" && ! grep -qE '^OPENHANDS_STATUS=(error|stuck)$' "${log}"; then
  rm -f "${seen}.gate"
else
  echo "agent-pass-gate : OpenHands injoignable ou en erreur (rc=${rc}), éléments remis à proposer" >>"${log}"
  restore_seen
fi
# La livraison se constate sur GitHub, pas dans la réponse du modèle.
pr=$(gh pr list --state open --head "${branch}" --json url --jq '.[0].url // empty' 2>/dev/null) || pr=NOT_RUN
echo "agent-pass-gate : LIVRAISON=${pr:-AUCUNE_PR} branche=${branch}" >>"${log}"
exit "${rc}"
