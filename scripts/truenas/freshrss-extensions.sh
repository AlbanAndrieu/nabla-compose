#!/usr/bin/env bash
# Install reviewed FreshRSS extensions pinned by commit and tarball sha256.
# --check (default): compare installed pins; --apply: install/replace (root, FRESHRSS_APPROVE_APPLY=YES).
# Enabling an extension and its settings (webhook URL, LLM key) stay per-user, in the FreshRSS UI.
set -euo pipefail
set +x

MODE="${1:---check}"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
PINS="${FRESHRSS_EXTENSIONS_PINS:-${ROOT}/config/freshrss/extensions.json}"
# shellcheck source=../lib/common.sh
source "${ROOT}/scripts/lib/common.sh"
case "${MODE}" in --check|--apply) ;; *) fail "usage: freshrss-extensions.sh [--check|--apply]" ;; esac
command -v python3 >/dev/null || fail "python3 required"
[[ -r "${PINS}" ]] || fail "pins file missing: ${PINS}"
if [[ "${MODE}" == --apply ]]; then
  [[ "${EUID}" == 0 ]] || fail "apply must be run as root on TrueNAS"
  [[ "${FRESHRSS_APPROVE_APPLY:-}" == YES ]] || fail "explicit approval required: FRESHRSS_APPROVE_APPLY=YES"
  command -v curl >/dev/null || fail "curl required"
fi

python3 - "${PINS}" "${MODE}" <<'PY'
import hashlib, json, os, re, shutil, subprocess, sys, tarfile, tempfile, urllib.parse
pins_path, mode = sys.argv[1], sys.argv[2]
pins = json.load(open(pins_path))
target = pins["target"]
if not target.startswith("/mnt/cpool/freshrss/"):
    raise SystemExit("ERROR: unexpected extension target")
apply = mode == "--apply"
failed = False
for ext in pins["extensions"]:
    name, repo, commit, digest, path = ext["name"], ext["repo"], ext["commit"], ext["sha256"], ext["path"]
    if not (re.fullmatch(r"xExtension-[A-Za-z0-9]+", name) and re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", repo)
            and re.fullmatch(r"[0-9a-f]{40}", commit) and re.fullmatch(r"[0-9a-f]{64}", digest)
            and (path == "." or re.fullmatch(r"[A-Za-z0-9._-]+", path))):
        raise SystemExit(f"ERROR: invalid pin for {name}")
    dest = os.path.join(target, name)
    marker = os.path.join(dest, ".nabla-pin")
    installed = open(marker).read().strip() if os.path.isfile(marker) else None
    if installed == commit:
        print(f"OK: {name} at {commit[:12]}")
        continue
    print(f"INFO: {name} installed={installed and installed[:12]} pinned={commit[:12]}")
    if not apply:
        failed = True
        continue
    with tempfile.TemporaryDirectory(prefix="freshrss-ext-") as tmp:
        archive = os.path.join(tmp, "src.tgz")
        url = f"https://codeload.github.com/{repo}/legacy.tar.gz/{commit}"
        subprocess.run(["curl", "-sSfL", "--proto", "=https", "--max-time", "120", "-o", archive, url], check=True)
        actual = hashlib.sha256(open(archive, "rb").read()).hexdigest()
        if actual != digest:
            raise SystemExit(f"ERROR: {name} sha256 mismatch ({actual})")
        extract = os.path.join(tmp, "x")
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                if not (member.isfile() or member.isdir()) or member.name.startswith("/") or ".." in member.name.split("/"):
                    raise SystemExit(f"ERROR: {name} archive holds an unsafe entry: {member.name}")
            tar.extractall(extract, filter="data")
        top = os.path.join(extract, os.listdir(extract)[0])
        source = os.path.normpath(os.path.join(top, path))
        if not os.path.isfile(os.path.join(source, "metadata.json")) or not os.path.isfile(os.path.join(source, "extension.php")):
            raise SystemExit(f"ERROR: {name} is not a FreshRSS extension")
        staging = os.path.join(target, f".{name}.new")
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(source, staging, symlinks=False)
        open(os.path.join(staging, ".nabla-pin"), "w").write(commit + "\n")
        # root-owned, group-readable only: the entrypoint (no DAC_OVERRIDE) and Apache can read, nobody rewrites it.
        for base, dirs, files in os.walk(staging):
            os.chown(base, 0, 33); os.chmod(base, 0o750)
            for f in files:
                p = os.path.join(base, f); os.chown(p, 0, 33); os.chmod(p, 0o640)
        old = os.path.join(target, f".{name}.old")
        shutil.rmtree(old, ignore_errors=True)
        if os.path.isdir(dest):
            os.rename(dest, old)
        os.rename(staging, dest)
        shutil.rmtree(old, ignore_errors=True)
        print(f"OK: {name} installed at {commit[:12]}")
if failed:
    raise SystemExit("ERROR: extensions differ from pins; run --apply after review")
PY
