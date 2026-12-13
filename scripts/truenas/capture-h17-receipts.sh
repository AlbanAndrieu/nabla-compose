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
#   - an optional Cloudflare Access service token reaches curl through a header FD only.
#
# Site receipt (one of, exclusive):
#   NABLA_SITE_RECEIPT_FILE  body of GET /api/homelab-catalog-v2 the OWNER saved from an
#                            authorised browser. The Site is served by Vercel behind an
#                            owner-CIDR gate, not Cloudflare Access, and Vercel bot
#                            protection answers scripted clients 429 (challenge): the
#                            browser capture is the working path (verified 09/12/2026).
#   NABLA_SITE_CATALOG_URL   authorised Site URL fetched with curl; CF_ACCESS_CLIENT_ID and
#                            CF_ACCESS_CLIENT_SECRET are sent only when both are set.
#
# Usage:
#   sudo NABLA_SITE_RECEIPT_FILE=/private/site.json \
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
site_file="${NABLA_SITE_RECEIPT_FILE:-}"
site_url="${NABLA_SITE_CATALOG_URL:-}"
if [[ -n "${site_file}" && -n "${site_url}" ]] || [[ -z "${site_file}${site_url}" ]]; then
  printf 'set exactly one of NABLA_SITE_RECEIPT_FILE or NABLA_SITE_CATALOG_URL\n' >&2
  exit 2
fi
if [[ -n "${site_file}" && ( -L "${site_file}" || ! -f "${site_file}" ) ]]; then
  printf 'NABLA_SITE_RECEIPT_FILE must be a regular file (no symlink)\n' >&2
  exit 2
fi
cf_id="${CF_ACCESS_CLIENT_ID:-}"
cf_secret="${CF_ACCESS_CLIENT_SECRET:-}"
if [[ -n "${cf_id}" && -z "${cf_secret}" ]] || [[ -z "${cf_id}" && -n "${cf_secret}" ]]; then
  printf 'CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET must be set together\n' >&2
  exit 2
fi

if [[ "${EUID}" -ne 0 ]]; then
  printf 'must run as root: read-sample-observer.sh reads the host runtime key\n' >&2
  exit 2
fi
# umask 077 already makes new dirs 0700; chmod the target explicitly for clarity.
mkdir -p -- "${out}"
chmod 0700 -- "${out}"

# Provenance du conteneur Sample : image, révision OCI et démarrage. Relue après les
# captures : un redémarrage pendant la fenêtre (cron update-fastapi-sample) mélangerait
# deux déploiements dans un même jeu de reçus.
sample_container="${NABLA_SAMPLE_CONTAINER:-fastapi-sample}"
sample_identity() {
  docker inspect -f \
    '{{.Image}}|{{index .Config.Labels "org.opencontainers.image.revision"}}|{{.State.StartedAt}}' \
    "${sample_container}"
}
sample_before="$(sample_identity)"

# 1. compose.json — deployed Backstage V2 source catalog (no secret).
cat -- "${entities}" > "${out}/compose.json"
chmod 0600 -- "${out}/compose.json"

# 2. sample.json — authenticated FastAPI GET /api/site/catalog/v2 (host diagnostics key).
bash "${observer}" /api/site/catalog/v2 > "${out}/sample.json"
chmod 0600 -- "${out}/sample.json"

# 3. status.json — privileged OWNER GET /api/homelab/status (host diagnostics key).
bash "${observer}" /api/homelab/status > "${out}/status.json"
chmod 0600 -- "${out}/status.json"

# 4. site.json — authorised Site Alban GET /api/homelab-catalog-v2.
if [[ -n "${site_file}" ]]; then
  cat -- "${site_file}" > "${out}/site.json"
elif [[ -n "${cf_id}" ]]; then
  # Token values reach curl through a header FD (secrets_curl_headers), never argv.
  curl --fail --silent --show-error --max-time 30 \
    --header @<(secrets_curl_headers \
      CF-Access-Client-Id "${cf_id}" \
      CF-Access-Client-Secret "${cf_secret}") \
    "${site_url}" > "${out}/site.json"
else
  curl --fail --silent --show-error --max-time 30 "${site_url}" > "${out}/site.json"
fi
chmod 0600 -- "${out}/site.json"

sample_after="$(sample_identity)"
if [[ "${sample_before}" != "${sample_after}" ]]; then
  printf 'Sample container changed during capture; rerun the four captures\n' >&2
  exit 2
fi
IFS="|" read -r sample_image sample_revision sample_started <<< "${sample_after}"
printf '{"capturedAt": "%s", "composeSha": "%s", "sampleImage": "%s", "sampleRevision": "%s", "sampleStartedAt": "%s"}\n' \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(git -c safe.directory="${repo}" -C "${repo}" rev-parse HEAD)" \
  "${sample_image}" "${sample_revision}" "${sample_started}" > "${out}/provenance.json"
chmod 0600 -- "${out}/provenance.json"

# 5. Offline parity verdict — no network, no mutation. Exit code propagates:
#    0 = CONTRACT_PASS (receipt parity only), 2 = CONTRACT_FAIL / refused endpoint.
python3 "${checker}" \
  --compose "${out}/compose.json" \
  --fastapi "${out}/sample.json" \
  --site "${out}/site.json" \
  --status "${out}/status.json"
