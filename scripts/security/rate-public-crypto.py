#!/usr/bin/env python3
"""Merge the testssl.sh and pqcscan evidence into one crypto policy verdict.

Prints a Markdown table (target, check, severity) for the job summary and exits
1 when a CRITICAL check fails: what the baseline rejects (legacy TLS, 64-bit
ciphers, SHA-1/MD5 certificate signatures, RSA below 2048 bits). The ANSSI
notice of 2026-12-18 (hybrid ML-KEM, curves >= 384 bits, RSA >= 3072 bits) is
HIGH or MEDIUM: reported, not blocking.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import runpy

STANDARDS = runpy.run_path(str(Path(__file__).with_name("crypto_standards.py")))
SEVERITIES = STANDARDS["SEVERITIES"]


def merge(tls: dict, pqc: dict | None) -> list[dict]:
    hybrid = {row["target"]: row.get("anssi") for row in (pqc or {}).get("results", [])
              if row.get("status") == "OBSERVED_NOT_CERTIFIED"}
    rows = []
    for result in tls.get("results", []):
        target = result["target"]
        for check in result.get("crypto_policy", []):
            # testssl cannot probe ML-KEM groups: a hybrid seen by pqcscan satisfies the rule.
            if check["id"] == "tls-group-below-anssi" and hybrid.get(target, "missing") != "missing":
                continue
            rows.append({"target": target, **check})
        if hybrid.get(target) == "missing":
            rows.append({"target": target, "id": "tls-no-pqc-kex", "severity": "HIGH"})
        elif hybrid.get(target) == "pq-transitional":
            rows.append({"target": target, "id": "tls-pqc-transitional", "severity": "INFO"})
    return sorted(rows, key=lambda r: (SEVERITIES.index(r["severity"]), r["target"], r["id"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tls", required=True, type=Path)
    parser.add_argument("--pqc", type=Path)
    args = parser.parse_args()
    tls = json.loads(args.tls.read_text(encoding="utf-8"))
    pqc = json.loads(args.pqc.read_text(encoding="utf-8")) if args.pqc and args.pqc.is_file() else None
    rows = merge(tls, pqc)
    counts = {level: sum(r["severity"] == level for r in rows) for level in SEVERITIES}
    print("## Crypto policy (baseline and ANSSI 2026-12 notice)\n")
    print(" · ".join(f"{n} {level}" for level, n in counts.items() if n) or "No finding.")
    if pqc is None:
        print("\npqcscan evidence missing: post-quantum checks NOT_RUN.")
    if rows:
        print("\n| Target | Check | Severity |\n| --- | --- | --- |")
        print("\n".join(f"| {r['target']} | {r['id']} | {r['severity']} |" for r in rows))
    print("\nChecks are explained in docs/runbooks/ctem-external-exposure.md.")
    return 1 if counts["CRITICAL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
