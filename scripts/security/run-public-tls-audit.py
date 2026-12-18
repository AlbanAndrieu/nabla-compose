#!/usr/bin/env python3
"""Bounded testssl.sh evidence projection; never publish raw TLS scan output."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

# Reviewed HTTPS frontends only; no scans against shared provider IP ranges.
TARGETS = (
    "www.albanandrieu.com:443",
    "www.bababou.com:443",
    "truenas.albandrieu.com:443",
    "famp-albandrieu.albandrieu.com:443",
    "fastapi-sample.fastapicloud.dev:443",
)
IDENTIFIER = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
# testssl qualifies per-certificate rows on multi-certificate hosts, e.g.
# "cert_keySize <hostCert#1>" or "intermediate_cert <#2> <hostCert#1>".
CERT_QUALIFIER = re.compile(r" ?<(?:hostCert)?#[1-9][0-9]?>")
LEVELS = {"OK", "INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL", "WARN", "FATAL"}

ATTRIBUTION = runpy.run_path(str(Path(__file__).with_name("scan_attribution.py")))
STANDARDS = runpy.run_path(str(Path(__file__).with_name("crypto_standards.py")))


def project_report(raw: Path) -> list[dict[str, str]]:
    if not raw.is_file() or raw.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("missing or oversized TLS evidence")
    source = json.loads(raw.read_text(encoding="utf-8"))
    if not isinstance(source, list) or not source:
        raise ValueError("empty or unexpected TLS report")
    findings = []
    for row in source:
        if not isinstance(row, dict):
            raise ValueError("invalid TLS report row")
        code = row.get("id")
        if isinstance(code, str):
            code = CERT_QUALIFIER.sub("", code)
        severity = row.get("severity")
        if not (isinstance(code, str) and IDENTIFIER.fullmatch(code)
                and isinstance(severity, str) and severity.upper() in LEVELS):
            raise ValueError("unexpected TLS report metadata")
        findings.append({"id": code, "severity": severity.upper()})
    return findings


LEGACY_PROTOCOL_IDS = {"sslv2", "sslv3", "tls1", "tls1_1"}


def legacy_protocol_policy(findings: list[dict[str, str]]) -> str:
    """Conservative triage of testssl protocol checks; never claim certification.

    testssl's severity is not a negotiated cipher or a PQC attestation.
    Missing/ambiguous checks cannot establish that legacy protocols are absent.
    """
    observed: dict[str, set[str]] = {}
    for row in findings:
        code = row["id"].lower()
        if code in LEGACY_PROTOCOL_IDS:
            observed.setdefault(code, set()).add(row["severity"])
    if any(levels & {"LOW", "MEDIUM", "HIGH", "CRITICAL"} for levels in observed.values()):
        return "REVIEW_LEGACY_PROTOCOL"
    if set(observed) == LEGACY_PROTOCOL_IDS and all(levels == {"OK"} for levels in observed.values()):
        return "NO_LEGACY_PROTOCOL_INDICATED"
    return "UNKNOWN"


def audit(scanner: Path, *, deep_ciphers: bool = False) -> dict:
    results = []
    with tempfile.TemporaryDirectory(prefix="ctem-tls-") as folder:
        for index, target in enumerate(TARGETS):
            raw = Path(folder) / f"report-{index}.json"
            result = {"target": target, "status": "INCOMPLETE", "findings": [], "error": None}
            try:
                process = subprocess.run(
                    ["bash", str(scanner), "--warnings", "batch", "--color", "0",
                     *ATTRIBUTION["scan_testssl_args"](),
                     "-p", "-s", "-P", "-S", "-f", "-h",
                     *(["-E"] if deep_ciphers else []), "--jsonfile", str(raw), target],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    check=False, timeout=600 if deep_ciphers else 180,
                )
                # testssl exits 1+n for n ambiguous results (several edge IPs, an Access
                # 302 on header checks) with a complete report; 50+ are scoring or errors.
                if 0 <= process.returncode < 50:
                    result["findings"] = project_report(raw)
                    # Rated from the raw text here, which is dropped from the upload.
                    result["crypto_policy"] = STANDARDS["rate_testssl"](
                        json.loads(raw.read_text(encoding="utf-8")))
                    result["ambiguities"] = process.returncode
                    if not any(row["severity"] == "FATAL" for row in result["findings"]):
                        result["status"] = "OBSERVED_NOT_CERTIFIED"
            except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
                result["error"] = type(exc).__name__
            result["legacy_protocol_policy"] = (
                legacy_protocol_policy(result["findings"])
                if result["status"] == "OBSERVED_NOT_CERTIFIED" else "UNKNOWN"
            )
            results.append(result)
    incomplete = any(row["status"] == "INCOMPLETE" for row in results)
    return {"vantage": "external-runner-required",
            "result": "INCOMPLETE" if incomplete else "OBSERVED_NOT_CERTIFIED",
            "cipher_enumeration_requested": deep_ciphers,
            "results": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scanner", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--deep-ciphers", action="store_true",
                        help="enumerate suites per protocol on the same approved targets")
    args = parser.parse_args()
    scanner = args.scanner.resolve()
    if not scanner.is_file():
        parser.error("testssl.sh missing")
    report = audit(scanner, deep_ciphers=args.deep_ciphers)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"tls_targets={len(report['results'])} result={report['result']}")
    return 3 if report["result"] == "INCOMPLETE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
