#!/bin/bash
set -euxo pipefail
# Same entry point as a workstation clone: the tools pinned in mise.toml/mise.lock,
# the locked .venv (pyproject.toml/uv.lock) and the Git hooks.
mise trust --yes
mise run setup
echo "Done!"
