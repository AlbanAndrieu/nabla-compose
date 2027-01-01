#!/usr/bin/env python3
"""Importe dans DefectDojo, comme non vérifiés, les hypothèses des runs scellés
du cron OpenClaw security-audit-daily (décision du 15/12/2026).

L'agent de la devbox ne voit jamais le jeton DefectDojo : ce script tourne en
root sur TrueNAS, lit les runs scellés (summary.json présent), refuse tout
verdict autre que needs_validation (la devbox ne peut pas confirmer), exporte
avec export-security-audit-findings.py (Info, titre préfixé, ni payload ni
patch) puis délègue l'envoi à import-scan-defectdojo.sh (validation, verified=false).

--check : aucun réseau, aucune écriture hors d'un fichier temporaire.
--run   : dépose le rapport dans l'inbox root 0700 et importe. Le reçu
          DefectDojo marque le run comme traité ; un reçu ambigu se réconcilie
          à la main, comme pour les autres producteurs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config/security/security-audit-engagements.json"
IMPORT = ROOT / "scripts/security/import-scan-defectdojo.sh"
INBOX = Path("/mnt/cpool/defectdojo/imports/security-audit")
RUN = re.compile(r"run-(\d{4}-\d{2}-\d{2})")
MAX_FINDINGS_BYTES = 2 * 1024 * 1024


def _load(name: str):
    return runpy.run_path(str(ROOT / "scripts/security" / name))


EXPORT = _load("export-security-audit-findings.py")["export"]
VALIDATE = _load("validate-defectdojo-report.py")["validate"]


def pending(runs_root: Path, inbox: Path, repos: dict):
    """Runs scellés, d'un dépôt avec engagement, sans reçu d'import."""
    for repo, target in sorted(repos.items()):
        base = runs_root / repo
        if target is None or base.is_symlink() or not base.is_dir():
            continue
        for run in sorted(base.iterdir()):
            match = RUN.fullmatch(run.name)
            if not match or run.is_symlink() or not (run / "summary.json").is_file():
                continue
            staged = inbox / f"{repo}-{match[1]}-security-audit.json"
            if not staged.with_suffix(".import-response.json").exists():
                yield repo, target, run, staged


def read_regular(path: Path, limit: int = MAX_FINDINGS_BYTES) -> bytes:
    """Lit un fichier ordinaire du run : la devbox ne doit pas pouvoir bloquer
    l'import root avec une FIFO ni le rediriger avec un lien symbolique."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError(f"{path.name} must be a regular file under {limit} bytes")
        return handle.read(limit + 1)


def needs_validation(run: Path) -> list:
    """findings.json du run, identique à son manifeste de scellement."""
    data = read_regular(run / "findings.json")
    manifest = json.loads(read_regular(run / "manifest.json"))
    if len(data) > MAX_FINDINGS_BYTES or hashlib.sha256(data).hexdigest() != manifest.get("findings.json"):
        raise ValueError("findings.json differs from the sealed manifest")
    records = json.loads(data)
    # Un agent compromis ne doit pas pouvoir injecter un « confirmed High ».
    if not isinstance(records, list) or any(
            not isinstance(r, dict) or r.get("verdict") != "needs_validation" for r in records):
        raise ValueError("devbox runs may only carry needs_validation records")
    return records


def submit(repo: str, target: dict, report: dict, staged: Path, apply: bool) -> None:
    env = {
        **os.environ,
        "DEFECTDOJO_SCAN_TYPE": "Generic Findings Import",
        "DEFECTDOJO_SERVICE_ID": f"{repo}-security-audit",
        "DEFECTDOJO_ENGAGEMENT_ID": str(target["engagementId"]),
        "DEFECTDOJO_PRODUCT_NAME": target["product"],
        "DEFECTDOJO_ENGAGEMENT_NAME": target["engagement"],
    }
    payload = json.dumps(report, indent=2) + "\n"
    if not apply:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / staged.name
            path.write_text(payload, encoding="utf-8")
            subprocess.run(["bash", str(IMPORT), "--check", str(path)], env=env, check=True)
        return
    staged.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    staged.parent.chmod(0o700)  # ACL NFSv4 héritées du dataset defectdojo : mkdir donne 770
    staged.write_text(payload, encoding="utf-8")
    staged.chmod(0o600)
    env.update(DEFECTDOJO_IMPORT_APPROVED="YES",
               DEFECTDOJO_IMPORT_RECEIPT_FILE=str(staged.with_suffix(".import-response.json")))
    subprocess.run(["bash", str(IMPORT), "--apply", str(staged)], env=env, check=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if args.run and os.geteuid() != 0:
        print("REFUSED: --run requires root on TrueNAS (DefectDojo token and inbox)", file=sys.stderr)
        return 2
    failures = imported = 0
    for repo, target, run, staged in pending(Path(config["runsRoot"]), INBOX, config["repos"]):
        try:
            report = EXPORT(repo, needs_validation(run))
            if not report["findings"]:
                continue
            VALIDATE(f"{repo}-security-audit", "Generic Findings Import", json.dumps(report).encode())
            submit(repo, target, report, staged, args.run)
            imported += 1
            print(f"IMPORTED: {staged.name} findings={len(report['findings'])} verified=false"
                  if args.run else f"WOULD_IMPORT: {staged.name} findings={len(report['findings'])}")
        except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
            # Nom du run et classe d'erreur seulement : jamais de contenu de finding.
            failures += 1
            print(f"FAILED: {repo}/{run.name} {type(exc).__name__}", file=sys.stderr)
    skipped = sorted(repo for repo, target in config["repos"].items() if target is None)
    print(f"SUMMARY: imported={imported} failed={failures} no_engagement={','.join(skipped) or '-'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
