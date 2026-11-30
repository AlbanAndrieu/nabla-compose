"""Offline contract: security-audit skill findings exported to DefectDojo Generic Findings."""
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALIDATE = runpy.run_path(str(ROOT / "scripts/security/validate-defectdojo-report.py"))["validate"]
EXPORT = runpy.run_path(str(ROOT / "scripts/security/export-security-audit-findings.py"))["export"]
SERVICE = "fastapi-sample-security-audit"


def trace(file="nabla/api/routes.py", line=42):
    return [{"kind": "sink", "file": file, "line": line, "scope": "handler", "description": "sink"}]


def confirmed(fingerprint="auth/missing-check", severity="high"):
    return {
        "verdict": "confirmed", "fingerprint": fingerprint, "title": "Diagnostics key bypass",
        "description": "Route skips the key check.", "root_cause": "Missing dependency.",
        "intended_behavior": "Require the key.", "trace": trace(), "evidence": [],
        "conditions": [], "confidence": "high",
        "execution": {"attacker_perspective": "anonymous", "payloads": ["curl secret-payload"],
                      "instructions": ["send it"], "observed_result": "200"},
        "remediation": {"strategy": "Add the dependency.", "code_changes": [{"file_name": "x", "patch": "PATCH-BODY"}]},
        "severity": {"likelihood": {"score": "high", "reason": "r"}, "impact": {"score": "high", "reason": "r"},
                     "overall_severity": severity},
    }


def check(report):
    VALIDATE(SERVICE, "Generic Findings Import", json.dumps(report).encode())


class SecurityAuditImportTests(unittest.TestCase):
    def test_exporter_output_passes_and_drops_rejected_and_payloads(self):
        needs = {"verdict": "needs_validation", "fingerprint": "ssrf/probe", "title": "Probe SSRF",
                 "description": "Maybe.", "claimed_root_cause": "Unvalidated URL from 10.0.0.5.",
                 "trace": trace("nabla/api/probe.py", 7), "evidence": [], "blockers": [], "validation_plan": []}
        rejected = {**needs, "verdict": "rejected", "fingerprint": "nope", "reason": "not reachable"}
        report = EXPORT("fastapi-sample", [confirmed(), needs, rejected])
        check(report)
        rows = report["findings"]
        self.assertEqual([r["severity"] for r in rows], ["High", "Info"])
        self.assertTrue(rows[1]["title"].startswith("[needs validation] "))
        text = json.dumps(report)
        for leaked in ("secret-payload", "PATCH-BODY", "10.0.0.5"):
            self.assertNotIn(leaked, text)
        # The same fingerprint keeps its DefectDojo identity across runs (reimport deduplication).
        self.assertEqual(EXPORT("fastapi-sample", [confirmed()])["findings"][0]["unique_id_from_tool"],
                         rows[0]["unique_id_from_tool"])

    def test_rejects_tampered_rows(self):
        good = EXPORT("fastapi-sample", [confirmed()])
        tampered = [
            {"verified": True}, {"severity": "Urgent"}, {"line": 0}, {"file_path": "../etc/passwd"},
            {"unique_id_from_tool": "workstation-abc"}, {"description": "reach 192.168.1.1"},
            {"title": "[needs validation] x", "severity": "High"}, {"extra": "field"},
        ]
        for change in tampered:
            row = {**good["findings"][0], **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                check({**good, "findings": [row]})
        with self.assertRaises(ValueError):
            check({**good, "name": "Nabla security-audit nabla-compose"})
        with self.assertRaises(ValueError):
            check({**good, "findings": good["findings"] * 2})

    def test_other_producers_cannot_use_the_contract(self):
        good = EXPORT("fastapi-sample", [confirmed()])
        with self.assertRaises(ValueError):
            VALIDATE("fastapi-sample", "Generic Findings Import", json.dumps(good).encode())


if __name__ == "__main__":
    unittest.main()
