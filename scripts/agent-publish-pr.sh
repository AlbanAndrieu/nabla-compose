#!/usr/bin/env bash
# Publie la branche de PR courante : base à jour d'abord (échec rapide plutôt qu'un
# QG_BASE_STALE en fin de gate), gate agent-pre-push sur le HEAD exact, puis push avec
# lease sur le SHA distant lu juste avant. Jamais master/main.
# PUSH_SCRIPT=<script dépôt branche> délègue le transport (il reçoit PUSH_LEASE).
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
cd "${root}"
branch="$(git branch --show-current)"
case "${branch}" in "" | master | main) echo "refus : branche « ${branch:-détachée} »" >&2; exit 2 ;; esac

git fetch -q origin master
if ! git merge-base --is-ancestor origin/master HEAD; then
  bash scripts/git/rebase-onto-master.sh
fi

head="$(git rev-parse HEAD)"
mise run agent-pre-push
[[ "$(git rev-parse HEAD)" == "${head}" && "$(git branch --show-current)" == "${branch}" ]] \
  || { echo "refus : HEAD ou branche changé pendant la gate (autre session ?)" >&2; exit 1; }
[[ -z "$(git status --porcelain --untracked-files=no --ignore-submodules=dirty)" ]] \
  || { echo "refus : arbre modifié pendant la gate" >&2; exit 1; }

lease=""
if git fetch -q origin "${branch}" 2>/dev/null; then lease="$(git rev-parse FETCH_HEAD)"; fi
if [[ -n "${PUSH_SCRIPT:-}" ]]; then
  PUSH_LEASE="${lease}" bash "${PUSH_SCRIPT}" "${root}" "${branch}"
else
  git push -u ${lease:+"--force-with-lease=refs/heads/${branch}:${lease}"} origin "${branch}"
fi
echo "PUSHED ${branch} $(git rev-parse --short HEAD)"
