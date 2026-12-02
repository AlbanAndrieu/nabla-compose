#!/usr/bin/env python3
"""Turn a security-audit skill findings.json into DefectDojo Generic Findings.

Only `confirmed` (with their severity) and `needs_validation` (as Info, title
prefixed) are exported; `rejected` records stay in the private run directory.
Reproduction payloads and code patches are never exported: DefectDojo gets the
claim, its location and the remediation strategy, and the run directory keeps
the full evidence. The output matches validate-defectdojo-report.py's
`<repo>-security-audit` contract exactly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

SEVERITY = {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low", "informational": "Info"}
REDACT = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
REPO = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_DESCRIPTION = 4000


def unique_id(repo: str, fingerprint: str) -> str:
    return "security-audit-" + hashlib.sha256(f"{repo}|{fingerprint}".encode()).hexdigest()


def clean(text: str) -> str:
    return REDACT.sub("<redacted>", text)


def export(repo: str, records: list) -> dict:
    findings = []
    for record in records:
        verdict = record.get("verdict")
        if verdict == "confirmed":
            severity = SEVERITY[record["severity"]["overall_severity"]]
            title = record["title"]
            parts = [record["description"], "Root cause: " + record["root_cause"],
                     "Remediation: " + record["remediation"]["strategy"]]
        elif verdict == "needs_validation":
            severity = "Info"
            title = "[needs validation] " + record["title"]
            parts = [record["description"], "Claimed root cause: " + record["claimed_root_cause"]]
        else:
            continue
        location = record["trace"][-1]  # the sink, or the last known hop
        description = clean("\n\n".join(parts + [f"Audit fingerprint: {record['fingerprint']}"]))
        findings.append({
            "title": clean(title)[:300],
            "severity": severity,
            "description": description[:MAX_DESCRIPTION],
            "file_path": location["file"],
            "line": location["line"],
            "unique_id_from_tool": unique_id(repo, record["fingerprint"]),
            "active": True,
            "verified": False,
        })
    return {"name": f"Nabla security-audit {repo}", "type": "Security Audit Skill", "findings": findings}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("findings", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not REPO.fullmatch(args.repo):
        raise SystemExit("REJECTED: --repo must be a lowercase repository slug")
    records = json.loads(args.findings.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise SystemExit("REJECTED: findings.json must be an array")
    report = export(args.repo, records)
    if not report["findings"]:
        raise SystemExit("NOTHING: no confirmed or needs_validation record to import")
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.output.chmod(0o600)
    print(f"EXPORTED: {len(report['findings'])} finding(s) -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
