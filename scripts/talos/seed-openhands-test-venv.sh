#!/usr/bin/env bash
# Environnement de test Python hors ligne pour les passes OpenHands (23/12/2026).
#
# Le pod n'a de sortie que vers GitHub et LiteLLM (github-egress.yaml) : ni PyPI ni
# python-build-standalone, donc `uv run`/`pip install` échouent ou saturent le canvas.
# Les wheels du groupe `test` sont téléchargées ici, copiées sur le volume persistant du
# canvas, puis installées sans index dans un venv. Aucune règle réseau n'est modifiée.
#
# Usage : seed-openhands-test-venv.sh check|apply
# Rollback : kubectl -n openhands exec openhands-0 -c agent-canvas -- rm -rf <venv> <wheels>
set -euo pipefail

action=${1:-check}
root=$(cd "$(dirname "$0")/../.." && pwd)
pod=${OPENHANDS_POD:-openhands-0}
container=agent-canvas
base=/home/openhands/workspace/.nabla
venv=${base}/venv-test
k() { kubectl -n openhands exec "${pod}" -c "${container}" -- "$@"; }

pyver=$(k python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
if k test -x "${venv}/bin/python" 2>/dev/null && k "${venv}/bin/python" -c 'import pytest, yaml, jsonschema, dotenv' 2>/dev/null; then
  echo "openhands_test_venv=CONVERGED ${venv} (python ${pyver})"
  exit 0
fi
echo "openhands_test_venv=DRIFT ${venv} absent ou incomplet (python ${pyver})"
[[ ${action} == apply ]] || exit 3

# Versions épinglées : celles du groupe `test` résolues par uv.lock, pour la version Python du pod.
work=$(mktemp -d -p "${TMPDIR:-${HOME}/w/nabla-ops/tmp}")
trap 'rm -rf "${work}"' EXIT
(cd "${root}" && uv export --quiet --frozen --no-hashes --no-default-groups --group test --no-emit-project) \
  | grep -vE '^\s*(#|$)' >"${work}/requirements.txt"
python3 -m pip download --quiet --only-binary=:all: --python-version "${pyver}" \
  --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64 --implementation cp \
  -r "${work}/requirements.txt" -d "${work}/wheels"
k mkdir -p "${base}/wheels"
tar -C "${work}" -cf - wheels requirements.txt | kubectl -n openhands exec -i "${pod}" -c "${container}" -- tar -C "${base}" -xf -
k python3 -m venv --clear "${venv}"
k "${venv}/bin/pip" install --quiet --no-index --find-links "${base}/wheels" -r "${base}/requirements.txt"
k "${venv}/bin/python" -c 'import pytest, yaml, jsonschema, dotenv; print("openhands_test_venv=APPLIED", pytest.__version__)'
