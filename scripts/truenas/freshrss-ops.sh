#!/usr/bin/env bash
# FreshRSS existing TrueNAS App: read-only preflight or explicit, isolated account bootstrap.
# Modes: --check (read-only), --trusted-proxy (Cloudflare tunnel CSRF), --enable-api,
# --apply (create securitypublic/securityagent and import the pinned OPML), --import-opml,
# --import-feed (one approved feed of the pinned OPML into securitypublic only).
set -euo pipefail
set +x

MODE="${1:---check}"
# TrueNAS Apps name containers ix-<app>-<service>-<n>.
CONTAINER="${FRESHRSS_CONTAINER:-ix-freshrss-fresh_rss-1}"
APP_NAME="${FRESHRSS_APP:-freshrss}"
# cloudflared reaches the published port through the TrueNAS Docker bridges (10.200.x).
TRUSTED_PROXY_CIDR="${FRESHRSS_TRUSTED_PROXY:-10.200.0.0/16}"
CLI_USER="${FRESHRSS_CLI_USER:-www-data}"
ROOT="${FRESHRSS_REPO_ROOT:-/mnt/cpool/compose/nabla-compose}"
SECRETS="${FRESHRSS_SECRET_FILE:-/mnt/cpool/secrets/runtime/freshrss/.env.secrets}"
OPML="${ROOT}/apps/nabla-site-alban/data/security/security-feeds.opml"
SUBMODULE="apps/nabla-site-alban"

# shellcheck source=../lib/common.sh
source "$(dirname -- "${BASH_SOURCE[0]}")/../lib/common.sh"
case "${MODE}" in
  --check|--apply|--import-opml|--import-feed|--enable-api|--trusted-proxy) ;;
  *) fail "usage: bash scripts/truenas/freshrss-ops.sh [--check|--apply|--import-opml|--import-feed|--enable-api|--trusted-proxy]" ;;
esac
if [[ "${MODE}" != --check ]]; then
  guard_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  # shellcheck source=operational-profile-guard.sh
  source "${guard_dir}/operational-profile-guard.sh"
  nabla_profile_guard_legacy_mutation "${guard_dir}" || fail "profile guard refused FreshRSS mutation"
fi
if [[ "${MODE}" == --trusted-proxy ]]; then
  [[ "${EUID}" == 0 ]] || fail "trusted-proxy must be run as root on TrueNAS"
  [[ "${FRESHRSS_APPROVE_APPLY:-}" == YES ]] || fail "explicit approval required: FRESHRSS_APPROVE_APPLY=YES"
  [[ "${TRUSTED_PROXY_CIDR}" =~ ^[0-9./\ ]{7,120}$ ]] || fail "invalid FRESHRSS_TRUSTED_PROXY"
  command -v midclt >/dev/null || fail "midclt required"
  # The App config holds DB/admin passwords: parse it in-process, never print it.
  python3 - "${APP_NAME}" "${TRUSTED_PROXY_CIDR}" <<'PY'
import json, subprocess, sys
app, cidr = sys.argv[1], sys.argv[2]
config = json.loads(subprocess.run(["midclt", "call", "app.config", app], check=True, capture_output=True, text=True).stdout)
envs = [e for e in config["fresh_rss"].get("additional_envs", []) if e.get("name") != "TRUSTED_PROXY"]
current = next((e.get("value") for e in config["fresh_rss"].get("additional_envs", []) if e.get("name") == "TRUSTED_PROXY"), None)
if current == cidr:
    print(f"OK: TRUSTED_PROXY already {cidr}; no redeploy")
    raise SystemExit(0)
# app.update replaces the whole fresh_rss block: resend every current key, or the
# DB/admin passwords are reset to empty and the entrypoint crash-loops.
values = {"values": {"fresh_rss": {**config["fresh_rss"], "additional_envs": [*envs, {"name": "TRUSTED_PROXY", "value": cidr}]}}}
subprocess.run(["midclt", "call", "-j", "app.update", app, json.dumps(values)], check=True, stdout=subprocess.DEVNULL)
print(f"OK: TRUSTED_PROXY={cidr} applied; App {app} redeployed by the middleware")
PY
  exit 0
fi
command -v docker >/dev/null || fail "docker required"
[[ "${CONTAINER}" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,80}$ ]] || fail "invalid container name"
[[ "${CLI_USER}" == www-data || "${CLI_USER}" == apache ]] || fail "CLI user must be www-data or apache"
verify_pinned_opml() {
# Verify the exact submodule commit pinned by the superproject; never fetch latest master.
command -v git >/dev/null || fail "git required to verify pinned OPML"
[[ -z "${FRESHRSS_OPML:-}" || "${FRESHRSS_OPML}" == "${OPML}" ]] || fail "OPML override outside pinned submodule refused"
[[ -r "${OPML}" && ! -L "${OPML}" ]] || fail "pinned Site Alban OPML missing; initialize git submodule"
PINNED_SHA="$(git -C "${ROOT}" rev-parse "HEAD:${SUBMODULE}" 2>/dev/null)" || fail "missing Site Alban gitlink"
ACTUAL_SHA="$(git -C "${ROOT}/${SUBMODULE}" rev-parse HEAD 2>/dev/null)" || fail "submodule not initialized"
[[ "${PINNED_SHA}" == "${ACTUAL_SHA}" ]] || fail "Site Alban submodule revision differs from committed gitlink"
[[ -z "$(git -C "${ROOT}/${SUBMODULE}" status --porcelain --untracked-files=no)" ]] || fail "submodule has uncommitted tracked changes"
command -v python3 >/dev/null || fail "python3 required"
python3 - "${OPML}" <<'PY'
import sys
from urllib.parse import urlsplit
from xml.etree import ElementTree
root = ElementTree.parse(sys.argv[1]).getroot()
if root.tag != "opml": raise SystemExit("Invalid OPML")
urls = [n.get("xmlUrl") for n in root.iter("outline") if n.get("xmlUrl")]
if not urls or len(urls) != len(set(urls)): raise SystemExit("Empty or duplicate OPML URLs")
if any(urlsplit(url).scheme != "https" or urlsplit(url).username or urlsplit(url).password for url in urls): raise SystemExit("Unsafe feed URL")
print(f"OK: pinned OPML with {len(urls)} sources")
PY
}
[[ "${MODE}" == --enable-api ]] || verify_pinned_opml
docker inspect "${CONTAINER}" >/dev/null 2>&1 ||
  fail "FreshRSS container not found; inspect midclt app.query and choose FRESHRSS_CONTAINER explicitly"
image="$(docker inspect -f '{{.Config.Image}}' "${CONTAINER}")"
[[ "${image}" == *freshrss* ]] || fail "container image is not FreshRSS"
running="$(docker inspect -f '{{.State.Running}}' "${CONTAINER}")"
[[ "${running}" == true ]] || fail "FreshRSS container is not running (no automatic start/redeploy)"
docker exec --user "${CLI_USER}" "${CONTAINER}" cli/list-users.php >/dev/null ||
  fail "official FreshRSS CLI unavailable; verify image user/path"
info "existing FreshRSS healthy for CLI; container=${CONTAINER}, mode=${MODE}"
if [[ "${MODE}" == --check ]]; then
  for user in securitypublic securityagent; do
    if docker exec --user "${CLI_USER}" "${CONTAINER}" cli/list-users.php |
      grep -Fxq "${user}"; then
      info "account present: ${user} (credentials and subscriptions not validated)"
    else
      info "account missing: ${user}"
    fi
  done
  info "read-only check complete; no account, subscription or runtime change"
  exit 0
fi

[[ "${EUID}" == 0 ]] || fail "apply must be run as root on TrueNAS"
[[ "${FRESHRSS_APPROVE_APPLY:-}" == YES ]] ||
  fail "explicit approval required: FRESHRSS_APPROVE_APPLY=YES"
# The site allowlist is generated from the same canonical OPML (78 feeds since
# nabla-site-alban#221), so the former ten-feed GReader contract no longer applies.
# Global API enablement is an independent and explicitly approved operation.
if [[ "${MODE}" == --enable-api ]]; then
  [[ "${FRESHRSS_ENABLE_GLOBAL_API:-}" == YES ]] ||
    fail "FRESHRSS_ENABLE_GLOBAL_API=YES required; review instance-wide API exposure"
  docker exec --user "${CLI_USER}" "${CONTAINER}" cli/reconfigure.php --api-enabled >/dev/null
  info "global API enable request applied; verify protections and GReader auth independently"
  exit 0
fi
# A native CLI must receive passwords as argv: short-lived exposure to privileged
# process observers remains possible. For stronger isolation create passwords in UI.
check_secret() {
  local file="$1" permission owner
  [[ -f "${file}" && ! -L "${file}" && -s "${file}" ]] ||
    fail "secret file missing: ${file} (materialize_runtime.py --app freshrss --install --ssh truenas)"
  permission="$(stat -c %a "${file}")"
  owner="$(stat -c %u:%g "${file}")"
  [[ "${permission}" == 600 && "${owner}" == 0:0 ]] ||
    fail "secret must be root:root 0600: ${file}"
}
# Read one KEY=value line without sourcing the file (no shell evaluation of secrets).
secret_value() {
  local key="$1" line
  line="$(grep -m1 -E "^${key}=" "${SECRETS}" || true)"
  line="${line#*=}"
  line="${line%\"}"; line="${line#\"}"
  printf '%s' "${line}"
}

import_one() {
  local user="$1" source="${2:-${OPML}}"
  local target="/tmp/nabla-security-${user}-$$.opml"
  # Import only explicit opt-in or once on a newly created account.
  docker cp "${source}" "${CONTAINER}:${target}" >/dev/null
  if ! docker exec --user "${CLI_USER}" "${CONTAINER}" cli/import-for-user.php \
    --user "${user}" --filename "${target}" >/dev/null; then
    docker exec "${CONTAINER}" rm -f "${target}" >/dev/null 2>&1 || true
    fail "FreshRSS import failed for ${user}"
  fi
  docker exec "${CONTAINER}" rm -f "${target}" >/dev/null 2>&1 ||
    fail "temporary OPML cleanup failed for ${user}"
  info "import submitted for ${user}; verify subscriptions via GReader before publication"
}
if [[ "${MODE}" == --import-feed ]]; then
  # Additive subscription of a single feed: it must already be approved in the
  # pinned site OPML, so the public allowlist and FreshRSS keep one authority.
  [[ "${FRESHRSS_IMPORT_APPROVED:-}" == YES ]] || fail "FRESHRSS_IMPORT_APPROVED=YES required"
  feed_url="${FRESHRSS_IMPORT_FEED_URL:-}"
  [[ -n "${feed_url}" ]] || fail "FRESHRSS_IMPORT_FEED_URL required"
  docker exec --user "${CLI_USER}" "${CONTAINER}" cli/list-users.php |
    grep -Fxq securitypublic || fail "account does not exist: securitypublic"
  single_opml="$(mktemp)"
  trap 'rm -f "${single_opml}"' EXIT
  python3 - "${OPML}" "${feed_url}" "${single_opml}" <<'PY'
import sys
from xml.etree import ElementTree
source, url, output = sys.argv[1:4]
matches = [n for n in ElementTree.parse(source).getroot().iter("outline") if n.get("xmlUrl") == url]
if len(matches) != 1: raise SystemExit("feed URL is not approved in the pinned OPML")
opml = ElementTree.Element("opml", version="2.0")
ElementTree.SubElement(ElementTree.SubElement(opml, "head"), "title").text = "Nabla single approved feed"
ElementTree.SubElement(ElementTree.SubElement(opml, "body"), "outline", dict(matches[0].attrib))
ElementTree.ElementTree(opml).write(output, encoding="UTF-8", xml_declaration=True)
print("OK: one approved feed selected from the pinned OPML")
PY
  import_one securitypublic "${single_opml}"
  exit 0
fi
if [[ "${MODE}" == --import-opml ]]; then
  [[ "${FRESHRSS_IMPORT_APPROVED:-}" == YES ]] || fail "FRESHRSS_IMPORT_APPROVED=YES required"
  for user in securitypublic securityagent; do
    docker exec --user "${CLI_USER}" "${CONTAINER}" cli/list-users.php |
      grep -Fxq "${user}" || fail "account does not exist: ${user}"
    import_one "${user}"
  done
  exit 0
fi

# No implicit password reset or API key rotation on existing accounts.
for user in securitypublic securityagent; do
  if docker exec --user "${CLI_USER}" "${CONTAINER}" cli/list-users.php |
    grep -Fxq "${user}"; then
    info "existing account ${user}: skip create and skip credential changes"
    continue
  fi
  check_secret "${SECRETS}"
  upper="${user^^}"
  # FreshRSS official CLI supports --no-default-feeds and --api-password.
  # Secrets are never echoed, but native CLI argv is visible to privileged
  # process observers for the short duration of docker exec.
  login_pass="$(secret_value "FRESHRSS_${upper}_LOGIN_PASSWORD")"
  api_pass="$(secret_value "FRESHRSS_${upper}_API_PASSWORD")"
  [[ "${#login_pass}" -ge 24 && "${#api_pass}" -ge 24 ]] ||
    fail "password lengths must be >=24 characters"
  docker exec --user "${CLI_USER}" "${CONTAINER}" cli/create-user.php \
    --user "${user}" --password "${login_pass}" --api-password "${api_pass}" \
    --language fr --no-default-feeds >/dev/null
  unset login_pass api_pass
  info "created isolated FreshRSS account ${user}"
  import_one "${user}"
done
info "bootstrap complete. API enablement, client login, read-only MCP, Cloudflare Access and site publication remain separate gates."
