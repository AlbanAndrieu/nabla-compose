#!/usr/bin/env bash
# Converge per-user FreshRSS settings (extension options, enabled extensions, OPML subscriptions)
# on config/freshrss/user-config.json.
# --check (default): list drifting keys and missing feeds, never values; --apply: write them
# (root on TrueNAS, FRESHRSS_APPROVE_APPLY=YES). Secrets are read from runtime files on the host
# and reach the container on stdin only. Managed feeds can move; never remove a feed or category.
set -euo pipefail
set +x

MODE="${1:---check}"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
CONFIG="${FRESHRSS_USER_CONFIG:-${ROOT}/config/freshrss/user-config.json}"
# shellcheck source=../lib/common.sh
source "${ROOT}/scripts/lib/common.sh"
case "${MODE}" in --check | --apply) ;; *) fail "usage: freshrss-user-config.sh [--check|--apply]" ;; esac
command -v python3 >/dev/null || fail "python3 required"
[[ -r "${CONFIG}" ]] || fail "config missing: ${CONFIG}"
[[ "${EUID}" == 0 ]] || fail "run as root on TrueNAS (runtime secrets and docker)"
if [[ "${MODE}" == --apply ]]; then
  [[ "${FRESHRSS_APPROVE_APPLY:-}" == YES ]] || fail "explicit approval required: FRESHRSS_APPROVE_APPLY=YES"
fi

python3 - "${CONFIG}" "${MODE}" "${ROOT}" <<'PY'
import json, os, re, subprocess, sys, urllib.request, xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

config_path, mode, root = sys.argv[1], sys.argv[2], sys.argv[3]
apply = mode == "--apply"
cfg = json.load(open(config_path))
container = cfg["container"]
if not re.fullmatch(r"[A-Za-z0-9_.-]+", container):
    raise SystemExit("ERROR: invalid container name")

# Runs as www-data in the container: compares or writes users/<u>/config.php, prints drifting key names only.
PHP = r'''
$in = json_decode(stream_get_contents(STDIN), true);
$path = "/var/www/FreshRSS/data/users/" . $in["user"] . "/config.php";
$c = include $path;
if (!is_array($c)) { fwrite(STDERR, "unreadable user config\n"); exit(2); }
$drift = [];
foreach ($in["extensions_enabled"] as $name => $on) {
  if (($c["extensions_enabled"][$name] ?? null) !== $on) { $drift[] = "extensions_enabled.$name"; $c["extensions_enabled"][$name] = $on; }
}
foreach ($in["extensions"] as $ext => $values) {
  foreach ($values as $k => $v) {
    if (($c["extensions"][$ext][$k] ?? null) !== $v) { $drift[] = "$ext.$k"; $c["extensions"][$ext][$k] = $v; }
  }
}
if ($in["apply"] && $drift) {
  copy($path, $path . ".bak-nabla");
  $tmp = $path . ".tmp";
  file_put_contents($tmp, "<?php\nreturn " . var_export($c, true) . ";\n", LOCK_EX);
  if (!is_array(include $tmp)) { unlink($tmp); fwrite(STDERR, "invalid rewrite\n"); exit(3); }
  rename($tmp, $path);
}
echo json_encode($drift), "\n";
'''

def docker(args, stdin=None, user="www-data"):
    return subprocess.run(["docker", "exec", "-i", "-u", user, container, *args],
                          input=stdin, capture_output=True, text=True, timeout=900)

def secret(ref):
    path, var = ref["secretFile"], ref["variable"]
    if not path.startswith("/mnt/cpool/secrets/runtime/") or ".." in path or not re.fullmatch(r"[A-Z0-9_]+", var):
        raise SystemExit("ERROR: secret reference outside runtime secrets")
    for line in open(path, encoding="utf-8"):
        line = line.strip().removeprefix("export ")
        if line.startswith(var + "="):
            value = line.split("=", 1)[1].strip().strip("'\"")
            if value:
                return value
    raise SystemExit(f"ERROR: {var} missing in {path}")

def resolve(value):
    if isinstance(value, dict) and set(value) == {"secretFile", "variable"}:
        return secret(value)
    if isinstance(value, dict):
        return {k: resolve(v) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v) for v in value]
    return value

def settings(user, enabled, extensions):
    proc = docker(["php", "-r", PHP], json.dumps({"user": user, "apply": apply,
                  "extensions_enabled": enabled, "extensions": extensions}))
    if proc.returncode != 0:
        raise SystemExit(f"ERROR: {user} settings ({proc.stderr.strip()[:200]})")
    return json.loads(proc.stdout.strip().splitlines()[-1])

def opml_feeds(text):
    return {o.get("xmlUrl"): o for o in ET.fromstring(text).iter("outline") if o.get("xmlUrl")}

def final_url(url):
    # FreshRSS stores the target of a permanent redirect: a declared URL that redirects to a
    # subscribed feed is never "present", and importing it again creates a duplicate.
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "nabla-freshrss-config/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - https feed URLs from the repository
            return response.geturl()
    except Exception:
        return url

def category_plan(user, renames, feeds, do_apply):
    code = open(os.path.join(root, "scripts/truenas/freshrss-reconcile-categories.php"),
                encoding="utf-8").read().removeprefix("<?php")
    proc = docker(["php", "-r", code], json.dumps({
        "user": user, "apply": do_apply, "renames": renames, "feeds": feeds}))
    if proc.returncode != 0:
        raise SystemExit(f"ERROR: {user} category reconciliation failed")
    return json.loads(proc.stdout.strip().splitlines()[-1])

def user_feeds(user):
    exported = docker(["php", "/var/www/FreshRSS/cli/export-opml-for-user.php", "--user", user])
    if exported.returncode != 0:
        raise SystemExit(f"ERROR: {user} OPML export failed")
    return set(opml_feeds(exported.stdout[exported.stdout.find("<?xml"):]))

failed = False
for user, spec in cfg["users"].items():
    if not re.fullmatch(r"[a-z0-9_]+", user):
        raise SystemExit("ERROR: invalid user name")
    drift = settings(user, spec.get("extensions_enabled", {}), resolve(spec.get("extensions", {})))
    for key in drift:
        print(f"{'FIXED' if apply else 'DRIFT'}: {user} {key}")
    failed |= bool(drift) and not apply

    present = user_feeds(user)
    managed = {}
    for source in spec.get("opml", []):
        if not source.get("reconcileCategory", False):
            continue
        path = os.path.normpath(os.path.join(root, source["file"]))
        if not path.startswith(root + os.sep):
            raise SystemExit("ERROR: OPML outside the repository")
        for url in opml_feeds(open(path, encoding="utf-8").read()):
            target = source["category"]
            if url in managed and managed[url] != target:
                raise SystemExit("ERROR: conflicting managed categories")
            managed[url] = target
    # Match the exact subscribed URL for permanent redirects; do not reimport.
    # This applies only to the explicitly managed public OPML files.
    for url, category in list(managed.items()):
        if url not in present:
            final = final_url(url)
            if final != url and final in present:
                if final in managed and managed[final] != category:
                    raise SystemExit("ERROR: conflicting redirected categories")
                managed[final] = category
    renames = spec.get("categoryRenames", {})
    if managed or renames:
        changes = category_plan(user, renames, managed, apply)
        changed = changes["renamed"] + changes["moved"]
        print(f"{'FIXED' if apply else 'DRIFT' if changed else 'OK'}: {user} categories "
              f"renamed={changes['renamed']} moved={changes['moved']}")
        failed |= bool(changed) and not apply
    imported = 0
    for source in spec.get("opml", []):
        path = os.path.normpath(os.path.join(root, source["file"]))
        if not path.startswith(root + os.sep):
            raise SystemExit("ERROR: OPML outside the repository")
        category = source["category"]
        missing = {u: o for u, o in opml_feeds(open(path, encoding="utf-8").read()).items() if u not in present}
        for url in list(missing):
            target = final_url(url)
            if target != url and target in present:
                print(f"REDIRECTED: {user} {category} {url} -> {target}; declare the final URL in the OPML")
                del missing[url]
                failed = True
        if not missing:
            print(f"OK: {user} {category} feeds present")
            continue
        print(f"{'ADD' if apply else 'MISSING'}: {user} {category} {len(missing)} feeds")
        if not apply:
            failed = True
            continue
        body = "".join(f"<outline type=\"rss\" text={quoteattr(o.get('text') or o.get('title') or u)} xmlUrl={quoteattr(u)}"
                       + (f" htmlUrl={quoteattr(o.get('htmlUrl'))}" if o.get("htmlUrl") else "") + "/>"
                       for u, o in missing.items())
        opml = f'<?xml version="1.0" encoding="UTF-8"?><opml version="2.0"><head><title>nabla</title></head><body><outline text={quoteattr(category)}>{body}</outline></body></opml>'
        # FreshRSS picks the import format from the file extension: an extension-less file is silently ignored.
        proc = docker(["sh", "-c", f"f=$(mktemp --suffix=.opml) && cat > $f && php /var/www/FreshRSS/cli/import-for-user.php --user {user} --filename $f; rc=$?; rm -f $f; exit $rc"], opml)
        if proc.returncode != 0:
            raise SystemExit(f"ERROR: {user} import of {category} failed")
        present = user_feeds(user)
        still = [u for u in missing if u not in present]
        if still:
            raise SystemExit(f"ERROR: {user} {category} import left {len(still)} feeds missing")
        imported += len(missing)
    if apply and (managed or renames):
        # Reread after import, because general and dedicated manifests may overlap.
        changes = category_plan(user, renames, managed, True)
        if changes["renamed"] or changes["moved"]:
            print(f"FIXED: {user} final category reconciliation")
        verified = category_plan(user, renames, managed, False)
        if verified["renamed"] or verified["moved"]:
            raise SystemExit(f"ERROR: {user} category reconciliation did not converge")
    if imported:
        # First fetch of new feeds with the Webhook off: their backlog must not flood Slack.
        webhook = spec.get("extensions_enabled", {}).get("Webhook", False)
        if webhook:
            settings(user, {"Webhook": False}, {})
        docker(["php", "/var/www/FreshRSS/cli/actualize-user.php", "--user", user])
        if webhook:
            settings(user, {"Webhook": True}, {})
        print(f"OK: {user} {imported} feeds imported and fetched")
if failed:
    raise SystemExit("ERROR: FreshRSS user config differs; run --apply after review")
PY
