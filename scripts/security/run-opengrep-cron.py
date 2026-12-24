#!/usr/bin/env python3
"""Cron TrueNAS quotidien OpenGrep (SAST) sur les quatre dépôts publics, import DefectDojo approuvé.

Décision du propriétaire du 20/12/2026 (remplace « Aucun nouveau cron » du
pilote SAST-01). Par dépôt : clone --depth 1 de master dans un répertoire
jetable root 0700, `sast-sarif.py scan` sans réseau (`unshare --net`), SARIF
réduit au niveau error (chemin relatif, ligne, ruleId, message de règle), puis
import via import-scan-defectdojo.sh dans l'engagement de la table versionnée
config/security/opengrep-engagements.json.

--check : hors ligne, ne lit aucun secret ; vérifie pins, corpus et table.
--run   : root sur TrueNAS. Installe ou vérifie le binaire épinglé, scanne,
          n'importe que si le fichier root-only porte DEFECTDOJO_IMPORT_APPROVED=YES
          et que l'engagement existe (sinon collecte seule : NOT_PROVISIONED).
Un dépôt en échec n'arrête pas les autres : sortie INCOMPLETE et code 1.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
PINS = ROOT / "config/security/opengrep-pins.json"
ENGAGEMENTS = ROOT / "config/security/opengrep-engagements.json"
SAST = ROOT / "scripts/security/sast-sarif.py"
IMPORT = ROOT / "scripts/security/import-scan-defectdojo.sh"
INSTALL_ROOT = Path("/mnt/cpool/var/nabla/opengrep")
WORK_ROOT = INSTALL_ROOT / "work"
INBOX = Path("/mnt/cpool/defectdojo/imports/opengrep")
APPROVAL = Path("/mnt/cpool/secrets/runtime/nabla-github-app/.env.secrets")
REPOS = ("fastapi-sample", "nabla-compose", "nabla-site-alban", "nabla-site-bababou")
ENGAGEMENT = "OpenGrep SAST (master)"
OWNER = "AlbanAndrieu"
SCANNER_URL = re.compile(r"https://github\.com/opengrep/opengrep/releases/download/v[0-9][0-9A-Za-z.+-]{0,40}/opengrep_linux_x86")
MAX_SCANNER_BYTES = 400 * 1024 * 1024
# unshare (util-linux) fait partie de la base Debian de TrueNAS SCALE ; en root il
# retire toute interface sauf lo, et le scan reste un enfant direct du cron
# (code retour et timeout fiables, pas d'unité systemd transitoire à nettoyer).
NETLESS = ("unshare", "--net", "--")

CONTRACT = runpy.run_path(str(ROOT / "scripts/security/sarif_report_contract.py"))
VALIDATE = runpy.run_path(str(ROOT / "scripts/security/validate-defectdojo-report.py"))["validate"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_pins(path: Path = PINS) -> dict:
    pins = json.loads(path.read_text(encoding="utf-8"))
    scanner, rules = pins.get("scanner"), pins.get("rules")
    if (pins.get("schemaVersion") != 1 or set(pins) != {"schemaVersion", "scanner", "rules"}
            or not isinstance(scanner, dict) or set(scanner) != {"version", "url", "sha256"}
            or not isinstance(rules, dict) or set(rules) != {"source", "commit", "path", "sha256"}
            or not re.fullmatch(r"[0-9][0-9A-Za-z.+-]{0,40}", str(scanner["version"]))
            or not SCANNER_URL.fullmatch(str(scanner["url"]))
            or f"/v{scanner['version']}/" not in scanner["url"]
            or not re.fullmatch(r"[0-9a-f]{64}", str(scanner["sha256"]))
            or rules["source"] != "https://github.com/opengrep/opengrep-rules"
            or not re.fullmatch(r"[0-9a-f]{40}", str(rules["commit"]))
            or rules["path"] != "config/security/opengrep/rules.yml"
            or not re.fullmatch(r"[0-9a-f]{64}", str(rules["sha256"]))):
        raise ValueError("invalid OpenGrep pins")
    if sha256_file(ROOT / rules["path"]) != rules["sha256"]:
        raise ValueError("vendored OpenGrep rules differ from their pin")
    return pins


def load_engagements(path: Path = ENGAGEMENTS) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    repos = data.get("repos") if isinstance(data, dict) else None
    if data.get("schemaVersion") != 1 or not isinstance(repos, dict) or set(repos) != set(REPOS):
        raise ValueError("OpenGrep engagement table must list exactly the four repositories")
    for repo, entry in repos.items():
        ident = entry.get("engagementId") if isinstance(entry, dict) else 0
        if (not isinstance(entry, dict) or set(entry) != {"product", "productId", "engagement", "engagementId"}
                or entry["product"] != repo or entry["engagement"] != ENGAGEMENT
                or type(entry["productId"]) is not int or entry["productId"] < 1
                or not (ident is None or (type(ident) is int and ident >= 1))):
            raise ValueError(f"invalid OpenGrep engagement entry for {repo}")
    return repos


def import_approved(path: Path = APPROVAL) -> bool:
    """Seule la référence root-only fait foi ; absente ou non sûre : collecte seule."""
    try:
        for obj in (path.parent, path):
            st = obj.lstat()
            if obj.is_symlink() or st.st_uid != 0 or st.st_gid != 0 or st.st_mode & 0o077:
                return False
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    return "DEFECTDOJO_IMPORT_APPROVED=YES" in (line.strip() for line in lines)


def ensure_scanner(pins: dict, install_root: Path = INSTALL_ROOT) -> Path:
    """Binaire épinglé root 0755 sous <install_root>/<version>/, SHA-256 vérifié à chaque run."""
    scanner = pins["scanner"]
    folder = install_root / scanner["version"]
    binary = folder / "opengrep"
    if not binary.exists():
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o755)  # mkdir subit l'umask 077 du cron
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
            partial = Path(stream.name)
            try:
                with urllib.request.urlopen(scanner["url"], timeout=120) as response:  # noqa: S310 (URL épinglée)
                    size = 0
                    for chunk in iter(lambda: response.read(1 << 20), b""):
                        size += len(chunk)
                        if size > MAX_SCANNER_BYTES:
                            raise ValueError("OpenGrep download exceeds the size budget")
                        stream.write(chunk)
            except BaseException:
                partial.unlink(missing_ok=True)
                raise
        if sha256_file(partial) != scanner["sha256"]:
            partial.unlink(missing_ok=True)
            raise ValueError("downloaded OpenGrep differs from its pinned SHA-256")
        partial.chmod(0o755)
        os.replace(partial, binary)
    st = binary.lstat()
    if (binary.is_symlink() or not binary.is_file() or st.st_uid != os.geteuid()
            or st.st_mode & 0o7777 != 0o755 or sha256_file(binary) != scanner["sha256"]):
        raise ValueError("installed OpenGrep is not the pinned root 0755 binary")
    return binary


def scan(repo: str, workdir: Path, scanner: Path, pins: dict) -> dict | None:
    """Clone, scan sans réseau, minimisation. None : aucun finding de niveau error."""
    source, output = workdir / "src", workdir / "out"
    subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--branch", "master", "--single-branch",
                    f"https://github.com/{OWNER}/{repo}.git", str(source)],
                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, check=True, timeout=600,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run([*NETLESS, sys.executable, str(SAST), "scan", "--root", str(source),
                    "--output", str(output), "--rules", str(ROOT / pins["rules"]["path"]),
                    "--rules-sha256", pins["rules"]["sha256"], "--scanner", str(scanner),
                    "--project", f"{OWNER}/{repo}"],
                   check=True, timeout=1800, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    raw = (output / "opengrep.sarif").read_bytes()
    return CONTRACT["minimize_opengrep"](json.loads(raw))


def submit(repo: str, target: dict, staged: Path) -> None:
    env = {key: value for key, value in os.environ.items() if not key.startswith("DEFECTDOJO_")}
    env.update({
        "DEFECTDOJO_SCAN_TYPE": "SARIF",
        "DEFECTDOJO_SERVICE_ID": f"{repo}-opengrep",
        "DEFECTDOJO_ENGAGEMENT_ID": str(target["engagementId"]),
        "DEFECTDOJO_PRODUCT_NAME": target["product"],
        "DEFECTDOJO_ENGAGEMENT_NAME": target["engagement"],
        "DEFECTDOJO_IMPORT_APPROVED": "YES",
        "DEFECTDOJO_IMPORT_RECEIPT_FILE": str(staged.with_suffix(".import-response.json")),
    })
    subprocess.run(["bash", str(IMPORT), "--apply", str(staged)], env=env, check=True, timeout=300)


def process(repo: str, target: dict, scanner: Path, pins: dict, approved: bool,
            work_root: Path = WORK_ROOT, inbox: Path = INBOX, today: str | None = None) -> str:
    """Un dépôt ; retourne la ligne d'état. Lève en cas d'échec, sans contenu de finding."""
    workdir = Path(tempfile.mkdtemp(prefix=f"{repo}-", dir=work_root))
    try:
        minimal = scan(repo, workdir, scanner, pins)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    if minimal is None:
        return f"EMPTY: {repo} findings=0 (nothing imported)"
    payload = json.dumps(minimal, indent=2, sort_keys=True).encode() + b"\n"
    VALIDATE(f"{repo}-opengrep", "SARIF", payload)
    count = len(minimal["runs"][0]["results"])
    staged = inbox / f"{repo}-{today or datetime.now(timezone.utc).strftime('%Y-%m-%d')}-opengrep.json"
    if staged.with_suffix(".import-response.json").exists():
        return f"ALREADY_IMPORTED: {staged.name}"
    inbox.mkdir(mode=0o700, parents=True, exist_ok=True)
    inbox.chmod(0o700)  # ACL NFSv4 héritées du dataset defectdojo : mkdir donne 770
    staged.write_bytes(payload)
    staged.chmod(0o600)
    if target["engagementId"] is None:
        return f"NOT_PROVISIONED: {repo} findings={count} (collected, no engagement yet)"
    if not approved:
        return f"COLLECTED: {repo} findings={count} (DEFECTDOJO_IMPORT_APPROVED absent)"
    submit(repo, target, staged)
    return f"IMPORTED: {staged.name} findings={count} verified=false"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    try:
        pins, targets = load_pins(), load_engagements()
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        print(f"REJECTED: configuration {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if args.check:
        print(f"CHECK: OpenGrep {pins['scanner']['version']} sha256={pins['scanner']['sha256']}")
        print(f"CHECK: rules {pins['rules']['commit'][:12]} sha256={pins['rules']['sha256']}")
        print(f"CHECK: network isolation {' '.join(NETLESS)} available={shutil.which(NETLESS[0]) is not None}")
        for repo, target in sorted(targets.items()):
            state = "NOT_PROVISIONED" if target["engagementId"] is None else f"engagement={target['engagementId']}"
            print(f"PLAN: {repo} product={target['productId']} {state}")
        print("CHECK: no network, no secret read; import only with DEFECTDOJO_IMPORT_APPROVED=YES")
        return 0
    if os.geteuid() != 0:
        print("REFUSED: --run requires root on TrueNAS", file=sys.stderr)
        return 2
    os.umask(0o077)
    try:
        WORK_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        scanner = ensure_scanner(pins)
    except (ValueError, OSError) as exc:
        print(f"INCOMPLETE: scanner unavailable ({type(exc).__name__}); no repository scanned")
        return 1
    approved = import_approved()
    failures = []
    for repo, target in sorted(targets.items()):
        try:
            print(process(repo, target, scanner, pins, approved))
        except (ValueError, KeyError, OSError, json.JSONDecodeError,
                subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            # Classe d'erreur seulement : jamais de code, chemin source ni sortie du scanner.
            failures.append(f"{repo}: {type(exc).__name__}")
            print("REJECTED: " + failures[-1])
    if failures:
        print(f"INCOMPLETE: {len(failures)} repository scan(s) rejected; the other repositories were still processed")
        return 1
    print(f"SUMMARY: repositories={len(targets)} import_approved={approved}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
