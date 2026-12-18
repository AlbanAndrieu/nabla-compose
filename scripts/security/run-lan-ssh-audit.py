#!/usr/bin/env python3
"""Explicit single-target LAN SSH audit; no login, rate testing or WAN scan."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

EVIDENCE = runpy.run_path(str(Path(__file__).with_name("crypto-scan-evidence.py")))
ATTRIBUTION = runpy.run_path(str(Path(__file__).with_name("scan_attribution.py")))
STANDARDS = runpy.run_path(str(Path(__file__).with_name("crypto_standards.py")))
LAN = tuple(ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def command(scanner: Path, host: str, port: int) -> list[str]:
    address = ipaddress.IPv4Address(host)
    if not any(address in network for network in LAN) or not 1 <= port <= 65535:
        raise ValueError("outside approved LAN address class")
    return [str(scanner), "--json", "--skip-rate-test", "--timeout", "5",
            "--port", str(port), str(address)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    parser.add_argument("--scanner", type=Path)
    parser.add_argument("--target")
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--entity-ref")
    parser.add_argument("--catalog", type=Path, default=EVIDENCE["CATALOG"])
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    if args.check:
        print("LAN_SSH_AUDIT_CONTRACT_OK; operator-approved single RFC1918 target only")
        return 0
    if (os.environ.get("AGENT_EXECUTION_MODE") != "workstation"
            or os.environ.get("CTEM_LAN_SSH_APPROVED") != "YES"):
        parser.error("connected workstation mode and explicit target approval required")
    if not all((args.scanner, args.target, args.entity_ref, args.evidence_dir)):
        parser.error("scanner path, target, catalog entity and private evidence directory required")
    scanner = args.scanner.resolve(strict=True)
    if not scanner.is_file() or not os.access(scanner, os.X_OK):
        raise ValueError("scanner missing")
    cmd = command(scanner, args.target, args.port)
    catalog = EVIDENCE["load_catalog"](args.catalog)
    if args.entity_ref not in catalog["active_refs"]:
        raise ValueError("unbound catalog entity")
    EVIDENCE["private_dir"](args.evidence_dir)
    version = subprocess.run([str(scanner), "--version"], capture_output=True,
                             timeout=5, check=False)
    match = re.search(rb"\bv?(\d+\.\d+\.\d+(?:[-.][a-zA-Z0-9]+)*)\b", version.stdout + version.stderr)
    if version.returncode or not match:
        raise ValueError("unverified scanner version")
    stamp = datetime.now(timezone.utc).isoformat()
    # Persist bounded metadata only; temporary raw file removed automatically.
    with tempfile.TemporaryDirectory(prefix=".lan-ssh-", dir=args.evidence_dir) as folder:
        raw = Path(folder) / "raw.json"
        with raw.open("xb") as file:
            os.fchmod(file.fileno(), 0o600)
            try:
                run = subprocess.run(cmd, stdout=file, stderr=subprocess.DEVNULL,
                                     timeout=45, check=False)
                code = run.returncode if 0 <= run.returncode <= 255 else 125
            except subprocess.TimeoutExpired:
                code = 124
        if raw.stat().st_size > EVIDENCE["LIMIT"]:
            raw.unlink()
            code = 125
        standards = None
        if code in (0, 1, 2, 3) and raw.exists():
            # Rate against the cited standards before the raw report is deleted.
            try:
                rated = STANDARDS["rate_ssh"](json.loads(raw.read_text(encoding="utf-8")),
                                              STANDARDS["load_standards"]())
                standards = {"findings": rated["findings"], "unrated": len(rated["unrated"])}
            except (ValueError, json.JSONDecodeError):
                standards = None
        receipt = EVIDENCE["stage"](
            "ssh-audit", raw, args.evidence_dir, entity=args.entity_ref,
            revision=catalog["revision"], segment="lan-ssh",
            version=match.group(1).decode("ascii"), exit_code=code,
            observed_at=stamp, catalog=catalog)
    # SSH has no HTTP headers: keep a run reference alongside the receipt.
    # This is NOT a server-side sshd identity; join with source IP/time.
    run_ref = None
    if os.environ.get("GITHUB_RUN_ID") or os.environ.get("NABLA_SCAN_RUN_ID"):
        run_ref = ATTRIBUTION["scan_run_ref"]("ssh-audit")
    print(json.dumps({"status": receipt["status"], "scanner": "ssh-audit",
                      "policy": receipt["policy"], "scan_validated": False,
                      "scan_run_ref": run_ref, "observed_at": stamp,
                      "standards": standards}))
    return 3 if receipt["status"] == "INCOMPLETE" else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        raise SystemExit("LAN_SSH_AUDIT_REJECTED") from None
