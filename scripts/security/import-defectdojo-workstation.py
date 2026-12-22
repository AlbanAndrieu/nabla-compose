#!/usr/bin/env python3
"""Importe un rapport dans DefectDojo depuis la workstation (LAN), pour tous les dépôts.

Même contrat que import-scan-defectdojo.sh (crons TrueNAS) : validate-defectdojo-report.py,
reimport-scan dans un engagement existant, auto_create_context=false,
close_old_findings=false, verified=false, même test_title (donc même Test).

Différences propres à la workstation :
- le jeton arrive sur stdin (bw-session run … | ce script), jamais en argv ni en variable ;
- HTTPS vérifié vers defectdojo.int, épinglé sur l'IP LAN de TrueNAS, refusé si la
  route sortante ne part pas de 172.17.0.0/24 ;
- le reçu <rapport>.import-response.json (0600) bloque un second envoi du même rapport.

--check : validation seule, sans réseau ni jeton.
--apply : envoi.

Raccourci --security-audit-run : exporte le findings.json d'un run du skill
security-audit (export-security-audit-findings.py) et prend l'engagement dans
config/security/security-audit-engagements.json.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import socket
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HOST = "defectdojo.int.albandrieu.com"
EDGE_IP = "172.17.0.24"
LAN = ipaddress.ip_network("172.17.0.0/24")
API = f"https://{HOST}/api/v2/reimport-scan/"
MAX_REPORT_BYTES = 10_000_000
SERVICE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()-]{0,99}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{24,128}")
# curl -F interprète « ; » et « , » : le chemin du rapport reste dans un alphabet sûr.
SAFE_PATH = re.compile(r"/[A-Za-z0-9._/-]+")


def _load(name: str) -> dict:
    return runpy.run_path(str(ROOT / "scripts/security" / name))


def read_private(path: Path) -> bytes:
    """Fichier ordinaire privé (pas de lien, FIFO ni mode group/other), borné."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or not 0 < info.st_size <= MAX_REPORT_BYTES:
            raise ValueError(f"{path.name} must be a private (0600) regular file under 10 MB")
        return handle.read(MAX_REPORT_BYTES + 1)


def write_private(path: Path, payload: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        os.fchmod(handle.fileno(), 0o600)
        handle.write(payload)


def security_audit_target(repo: str, run_dir: Path) -> tuple[dict, Path]:
    """Exporte le run du skill et renvoie l'engagement « Security audit skill » du dépôt."""
    config = json.loads((ROOT / "config/security/security-audit-engagements.json").read_text(encoding="utf-8"))
    target = config["repos"].get(repo)
    if not target or not target.get("engagementId"):
        raise ValueError(f"no security-audit engagement configured for {repo}")
    records = json.loads(read_private(run_dir / "findings.json"))
    report = _load("export-security-audit-findings.py")["export"](repo, records)
    if not report["findings"]:
        raise SystemExit("NOTHING: no confirmed or needs_validation record to import")
    out = run_dir / "defectdojo-generic-findings.json"
    write_private(out, (json.dumps(report, indent=2) + "\n").encode())
    return {
        "service": f"{repo}-security-audit",
        "scan_type": "Generic Findings Import",
        "engagement": target["engagementId"],
        "product": target["product"],
        "engagement_name": target["engagement"],
    }, out


def check_target(target: dict, report: Path) -> None:
    if not (SERVICE.fullmatch(target["service"]) and NAME.fullmatch(target["product"]) and NAME.fullmatch(target["engagement_name"])):
        raise ValueError("invalid service, product or engagement name")
    if not isinstance(target["engagement"], int) or target["engagement"] < 1:
        raise ValueError("an existing positive engagement id is required (no auto-create)")
    if not SAFE_PATH.fullmatch(str(report)):
        raise ValueError("report path must be absolute and use [A-Za-z0-9._/-] only")
    _load("validate-defectdojo-report.py")["validate"](target["service"], target["scan_type"], read_private(report))


def lan_source() -> None:
    """Route sortante vers TrueNAS depuis le LAN (connect UDP : aucun paquet émis)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect((EDGE_IP, 443))
        if ipaddress.ip_address(probe.getsockname()[0]) not in LAN:
            raise RuntimeError("workstation is not on the TrueNAS LAN; no public fallback")


def read_token(stream) -> str:
    if stream.isatty():
        raise RuntimeError("pipe the token on stdin (bw-session run ...), never type or pass it")
    token = stream.read(257).strip()
    if not TOKEN.fullmatch(token):
        raise RuntimeError("invalid import token format")
    return token


def submit(target: dict, report: Path, token: str, first_import: bool = False) -> str:
    receipt = report.with_suffix(".import-response.json")
    # O_EXCL : un reçu existant (même réussi) bloque un second envoi du même rapport.
    os.close(os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
    mime = "application/xml" if target["scan_type"] == "ZAP Scan" else "application/json"
    command = [
        "curl",
        "--config",
        "-",
        "--silent",
        "--show-error",
        "--noproxy",
        "*",
        "--proto",
        "=https",
        "--resolve",
        f"{HOST}:443:{EDGE_IP}",
        "--max-redirs",
        "0",
        "--connect-timeout",
        "5",
        "--max-time",
        "180",
        "--output",
        str(receipt),
        "--write-out",
        "%{http_code}",
        "--request",
        "POST",
        # reimport-scan ne crée pas de Test : le premier import d'un engagement passe par import-scan.
        API.replace("reimport-scan", "import-scan") if first_import else API,
        "--form-string",
        f"engagement={target['engagement']}",
        "--form-string",
        f"product_name={target['product']}",
        "--form-string",
        f"engagement_name={target['engagement_name']}",
        "--form-string",
        f"scan_type={target['scan_type']}",
        "--form-string",
        f"test_title=nabla-{target['service']}-{target['scan_type']}",
        "--form-string",
        "minimum_severity=Info",
        "--form-string",
        "verified=false",
        "--form-string",
        "active=true",
        "--form-string",
        "background_import=false",
        "--form-string",
        "auto_create_context=false",
        "--form-string",
        "close_old_findings=false",
        "--form",
        f"file=@{report};type={mime}",
    ]
    # Le jeton passe par la config curl sur stdin : absent de l'argv et de l'environnement.
    result = subprocess.run(  # noqa: S603 - argv fixe, valeurs validées
        command, input=f'header = "Authorization: Token {token}"\n', capture_output=True, text=True, check=False
    )
    http = result.stdout.strip()
    if result.returncode or http not in {"200", "201", "202"}:
        body = receipt.read_text(encoding="utf-8", errors="replace")[:300] if receipt.exists() else ""
        receipt.unlink(missing_ok=True)
        raise RuntimeError(f"DefectDojo import failed: curl={result.returncode} http={http or '-'} {body}")
    os.chmod(receipt, 0o600)
    try:
        test_id = json.loads(receipt.read_text(encoding="utf-8")).get("test_id", "unknown")
    except (ValueError, AttributeError):
        test_id = "unknown"
    return f"API_ACCEPTED: http={http} test_id={test_id} receipt={receipt}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--security-audit-run", type=Path, help="run directory of the security-audit skill")
    parser.add_argument("--repo", help="repository slug, with --security-audit-run")
    parser.add_argument("--report", type=Path, help="absolute path of an already exported report")
    parser.add_argument("--service")
    parser.add_argument("--scan-type")
    parser.add_argument("--engagement-id", type=int)
    parser.add_argument("--product-name")
    parser.add_argument("--engagement-name")
    parser.add_argument("--first-import", action="store_true", help="engagement without Test yet (import-scan)")
    args = parser.parse_args(argv)
    try:
        if args.security_audit_run:
            if not args.repo:
                parser.error("--security-audit-run requires --repo")
            target, report = security_audit_target(args.repo, args.security_audit_run.resolve())
        else:
            if None in (args.report, args.service, args.scan_type, args.engagement_id, args.product_name, args.engagement_name):
                parser.error("--report, --service, --scan-type, --engagement-id, --product-name and --engagement-name are required without --security-audit-run")
            target = {"service": args.service, "scan_type": args.scan_type, "engagement": args.engagement_id, "product": args.product_name, "engagement_name": args.engagement_name}
            report = args.report
        check_target(target, report)
        print(f"CHECK: service={target['service']} engagement={target['engagement']} scan={target['scan_type']} report={report}")
        if args.check:
            print("INFO: dry-run, no network request or token read")
            return 0
        lan_source()
        print(submit(target, report, read_token(sys.stdin), args.first_import))
        return 0
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        print(f"REJECTED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
