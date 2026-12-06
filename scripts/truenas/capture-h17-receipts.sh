#!/usr/bin/env bash
# Capture the four private H17 runtime receipts and run the offline parity checker.
#
# Owner-run, as root, ON the TrueNAS host, from the deployed checkout. This script
# performs no mutation: it reads the deployed V2 catalog and three authorised HTTP
# snapshots, then invokes scripts/quality/check-h17-runtime-receipts.py (no network,
# no secret). A CONTRACT_PASS proves receipt parity only — never deployment-SHA
# equality or runtime acceptance (see docs/runbooks/h17-catalog-runtime-acceptance.md).
#
# Secrets never reach argv, filenames, stdout or any log:
#   - the FastAPI diagnostics key is read by read-sample-observer.sh from the host
#     runtime file (never the vault) and reaches curl through a header FD only;
#   - the Site Alban Cloudflare Access service token is supplied by the OWNER through
#     the environment and reaches curl through a header FD only.
#
# Required environment (the Site route sits behind Cloudflare Access):
#   NABLA_SITE_CATALOG_URL   authorised Site origin, e.g. https://<site>/api/homelab-catalog-v2
#   CF_ACCESS_CLIENT_ID      Cloudflare Access service-token id
#   CF_ACCESS_CLIENT_SECRET  Cloudflare Access service-token secret
#
# Usage:
#   sudo NABLA_SITE_CATALOG_URL=... CF_ACCESS_CLIENT_ID=... CF_ACCESS_CLIENT_SECRET=... \
#     bash scripts/truenas/capture-h17-receipts.sh <private-output-dir>
set -euo pipefail
umask 077

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd -- "${here}/../.." && pwd)"
# shellcheck source=../lib/secrets.sh
source "${here}/../lib/secrets.sh"

observer="${here}/read-sample-observer.sh"
checker="${repo}/scripts/quality/check-h17-runtime-receipts.py"
entities="${repo}/catalog/generated/entities.json"

out="${1:-}"
if [[ -z "${out}" || "${out}" == -* ]]; then
  printf 'usage: sudo bash %s <private-output-dir>\n' "$0" >&2
  exit 2
fi
if [[ "${EUID}" -ne 0 ]]; then
  printf 'must run as root: read-sample-observer.sh reads the host runtime key\n' >&2
  exit 2
fi
: "${NABLA_SITE_CATALOG_URL:?set NABLA_SITE_CATALOG_URL (authorised Site /api/homelab-catalog-v2 origin)}"
: "${CF_ACCESS_CLIENT_ID:?set CF_ACCESS_CLIENT_ID (Cloudflare Access service-token id)}"
: "${CF_ACCESS_CLIENT_SECRET:?set CF_ACCESS_CLIENT_SECRET (Cloudflare Access service-token secret)}"

# umask 077 already makes new dirs 0700; chmod the target explicitly for clarity.
mkdir -p -- "${out}"
chmod 0700 -- "${out}"

# 1. compose.json — deployed Backstage V2 source catalog (no secret).
cat -- "${entities}" > "${out}/compose.json"
chmod 0600 -- "${out}/compose.json"

# 2. sample.json — authenticated FastAPI GET /api/site/catalog/v2 (host diagnostics key).
bash "${observer}" /api/site/catalog/v2 > "${out}/sample.json"
chmod 0600 -- "${out}/sample.json"

# 3. status.json — privileged OWNER GET /api/homelab/status (host diagnostics key).
bash "${observer}" /api/homelab/status > "${out}/status.json"
chmod 0600 -- "${out}/status.json"

# 4. site.json — authorised Site Alban GET /api/homelab-catalog-v2 via Cloudflare Access.
#    Token values reach curl through a header FD (secrets_curl_headers), never argv.
curl --fail --silent --show-error --max-time 30 \
  --header @<(secrets_curl_headers \
    CF-Access-Client-Id "${CF_ACCESS_CLIENT_ID}" \
    CF-Access-Client-Secret "${CF_ACCESS_CLIENT_SECRET}") \
  "${NABLA_SITE_CATALOG_URL}" > "${out}/site.json"
chmod 0600 -- "${out}/site.json"

# 5. Offline parity verdict — no network, no mutation. Exit code propagates:
#    0 = CONTRACT_PASS (receipt parity only), 2 = CONTRACT_FAIL / refused endpoint.
python3 "${checker}" \
  --compose "${out}/compose.json" \
  --fastapi "${out}/sample.json" \
  --site "${out}/site.json" \
  --status "${out}/status.json"
