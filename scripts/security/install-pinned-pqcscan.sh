#!/usr/bin/env bash
# Install the reviewed pqcscan release (BSD-2-Clause), verified by SHA-256.
set -euo pipefail
[[ $# -eq 1 ]] || exit 2
destination=$1
version=0.8.0
name="pqcscan-${version}-x86_64-unknown-linux-gnu"
archive=$(mktemp)
trap 'rm -f "${archive}"' EXIT
curl --fail --location --silent --show-error --max-time 90 \
  "https://github.com/anvilsecure/pqcutils/releases/download/${version}/${name}.tar.gz" \
  --output "${archive}"
# Release asset digest, recomputed on 2026-12-11 (config/security/crypto-tool-versions.json).
printf '%s  %s\n' \
  '4a1e5dac843be4c3812492f655c82d186bce733ac61c853fcebc0aae6134f0ab' "${archive}" \
  | sha256sum --check --status
tar -xzOf "${archive}" "${name}/pqcscan" > "${destination}"
chmod 700 "${destination}"
