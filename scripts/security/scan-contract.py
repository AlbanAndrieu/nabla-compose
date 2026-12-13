#!/usr/bin/env python3
"""Offline entrypoint for existing H13 validation contracts; no scans or imports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
VERSION = "1.1.0"


def http_preflight(status: str, headers: Path, mode: str) -> str:
    contract = runpy.run_path(str(HERE / "nuclei-preflight.py"))
    try:
        raw = contract["read_headers"](headers)
    except (OSError, ValueError):
        return "INVALID_INPUT"
    return contract["classify_preflight"](status, raw, mode)


def validate_sarif(report: Path, schema: Path, tool: str) -> None:
    contract = runpy.run_path(str(HERE / "sast-sarif.py"))
    data = contract["strict_json"](contract["private_read"](report, contract["MAX_REPORT"]))
    validator = contract["oasis_validator"](schema)
    if not validator.is_valid(data) or data.get("version") != "2.1.0":
        raise ValueError("invalid OASIS SARIF")
    runs = data.get("runs")
    if not isinstance(runs, list) or not runs:
        raise ValueError("missing runs")
    for run in runs:
        if run["tool"]["driver"]["name"] != tool:
            raise ValueError("unexpected tool")
        if not isinstance(run.get("results"), list):
            raise ValueError("missing results")
        invocations = run.get("invocations")
        if invocations is not None and (
            not invocations
            or any(item.get("executionSuccessful") is not True for item in invocations)
        ):
            raise ValueError("incomplete invocation")


def import_check(report: Path, service: str, scan_type: str) -> None:
    policy = runpy.run_path(str(HERE / "validate-defectdojo-report.py"))
    private = runpy.run_path(str(HERE / "sast-sarif.py"))
    data = private["private_read"](report, private["MAX_REPORT"])
    policy["validate"](service, scan_type, data)


def zap_project(report: Path, output: Path, service: str) -> None:
    profile = runpy.run_path(str(HERE / "zap_report_contract.py"))
    policy = runpy.run_path(str(HERE / "validate-defectdojo-report.py"))
    private = runpy.run_path(str(HERE / "sast-sarif.py"))
    allowed = json.loads(policy["POLICY"].read_text(encoding="utf-8"))
    entry = allowed["producers"].get(service, {})
    if not allowed.get("defaultDeny") or "ZAP Scan" not in entry.get("allow", []):
        raise ValueError("unapproved ZAP producer")
    hosts = set(entry["hosts"])
    raw = private["private_read"](report, profile["MAX_RAW_BYTES"])
    safe = profile["project"](profile["decode_report"](raw), hosts)
    profile["validate_minimized"](safe, hosts)
    payload = (json.dumps(safe, separators=(",", ":")) + "\n").encode()
    private["private_directory"](output.parent)
    private["private_io"].write_private_bytes(output, payload, profile["MAX_SAFE_BYTES"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    http = commands.add_parser("http-preflight")
    http.add_argument("status")
    http.add_argument("headers", type=Path)
    http.add_argument("--mode", choices=("exact200", "2xx", "preview"), required=True)
    sarif = commands.add_parser("sarif-validate")
    sarif.add_argument("report", type=Path)
    sarif.add_argument("--schema", type=Path, required=True)
    sarif.add_argument("--tool", required=True)
    check = commands.add_parser("import-check")
    check.add_argument("report", type=Path)
    check.add_argument("--service", required=True)
    check.add_argument("--scan-type", required=True)
    zap = commands.add_parser("zap-project")
    zap.add_argument("report", type=Path)
    zap.add_argument("output", type=Path)
    zap.add_argument("--service", required=True)
    args = parser.parse_args()
    try:
        if args.command == "http-preflight":
            verdict = http_preflight(args.status, args.headers, args.mode)
            print(verdict)
            return 0 if verdict == "OK" else 1
        if args.command == "sarif-validate":
            validate_sarif(args.report, args.schema, args.tool)
        elif args.command == "import-check":
            import_check(args.report, args.service, args.scan_type)
        else:
            zap_project(args.report, args.output, args.service)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError):
        print("EVIDENCE_REJECTED")
        return 1
    print("SCHEMA_CHECK_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
