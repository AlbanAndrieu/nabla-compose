#!/usr/bin/env bash
# PT-01/R2 transport only. Selection, models, claims, locks and receipts live in OpenClaw.
# Never fetch, install, switch an OpenClaw checkout or fall back to the local triage.
set -euo pipefail

refused() {
  printf '%s\n' "PASS_ROUTING=NOT_RUN ${1}" >&2
  exit 2
}
mode=${1:-}
root=${2:-}
lane=${3:-auto}
case "${mode}" in
  plan | execute | dry-run) ;;
  *) refused MODE_INVALIDE ;;
esac
case "${lane}" in
  auto | maintenance | delivery) ;;
  *) refused FILE_INVALIDE ;;
esac
[[ -d ${root} && $# -le 3 ]] || refused CLONE_ABSENT
root=$(cd "${root}" && pwd -P)
source=${PASS_ROUTING_OPENCLAW_ROOT:-"${HOME}/w/nabla-openclaw"}
[[ -d ${source} ]] || refused SOURCE_NON_EPINGLEE
source=$(cd "${source}" && pwd -P)
expected=${PASS_ROUTING_OPENCLAW_SHA:-}
if [[ -z ${expected} ]]; then
  # Default is the already observed local remote-tracking ref, never a fetch.
  expected=$(git -C "${source}" rev-parse --verify refs/remotes/origin/master 2>/dev/null) || refused SOURCE_NON_EPINGLEE
  git -C "${source}" merge-base --is-ancestor e4d6621c6324c4467af431ff0d3153253083b429 "${expected}" 2>/dev/null || refused ROUTAGE_V1_ABSENT
fi
[[ ${expected} =~ ^[0-9a-f]{40}$ ]] || refused SOURCE_NON_EPINGLEE
[[ ${source} != "${root}" ]] || refused SOURCE_INVALIDE
origin=$(git -C "${source}" remote get-url origin 2>/dev/null) || refused SOURCE_INACCESSIBLE
case "${origin}" in
  https://github.com/AlbanAndrieu/nabla-openclaw | https://github.com/AlbanAndrieu/nabla-openclaw.git | git@github.com:AlbanAndrieu/nabla-openclaw | git@github.com:AlbanAndrieu/nabla-openclaw.git | ssh://git@github.com/AlbanAndrieu/nabla-openclaw | ssh://git@github.com/AlbanAndrieu/nabla-openclaw.git) ;;
  *) refused SOURCE_ORIGIN_INVALIDE ;;
esac
head=$(git -C "${source}" rev-parse --verify HEAD 2>/dev/null) || refused SOURCE_INACCESSIBLE
status=$(git -C "${source}" status --porcelain=v1 --untracked-files=all 2>/dev/null) || refused SOURCE_INACCESSIBLE
[[ ${head} == "${expected}" && -z ${status} ]] || refused SOURCE_SHA_OU_ARBRE_NON_VERIFIE
engine="${source}/scripts/coder/devbox-pass-triage.py"
executor="${source}/scripts/coder/pass-routing-execute.py"
[[ -f ${engine} && ! -L ${engine} && -f ${executor} && ! -L ${executor} ]] || refused ROUTAGE_V1_ABSENT
# Refuse ignored/untracked replacements even if status is clean.
# Le launcher fait partie de la chaîne attestée, même si Git masque une modification.
for rel in scripts/coder/devbox-pass-triage.py scripts/coder/pass-routing-execute.py scripts/coder/openhands-worker-launcher.sh; do
  [[ -f ${source}/${rel} && ! -L ${source}/${rel} ]] || refused ROUTAGE_V1_ABSENT
  blob=$(git -C "${source}" rev-parse --verify "${expected}:${rel}" 2>/dev/null) || refused ROUTAGE_V1_ABSENT
  actual=$(git -C "${source}" hash-object --no-filters "${rel}" 2>/dev/null) || refused SOURCE_INACCESSIBLE
  [[ ${blob} == "${actual}" ]] || refused SOURCE_SHA_OU_ARBRE_NON_VERIFIE
done
# Git validates origin and exact reviewed checkout, not runtime deployment.
printf '%s\n' "PASS_ROUTING_SOURCE_SHA=${expected}" >&2
case "${mode}" in
  plan) exec python3 -I -B "${engine}" start --root "${root}" --lane "${lane}" --json ;;
  dry-run) exec python3 -I -B "${executor}" "${root}" --lane "${lane}" --dry-run ;;
  execute) exec python3 -I -B "${executor}" "${root}" --lane "${lane}" ;;
esac
