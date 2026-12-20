#!/usr/bin/env python3
"""TrueNAS native Cron entrypoint: load only validated root-owned secret references.

The PEM is a separate Vaultwarden-materialized 0600 file, never a dotenv
variable or process environment value. Default --check is offline.

Import automatique (décision du propriétaire du 19/12/2026) : seulement si le
fichier root-only porte DEFECTDOJO_IMPORT_APPROVED=YES ; les engagements cibles
viennent de la table versionnée config/security/defectdojo-collector-engagements.json.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import subprocess

APP = Path("/mnt/cpool/secrets/runtime/nabla-github-app")
ENV = APP / ".env.secrets"
CONFIG = APP / "github-app.json"
PEM = APP / "github-app-private-key.pem"
POLL = Path("/mnt/cpool/compose/nabla-compose/scripts/security/poll-defectdojo-gh-artifacts.py")
REFRESH = Path("/mnt/cpool/compose/nabla-compose/scripts/security/refresh-ctem-private-evidence.py")
ENGAGEMENTS = POLL.parents[2] / "config/security/defectdojo-collector-engagements.json"
REQUIRED_KEYS = {"GITHUB_APP_CONFIG_FILE", "GITHUB_APP_PRIVATE_KEY_FILE", "DEFECTDOJO_FASTAPI_PULL_APPROVED"}
# Facultatives : l'ancien fichier à trois clés reste valide (collecte seule).
APPROVAL_KEYS = {"DEFECTDOJO_FASTAPI_PULL_APPROVED", "DEFECTDOJO_IMPORT_APPROVED", "DEFECTDOJO_FASTAPI_IMPORT_APPROVED"}
PREFIX = {"alban": "SITE_ALBAN", "bababou": "SITE_BABABOU", "compose": "COMPOSE", "fastapi-sample": "FASTAPI_SAMPLE"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()-]{0,99}")


def verify_private(path: Path, *, directory: bool = False) -> None:
    if path.is_symlink() or (not path.is_dir() if directory else not path.is_file()):
        raise ValueError("missing private GitHub App runtime resource")
    st = path.stat()
    if st.st_uid != 0 or st.st_gid != 0:
        raise ValueError("GitHub App runtime resources must belong to root")
    if st.st_mode & 0o077:
        raise ValueError("GitHub App runtime resource accessible to non-root")


def references() -> dict[str, str]:
    if os.geteuid() != 0:
        raise ValueError("native Cron requires TrueNAS root identity")
    for obj, directory in ((APP, True), (ENV, False), (CONFIG, False), (PEM, False)):
        verify_private(obj, directory=directory)
    mapping: dict[str, str] = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        if line.count("=") != 1:
            raise ValueError("unsupported Cron dotenv value")
        key, value = line.split("=", 1)
        if key in mapping or key not in REQUIRED_KEYS | APPROVAL_KEYS:
            raise ValueError("unknown or duplicate Cron dotenv key")
        mapping[key] = value
    if (not REQUIRED_KEYS <= set(mapping)
            or mapping["GITHUB_APP_CONFIG_FILE"] != str(CONFIG)
            or mapping["GITHUB_APP_PRIVATE_KEY_FILE"] != str(PEM)
            or any(mapping[k] not in ("YES", "NO") for k in APPROVAL_KEYS & set(mapping))):
        raise ValueError("Cron dotenv must reference the exact canonical runtime")
    return mapping


def engagement_env(path: Path = ENGAGEMENTS) -> dict[str, str]:
    """Table versionnée des engagements -> variables par source lues par le collecteur."""
    data = json.loads(path.read_text(encoding="utf-8"))
    sources = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(sources, dict) or set(sources) != set(PREFIX):
        raise ValueError("collector engagement map must list exactly the four sources")
    env: dict[str, str] = {}
    for source, entry in sources.items():
        if (not isinstance(entry, dict) or set(entry) != {"product", "engagement", "engagementId"}
                or type(entry["engagementId"]) is not int or entry["engagementId"] < 1
                or not all(isinstance(entry[k], str) and NAME.fullmatch(entry[k])
                           for k in ("product", "engagement"))):
            raise ValueError("invalid collector engagement entry")
        prefix = PREFIX[source]
        env[f"DEFECTDOJO_{prefix}_ENGAGEMENT_ID"] = str(entry["engagementId"])
        env[f"DEFECTDOJO_{prefix}_PRODUCT_NAME"] = entry["product"]
        env[f"DEFECTDOJO_{prefix}_ENGAGEMENT_NAME"] = entry["engagement"]
    return env


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    args = p.add_mutually_exclusive_group(required=True)
    args.add_argument("--check", action="store_true")
    args.add_argument("--run", action="store_true")
    options = p.parse_args()
    if options.check:
        print("CHECK: native Cron launcher reads allowlisted references only; no secrets or network")
        print("CHECK: import only when DEFECTDOJO_IMPORT_APPROVED=YES, into versioned existing engagements")
        return 0
    refs = references()
    checkout = POLL.parents[2]
    if checkout.is_symlink() or not POLL.is_file() or REFRESH.is_symlink() or not REFRESH.is_file():
        raise ValueError("canonical TrueNAS collector missing")
    import github_app_auth
    for repo in sorted(github_app_auth.ALLOWED_REPOSITORIES):
        github_app_auth.configuration(repo)
    child_env = os.environ.copy()
    for key in APPROVAL_KEYS:
        child_env.pop(key, None)  # seule la référence root-only fait foi, jamais l'environnement du cron
    child_env["DEFECTDOJO_FASTAPI_PULL_APPROVED"] = refs["DEFECTDOJO_FASTAPI_PULL_APPROVED"]
    importing = refs.get("DEFECTDOJO_IMPORT_APPROVED") == "YES"
    if importing:
        child_env.update(engagement_env())
        child_env["DEFECTDOJO_IMPORT_APPROVED"] = "YES"
        child_env["DEFECTDOJO_FASTAPI_IMPORT_APPROVED"] = refs.get("DEFECTDOJO_FASTAPI_IMPORT_APPROVED", "NO")
    # Keep the existing collector unchanged, then render a read-only private
    # coverage view even when collection failed. A stale run never hides failure.
    try:
        polled = subprocess.run(
            [sys.executable, str(POLL), "--source", "all", "--pull-and-import" if importing else "--pull"],
            env=child_env, check=False, timeout=900
        )
        refreshed = subprocess.run(
            [sys.executable, str(REFRESH), "--run"],
            env=child_env, check=False, timeout=900
        )
    except subprocess.TimeoutExpired:
        raise ValueError("CTEM cron operation timed out") from None
    if polled.returncode != 0:
        return polled.returncode
    return refreshed.returncode


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        raise SystemExit(main())
    except (ValueError, OSError):
        raise SystemExit("REJECTED: Cron runtime references not provisioned or unsafe") from None
