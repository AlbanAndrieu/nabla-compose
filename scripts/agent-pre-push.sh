#!/usr/bin/env bash
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
cd "${ROOT}"

publication_status() {
  local status
  local staged_gitlinks

  # Local submodule checkouts may legitimately be on another commit while work
  # continues in those repositories. They cannot change the superproject
  # commit unless a gitlink is staged, so ignore checkout drift here.
  status="$(git status --porcelain=v1 --ignore-submodules=all)"
  staged_gitlinks="$(
    git diff --cached --raw --diff-filter=ACDMR |
      awk '$1 == ":160000" || $2 == "160000" {print}'
  )"

  if [[ -n "${staged_gitlinks}" ]]; then
    if [[ -n "${status}" ]]; then
      printf '%s\n%s' "${status}" "${staged_gitlinks}"
    else
      printf '%s' "${staged_gitlinks}"
    fi
  else
    printf '%s' "${status}"
  fi
}
status_before="$(publication_status)"
if [[ -n "${status_before}" ]]; then
  printf '❌ QG_PRE_PUSH_DIRTY: commit or stash local changes before the pre-push preparation gate\n' >&2
  printf '%s\n' "${status_before}" >&2
  exit 1
fi

# Un SHA déjà validé par cette porte (lancée à la main puis par le hook pre-push)
# n'est pas revalidé : même commit, arbre propre, donc même résultat. Le verdict
# reste local à .git ; AGENT_PRE_PUSH_NO_CACHE=1 force une nouvelle exécution.
head_sha="$(git rev-parse HEAD)"
pass_marker="$(git rev-parse --git-path agent-pre-push)/${head_sha}.pass"
if [[ "${AGENT_PRE_PUSH_NO_CACHE:-}" != 1 && -f "${pass_marker}" ]]; then
  printf '✅ Pre-push gate already passed for %s (clean tree); cached verdict reused.\n' "${head_sha}"
  exit 0
fi

# Converge deterministic edits and branch-wide targeted contracts first. The
# complete suite runs once below in publication mode.
bash scripts/agent-quality-gate.sh --fix

status_after_fix="$(publication_status)"
if [[ -n "${status_after_fix}" ]]; then
  printf '❌ QG_AUTOFIX_APPLIED: deterministic generators/formatters changed committed files before push\n' >&2
  printf '   Review the compact diff, amend/commit these deterministic fixes, then push again. Remote CI was not consumed.\n' >&2
  printf '%s\n' "${status_after_fix}" >&2
  exit 1
fi

bash scripts/agent-quality-gate.sh --publish
mkdir -p "$(dirname -- "${pass_marker}")"
date -u +%Y-%m-%dT%H:%M:%SZ >"${pass_marker}"
printf '✅ Local pre-push preparation gate passed: autofixers converged, full tests passed once, and the superproject is clean. Local unstaged submodule checkout drift is ignored.\n'
