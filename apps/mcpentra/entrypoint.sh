#!/bin/sh
# Decode the Vaultwarden-held PEM (certificate + private key) into the tmpfs, never to disk, then
# drop it from the environment so neither mcp-proxy nor Lokka inherits the encoded key.
set -eu
: "${CERTIFICATE_PEM_B64:?CERTIFICATE_PEM_B64 is missing from the runtime env file}"
: "${CERTIFICATE_PATH:?CERTIFICATE_PATH is not set}"
umask 077
mkdir -p "$(dirname "${CERTIFICATE_PATH}")"
printf '%s' "${CERTIFICATE_PEM_B64}" | base64 -d >"${CERTIFICATE_PATH}"
unset CERTIFICATE_PEM_B64
grep -q 'PRIVATE KEY-----' "${CERTIFICATE_PATH}" || {
  echo "mcpentra: decoded PEM holds no private key" >&2
  exit 1
}
exec mcp-proxy "$@"
