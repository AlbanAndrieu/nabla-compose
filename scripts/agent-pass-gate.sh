#!/usr/bin/env bash
# agent-pass-gate — porte shell avant une passe roadmap planifiée (23/12/2026).
#
# Le CPU décide, le modèle n'est appelé que s'il y a du travail : une passe à vide
# (ACTIONABLE : non) coûtait ~0,65M token de contexte relu pour recopier le verdict du triage.
# Chaque passe actionnable démarre une session Claude neuve et courte (pas de /loop dans
# une session longue), avec le résultat du triage en entrée, et un modèle adapté au travail.
#
# Usage : agent-pass-gate.sh <clone>          (cron ou timer, toutes les 2 h ; tout dépôt dont
#         scripts/agent-pass-triage.py suit l'interface start/report : Compose, Site Alban…)
# Moteur AGENT_PASS_RUNNER (décision du propriétaire du 23/12/2026 : pas de Claude pour les passes) :
#   codex (défaut) : `codex exec` sur la workstation, abonnement ChatGPT (pas de coût au token),
#     CPU, npm et porte L3 locaux. AGENT_PASS_CODEX_MODEL (gpt-5.6-sol), AGENT_PASS_CODE_EFFORT
#     (medium), AGENT_PASS_LIGHT_EFFORT (low) ; événements JSON dans <journal>.jsonl (mesure).
#   openhands : OpenHands sur Talos (LLM LiteLLM), via scripts/talos/start-openhands-task.sh ;
#     AGENT_PASS_OPENHANDS_ITERATIONS (80). Conteneur 2 CPU sans PyPI : pas de porte L3 npm.
#   claude : `claude -p`, AGENT_PASS_MODEL / AGENT_PASS_CODE_MODEL (opus) / AGENT_PASS_LIGHT_MODEL
#     (sonnet), AGENT_PASS_PERMISSION_MODE (auto) ; uniquement sur demande explicite.
# Autres : AGENT_PASS_OPS_DIR (défaut ~/w/nabla-ops), AGENT_PASS_DRY_RUN=1 (aucun moteur appelé).
set -euo pipefail

root=$(cd "${1:?usage: agent-pass-gate.sh <clone>}" && pwd)
ops=${AGENT_PASS_OPS_DIR:-${HOME}/w/nabla-ops}
mkdir -p "${ops}/logs" "${ops}/tmp"
run_id=pass-$(date +%Y%m%dT%H%M%S)
log=${ops}/logs/agent-pass-$(basename "${root}")-${run_id#pass-}.log

# Une seule passe à la fois par clone : un cron qui chevauche une passe longue sort sans rien faire.
exec 9>"${ops}/tmp/agent-pass-gate-$(basename "${root}").lock"
flock -n 9 || { echo "agent-pass-gate : passe déjà en cours" >>"${log}"; exit 0; }

# Jeton longue durée pour `claude -p` hors de l'app (cron) : `claude setup-token` par le
# propriétaire, rangé en 0600 dans ce fichier (CLAUDE_CODE_OAUTH_TOKEN=...). Jamais affiché.
env_file=${AGENT_PASS_ENV:-${HOME}/.config/agent-pass/env}
# shellcheck source=/dev/null
[[ -r ${env_file} ]] && set -a && . "${env_file}" && set +a

# Branche de passe : sur master ou sur une branche déjà fusionnée (amont supprimé), le triage
# refuse (PROTECTED_BRANCH) et chaque passe resterait vide ; repartir d'origin/master si l'arbre est propre.
if [[ -z $(git -C "${root}" status --porcelain) ]] && git -C "${root}" fetch -q --prune origin 2>>"${log}"; then
  branch=$(git -C "${root}" symbolic-ref --quiet --short HEAD || true)
  track=$(git -C "${root}" for-each-ref --format='%(upstream:track)' "refs/heads/${branch}")
  base=$(git -C "${root}" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/master)
  if [[ ${branch} == master || ${branch} == main || ${track} == "[gone]" ]]; then
    pass=feat/roadmap-pass-$(date +%Y%m%d)
    git -C "${root}" switch -q "${pass}" 2>/dev/null || git -C "${root}" switch -q -c "${pass}" "${base}"
    echo "agent-pass-gate : ${branch} fusionnée ou protégée, passe sur ${pass}" >>"${log}"
  elif ! git -C "${root}" merge-base --is-ancestor "${base}" HEAD; then
    # Base en retard (QG_BASE_STALE) : travail mécanique, fait par le CPU. Passe Site du 23/12 :
    # 458k tokens pour conclure « fusionner origin/master ». Conflit : rendu au modèle (GATE_*).
    if git -C "${root}" merge -q --no-edit "${base}" >>"${log}" 2>&1; then
      echo "agent-pass-gate : ${base} fusionnée dans ${branch}" >>"${log}"
    else
      git -C "${root}" merge --abort 2>/dev/null || true
      echo "agent-pass-gate : fusion de ${base} en conflit, laissée au modèle" >>"${log}"
    fi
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

# Du code à écrire (toute ligne de roadmap : H05 Compose, A3/SEC-02/S5 Site ; CI rouge, porte
# en échec) : réglage fort ; sinon (conflit, rebase, reprise de PR, relecture) réglage léger.
# 23/12 : l'ancien motif `ROADMAP_H` envoyait les items du Site au réglage léger.
code=0
grep -E '^[0-9]+\. (ROADMAP_|MASTER_CI_RED|PR_RED|GATE_)' <<<"${out}" |
  grep -qvE '^[0-9]+\. ROADMAP_(UNCHANGED|REVIEW) ' && code=1
runner=${AGENT_PASS_RUNNER:-codex}
case ${runner} in
  claude)
    if [[ -n ${AGENT_PASS_MODEL:-} ]]; then model=${AGENT_PASS_MODEL}
    elif ((code)); then model=${AGENT_PASS_CODE_MODEL:-opus}
    else model=${AGENT_PASS_LIGHT_MODEL:-sonnet}; fi
    echo "agent-pass-gate : passe confiée à claude ${model}" >>"${log}" ;;
  codex)
    model=${AGENT_PASS_CODEX_MODEL:-gpt-5.6-sol}
    if ((code)); then effort=${AGENT_PASS_CODE_EFFORT:-medium}; else effort=${AGENT_PASS_LIGHT_EFFORT:-low}; fi
    echo "agent-pass-gate : passe confiée à codex ${model} (effort ${effort})" >>"${log}" ;;
esac

# Sortie bornée des COMMAND d'ITEM (lecture seule, produites par notre triage) : le moteur ne
# relance pas ces lectures, chaque commande évitée épargne une relecture de tout son contexte.
item_contents() {
  # `|| true` : sans ITEM lisible (grep vide) ou commande en échec, la passe continue (set -e).
  { grep -E '^[0-9]+\. [A-Z_0-9#-]+ : ' <<<"${out}" || true; } | while IFS= read -r line; do
    printf -- '--- %s\n' "${line%% : *}"
    (cd "${root}" && timeout 60 bash -c "${line#* : }" 2>&1 | head -c 3000) || true
    printf '\n'
  done
}
commit_msg=${ops}/tmp/${run_id}.commit-msg

# Revue Strix #741 (CWE-829) : publish() exécute hors sandbox les hooks, la porte L3 et le triage
# du clone que le moteur vient d'écrire, et se fie au « Porte : PASS » imprimé. Empreinte de cette
# surface prise avant le moteur : un lot qui la modifie n'est ni commité ni publié, si bien que
# le code qui s'exécute et rend le verdict est celui d'avant la passe. Les tests du lot tournent
# encore (c'est le rôle de la porte), mais sans les variables du fichier de secrets.
gate_surface=(.pre-commit-config.yaml .pre-commit-pre-push.yaml .pre-commit-hooks.yaml Makefile justfile
  Justfile mise.toml mise.dev.toml mise.lock .mise.toml .mise .config package.json package-lock.json
  scripts/agent-pass-gate.sh scripts/agent-pass-triage.py scripts/agent-pre-push.sh
  scripts/agent-publish-pr.sh scripts/agent-quality-gate.sh scripts/quality-gate.sh scripts/quality)
surface_digest() {
  local gitdir
  gitdir=$(git -C "${root}" rev-parse --absolute-git-dir 2>/dev/null || echo "${root}/.git")
  # `|| true` : find signale les chemins absents (rc 1) ; seule l'empreinte des présents compte.
  { cd "${root}" && find "${gate_surface[@]}" "${gitdir}/hooks" "${gitdir}/config" -type f 2>/dev/null \
    | LC_ALL=C sort | xargs -r -d '\n' sha256sum; } | sha256sum || true
}
surface_before=$(surface_digest)
# Noms (jamais les valeurs) des variables du fichier de secrets, retirées des commandes qui
# exécutent du code du clone.
unset_secrets=(--unset=GH_TOKEN --unset=GITHUB_TOKEN)
if [[ -r ${env_file} ]]; then
  mapfile -t names < <(sed -nE 's/^(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)=.*/\2/p' "${env_file}")
  unset_secrets+=("${names[@]/#/--unset=}")
fi
untrusted() { env "${unset_secrets[@]}" "$@"; }

# Skill canonique des passes (nabla-openclaw, au SHA revu d'origin/master, jamais l'arbre de
# travail) + adaptateur du dépôt : recopiés dans la consigne, l'exécutant (Codex, OpenHands)
# n'a ainsi rien à chercher hors du clone. 23/12 : règles normalisées et centralisées.
skill_repo=${AGENT_PASS_SKILL_REPO:-${HOME}/w/nabla-openclaw}
skill_ref=${AGENT_PASS_SKILL_REF:-origin/master}
pass_rules() {
  local central adapter
  central=$(git -C "${skill_repo}" show "${skill_ref}:workspaces/coder/skills/nabla-roadmap-pass/SKILL.md" 2>/dev/null) ||
    central="(skill canonique introuvable dans ${skill_repo} ${skill_ref} : suivre AGENTS.md)"
  adapter=${root}/.agents/skills/nabla-roadmap-loop/SKILL.md
  printf 'Règles communes (skill canonique nabla-openclaw nabla-roadmap-pass) :\n%s\n\n' "${central}"
  [[ -f ${adapter} ]] && printf 'Adaptateur du dépôt (%s) :\n%s\n' "${adapter#"${root}"/}" "$(cat "${adapter}")"
  return 0
}

# Codex ne connaît pas les commandes /skill : chemin du skill explicite, valable pour tout moteur.
prompt="Passe roadmap planifiée : applique les règles ci-dessous puis AGENTS.md du clone ; exécutant :
porte Workstation (section 0 du skill). Personne ne répond : aucune question, aucun arrêt.

$(pass_rules)

PASS_RUN_ID=${run_id}. Le triage est déjà fait (ne pas relancer start) :
${out}"
if [[ ${runner} == codex ]]; then
  # Sandbox Codex : .git en lecture seule et cache SWC refusé (passe A4 du 23/12, rien publié).
  # Le modèle édite et lance ses tests ciblés ; la porte commite, lance check (L3) et publie.
  prompt+="

Publication par la porte : ne lance ni git commit, ni git push, ni gh pr, ni npm run quality:agent:publish.
Quand le lot est prêt, écris le message de commit (conventionnel, français, ligne
Co-Authored-By: Codex <noreply@openai.com> à la fin) dans ${commit_msg} ; la porte commite tout le
diff du clone, lance check puis pousse et ouvre la PR Draft. Sans changement utile, n'écris pas ce fichier.

Contenu des éléments :
$(item_contents)"
fi

if [[ ${AGENT_PASS_DRY_RUN:-} == 1 ]]; then
  echo "agent-pass-gate : DRY_RUN, moteur non appelé" >>"${log}"
  restore_seen
  exit 0
fi

cd "${root}"
if [[ ${runner} == openhands ]]; then
  # L'agent du pod ne voit ni ce clone ni la workstation : la consigne embarque le résultat
  # des commandes des ITEMS (lecture seule, produites par notre triage), bornées en taille.
  slug=$(git remote get-url origin 2>/dev/null | sed -E 's#^.*github\.com[:/]##; s#\.git$##' || true)
  task=${ops}/tmp/openhands-${run_id}.txt
  {
    cat <<EOF
Passe roadmap ${run_id} du dépôt GitHub ${slug:-AlbanAndrieu/$(basename "${root}")}, langue : français.
1. git clone --depth 50 --no-recurse-submodules https://github.com/${slug} (GITHUB_TOKEN), branche
   openhands/roadmap-pass-$(date +%Y%m%d) depuis master. Lire AGENTS.md avant tout changement.
   Conteneur : 2 CPU et 4 Gio partagés avec le serveur de l'agent, sortie réseau vers GitHub seulement
   (ni PyPI ni téléchargement d'interpréteur). Tests uniquement par
   « timeout 600 ${AGENT_PASS_OPENHANDS_PYTHON:-/home/openhands/workspace/.nabla/venv-test/bin/python} -m pytest -q <fichiers ciblés> »
   (venv hors ligne de scripts/talos/seed-openhands-test-venv.sh) ; jamais pip/uv install, ni la suite
   complète, ni mise/just/pre-commit : un conteneur saturé tue la passe (23/12).
2. Traiter dans l'ordre les éléments ci-dessous qui se codent et se testent dans ce conteneur :
   test ciblé qui échoue, correction minimale, test qui passe. Sauter ce qui exige TrueNAS, SSH,
   Vaultwarden, du matériel ou une décision du propriétaire, en le notant.
3. Un seul commit par élément, message conventionnel en français ; pousser la branche, ouvrir une PR
   Draft (gh) dont le corps a les sections Résumé, Preuves (sorties de tests), Risque de fusion et
   le statut CODED/TESTED ; DEPLOYED et ACCEPTED restent NOT_RUN.
Personne ne répond pendant la passe : ne poser aucune question, choisir l'option la plus sûre et finir.
Interdits : merge, push sur master, PR Ready, contourner un hook, afficher un secret.
Réponse finale : URL de la PR (ou AUCUNE_PR avec la raison) et une ligne par élément.
Exécutant : OpenHands (section 0 du skill ci-dessous).

$(pass_rules)

Triage :
${out}

Contenu des éléments :
EOF
    item_contents
  } >"${task}"
  echo "agent-pass-gate : passe confiée à OpenHands (${task})" >>"${log}"
  rc=0
  bash "${root}/scripts/talos/start-openhands-task.sh" "${task}" "${AGENT_PASS_OPENHANDS_ITERATIONS:-80}" >>"${log}" 2>&1 || rc=$?
  # Conversation créée : le travail a commencé (il continue au-delà des 30 min d'attente), garder l'état « vu ».
  # Conversation créée et ni en erreur ni bloquée : travail en cours ou fini, garder l'état « vu ».
  if grep -q '^OPENHANDS_CONVERSATION=' "${log}" && ! grep -qE '^OPENHANDS_STATUS=(error|stuck)$' "${log}"; then
    rm -f "${seen}.gate"
  else
    echo "agent-pass-gate : OpenHands injoignable ou en erreur (rc=${rc}), lignes de roadmap remises à proposer" >>"${log}"
    restore_seen
  fi
  exit "${rc}"
fi
run_engine() {
  if [[ ${runner} == claude ]]; then
    claude -p "${prompt}" --model "${model}" \
      --permission-mode "${AGENT_PASS_PERMISSION_MODE:-auto}" --output-format text >>"${log}" 2>&1
  else
    # Arbre du clone en écriture, réseau ouvert (npm, gh, push), journaux sous ops ; sans la
    # configuration utilisateur (plugins, effort ultra) : ~20k tokens de contexte fixe (sonde du 23/12).
    # stdin fermé : sinon codex attend une entrée supplémentaire sous cron.
    codex exec -C "${root}" -s workspace-write --add-dir "${ops}" --ignore-user-config --ephemeral \
      -c sandbox_workspace_write.network_access=true -c "model_reasoning_effort=${effort}" \
      -m "${model}" --json -o "${log%.log}.last.md" "${prompt}" </dev/null >"${log%.log}.jsonl" 2>>"${log}"
    local rc=$?
    [[ -f ${log%.log}.last.md ]] && cat "${log%.log}.last.md" >>"${log}"
    return "${rc}"
  fi
}
# Publication par le CPU (moteur codex) : commit (hooks actifs), check = porte L3 hors sandbox,
# puis push et PR Draft. Le clone de passe est dédié et propre au départ (le triage refuse un
# arbre sale) : tout son diff appartient à la passe.
publish() {
  [[ -s ${commit_msg} ]] || { echo "agent-pass-gate : aucun lot à publier" >>"${log}"; return 0; }
  local branch n pr
  branch=$(git -C "${root}" symbolic-ref --quiet --short HEAD)
  if [[ $(surface_digest) != "${surface_before}" ]]; then
    echo "agent-pass-gate : surface d'exécution de la porte modifiée par le lot (hooks, porte, triage) : ni commit ni publication, revue du propriétaire" >>"${log}"
    return 1
  fi
  for n in 1 2 3; do  # les autofixers des hooks modifient puis refusent : réindexer et recommencer
    git -C "${root}" add --all
    untrusted git -C "${root}" commit -q -F "${commit_msg}" >>"${log}" 2>&1 && break
    ((n < 3)) || { echo "agent-pass-gate : commit refusé par les hooks, lot laissé dans le clone" >>"${log}"; return 1; }
  done
  for _ in $(seq 1 "${AGENT_PASS_GATE_POLLS:-12}"); do
    out=$(untrusted python3 "${root}/scripts/agent-pass-triage.py" check --repo-root "${root}" --run-id "${run_id}" 2>&1) || true
    grep -q '^EN_COURS' <<<"${out}" || break
  done
  printf '%s\n' "${out}" >>"${log}"
  if ! grep -q '^Porte : PASS' <<<"${out}"; then
    echo "agent-pass-gate : porte L3 non verte, commit local gardé pour la passe suivante (GATE_*)" >>"${log}"
    return 1
  fi
  if command -v git-agent-push >/dev/null; then
    (cd "${root}" && git-agent-push -u origin "${branch}") >>"${log}" 2>&1 || return 1
  else
    git -C "${root}" push -q -u origin "${branch}" >>"${log}" 2>&1 || return 1
  fi
  pr=$(cd "${root}" && gh pr list --head "${branch}" --state open --json url --jq '.[0].url' 2>/dev/null)
  if [[ -z ${pr} ]]; then
    pr=$(cd "${root}" && gh pr create --draft --head "${branch}" --title "$(head -1 "${commit_msg}")" \
      --body-file "$([[ -s ${log%.log}.last.md ]] && echo "${log%.log}.last.md" || echo "${commit_msg}")" 2>>"${log}") || return 1
  fi
  echo "agent-pass-gate : publié sur ${pr}" >>"${log}"
}

if AGENT_PASS_OWNER=${run_id} PASS_RUN_ID=${run_id} run_engine; then
  rm -f "${seen}.gate"
  if [[ ${runner} == codex ]]; then publish || exit 1; fi
else
  echo "agent-pass-gate : ${runner} a échoué (rc=$?), lignes de roadmap remises à proposer" >>"${log}"
  restore_seen
  if grep -qiE 'Failed to authenticate|not logged in|401 Unauthorized' "${log}" "${log%.log}.jsonl" 2>/dev/null; then
    if [[ ${runner} == claude ]]; then
      echo "agent-pass-gate : AUTH à faire par le propriétaire : claude setup-token, puis CLAUDE_CODE_OAUTH_TOKEN dans ${env_file} (0600)" >>"${log}"
    else
      echo "agent-pass-gate : AUTH à faire par le propriétaire : codex login" >>"${log}"
    fi
  fi
  exit 1
fi
