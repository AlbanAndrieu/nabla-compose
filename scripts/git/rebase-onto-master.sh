#!/usr/bin/env bash
# Rebase la branche courante sur origin/master sans s'arrêter sur les artefacts générés.
# Les fichiers marqués merge=nabla-generated dans .gitattributes gardent la version déjà
# rebasée pendant le rebase, puis sont régénérés une fois à la fin (commit séparé).
# Seul un vrai conflit arrête le script (code 1) ; la sauvegarde reste dans backup/<branche>.
# REGEN_CMD remplace la régénération (tests).
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
cd "${root}"
branch="$(git branch --show-current)"
case "${branch}" in "" | master | main) echo "refus : branche « ${branch:-détachée} »" >&2; exit 2 ;; esac
[[ -z "$(git status --porcelain --untracked-files=no --ignore-submodules=dirty)" ]] || { echo "refus : arbre non propre" >&2; exit 2; }

# Pilote « garder la version courante » ; absent, Git revient à la fusion texte habituelle.
git config merge.nabla-generated.name "artefacts régénérés après rebase"
git config merge.nabla-generated.driver true

git fetch -q origin master
backup="backup/${branch}"
git branch -f "${backup}" HEAD
if ! git rebase origin/master >/dev/null; then
  echo "CONFLIT réel, rebase en pause (git rebase --continue|--abort) :" >&2
  git diff --name-only --diff-filter=U >&2
  exit 1
fi

if [[ -n "${REGEN_CMD:-}" ]]; then
  bash -c "${REGEN_CMD}"
else
  py=python3; [[ -x .venv/bin/python ]] && py=.venv/bin/python
  "${py}" scripts/generate-catalog-v2-artifacts.py >/dev/null
  "${py}" scripts/generate-catalog-v2-artifacts.py --check >/dev/null
  "${py}" scripts/quality/sync-litellm-budget-rules.py >/dev/null || true # code 1 = fichier réécrit
fi
if [[ -n "$(git status --porcelain --untracked-files=no --ignore-submodules=dirty)" ]]; then
  git add -u
  git commit -q -m "chore(catalog): regenerate generated artifacts after rebase"
fi

echo "REBASED ${branch} sur $(git rev-parse --short origin/master) -> $(git rev-parse --short HEAD) (sauvegarde ${backup})"
# Commits dont le patch a changé (hors « = ») : à relire avant de pousser.
git range-diff -s origin/master "${backup}" HEAD | grep -v ' = ' || true
