#!/usr/bin/env bash
# nocloud seed of the workstation worker taloswkws: user-data is the generated
# worker.yaml (cluster CA and join token, same as cp01) patched with
# config/talos/nodes/taloswkws.yaml, so the node boots on 172.17.0.53 and never
# asks for a DHCP lease or sits in maintenance mode. The ISO stays private
# (0600, operator config directory); OpenTofu uploads it to the libvirt pool
# without putting its content in the state. Once the node is Ready, Talos keeps
# the config in STATE: delete the seed volume and this file.
set -euo pipefail
umask 077

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${ROOT}/scripts/lib/common.sh"

NODE="taloswkws"
WORKER="${TALOS_WORKER_CONFIG:-${ROOT}/.talos/generated/worker.yaml}"
OUT_DIR="${NABLA_TALOS_CONFIG_DIR:-${HOME}/.config/nabla/talos}/seed"
require_commands talosctl genisoimage
[[ -s "${WORKER}" ]] || fail "missing generated worker config: ${WORKER}"

mkdir -p "${OUT_DIR}"
staging="$(mktemp -d)"
trap 'rm -rf "${staging}"' EXIT
talosctl machineconfig patch "${WORKER}" \
  --patch "@${ROOT}/config/talos/nodes/${NODE}.yaml" --output "${staging}/user-data"
printf 'instance-id: %s\nlocal-hostname: %s\n' "${NODE}" "${NODE}" >"${staging}/meta-data"
genisoimage -quiet -output "${OUT_DIR}/${NODE}-cidata.iso" -V cidata -r -J \
  "${staging}/user-data" "${staging}/meta-data"
chmod 600 "${OUT_DIR}/${NODE}-cidata.iso"
printf 'SEED: %s (WORKSTATION_TALOS_SEED_ISO_PATH)\n' "${OUT_DIR}/${NODE}-cidata.iso"
