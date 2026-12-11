#!/usr/bin/env bash
# Install one reviewed ProjectDiscovery release binary, verified by SHA-256.
# Usage: install-pinned-projectdiscovery.sh naabu|subfinder DESTINATION
set -euo pipefail
[[ $# -eq 2 ]] || exit 2
tool=$1
destination=$2
case "${tool}" in
  # Digests from the release checksums file, recomputed on 2026-12-11.
  naabu)
    version=2.7.0
    sha256=0cc77c0ca32d2f519ffbaa7665bb0e7c88c40753ab22f03551d453a1a823e9f0
    ;;
  subfinder)
    version=2.17.0
    sha256=a39c3e5c7a26ef3c430915c4d6cbf7716a00f26769a75e9405aba796142eba37
    ;;
  *)
    echo "unreviewed tool" >&2
    exit 2
    ;;
esac
archive=$(mktemp)
trap 'rm -f "${archive}"' EXIT
curl --fail --location --silent --show-error --max-time 90 \
  "https://github.com/projectdiscovery/${tool}/releases/download/v${version}/${tool}_${version}_linux_amd64.zip" \
  --output "${archive}"
printf '%s  %s\n' "${sha256}" "${archive}" | sha256sum --check --status
unzip -p "${archive}" "${tool}" > "${destination}"
chmod 700 "${destination}"
"${destination}" -version 2>&1 | tail -1
