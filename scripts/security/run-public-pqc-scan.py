#!/usr/bin/env python3
"""Bounded post-quantum TLS evidence; never infer compliance or leak raw reports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ATTRIBUTION = runpy.run_path(str(HERE / "scan_attribution.py"))
TARGETS = runpy.run_path(str(HERE / "run-public-tls-audit.py"))["TARGETS"]
CONTRACT = runpy.run_path(str(HERE / "pqc_tls_contract.py"))
IO = runpy.run_path(str(HERE / "scan_evidence_io.py"))
MAX_REPORT = 8 * 1024 * 1024


def project(raw: dict) -> list[dict]:
    return CONTRACT["project"](raw, TARGETS)


def scan(scanner: Path) -> dict:
    ref = ATTRIBUTION["scan_run_ref"]("pqcscan-tls")
    report = {"scan_run_ref": ref, "status": "INCOMPLETE", "results": []}
    try:
        with tempfile.TemporaryDirectory(prefix="ctem-pqc-") as folder:
            targets, output = Path(folder, "targets.txt"), Path(folder, "pqcscan.json")
            targets.write_text("\n".join(TARGETS) + "\n", encoding="utf-8")
            done = subprocess.run([str(scanner), "tls-scan", "-T", str(targets), "-o", str(output)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=300, check=False, umask=0o077)
            if done.returncode != 0:
                return report
            report["results"] = project(IO["read_private_json"](output, MAX_REPORT))
        candidate = {**report, "status": "OBSERVED_NOT_CERTIFIED"}
        CONTRACT["validate_complete"](candidate, TARGETS, ref)
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
        return report
    return candidate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scanner", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = scan(args.scanner.resolve())
        IO["write_private_bytes"](args.output, (json.dumps(report, indent=2) + "\n").encode(), MAX_REPORT)
    except (OSError, ValueError):
        print("PQC_EVIDENCE_BLOCKED; no verified finding count")
        return 3
    complete = report["status"] == "OBSERVED_NOT_CERTIFIED"
    without = sum(row.get("severity") == "high" for row in report["results"]) if complete else "unknown"
    print(f"pqc_targets={len(report['results'])} without_pqc_kex={without} status={report['status']}")
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
