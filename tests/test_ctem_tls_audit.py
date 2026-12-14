"""Offline TLS evidence privacy and failure semantics."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "ctem_tls", ROOT / "scripts/security/run-public-tls-audit.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CtemTlsAuditTest(unittest.TestCase):
    def test_projection_never_emits_raw_finding(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "raw.json"
            path.write_text(json.dumps([{"id": "TLS1_2", "severity": "OK",
                                         "finding": "private certificate detail"}]))
            self.assertEqual(MODULE.project_report(path),
                             [{"id": "TLS1_2", "severity": "OK"}])

    def test_empty_and_invalid_reports_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "raw.json"
            for content in ("[]", "{}", '[{"id":"../secret","severity":"HIGH"}]'):
                path.write_text(content)
                with self.assertRaises(ValueError):
                    MODULE.project_report(path)

    def test_multi_certificate_qualifiers_are_projected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "raw.json"
            path.write_text(json.dumps([
                {"id": "cert_keySize <hostCert#1>", "severity": "INFO", "finding": "secret"},
                {"id": "cert_trust <hostCert#2>_wildcard", "severity": "OK"},
                {"id": "intermediate_cert_chain <#2> <hostCert#1>", "severity": "OK"},
            ]))
            self.assertEqual(MODULE.project_report(path), [
                {"id": "cert_keySize", "severity": "INFO"},
                {"id": "cert_trust_wildcard", "severity": "OK"},
                {"id": "intermediate_cert_chain", "severity": "OK"},
            ])
            for bad in ("cert <hostCert#x>", "cert <script>", "cert <hostCert#1> ../x"):
                path.write_text(json.dumps([{"id": bad, "severity": "OK"}]))
                with self.assertRaises(ValueError):
                    MODULE.project_report(path)

    def test_every_target_is_reported(self):
        def fake_scan(command, **_kwargs):
            Path(command[command.index("--jsonfile") + 1]).write_text(
                json.dumps([{"id": "TLS1_3", "severity": "OK"}]))
            return type("Exit", (), {"returncode": 0})()

        with patch.dict(os.environ, {"GITHUB_RUN_ID": "12345"}):
            with patch.object(MODULE.subprocess, "run", side_effect=fake_scan):
                report = MODULE.audit(Path("testssl.sh"))
        self.assertEqual([row["target"] for row in report["results"]], list(MODULE.TARGETS))
        self.assertEqual(report["result"], "OBSERVED_NOT_CERTIFIED")

    def test_ambiguous_exit_keeps_the_report_but_errors_do_not(self):
        # testssl EXIT STATUS: 1+n ambiguous results still write a full report.
        for code, expected in ((2, "OBSERVED_NOT_CERTIFIED"), (49, "OBSERVED_NOT_CERTIFIED"),
                               (50, "INCOMPLETE"), (246, "INCOMPLETE"), (-9, "INCOMPLETE")):
            def fake_scan(command, code=code, **_kwargs):
                Path(command[command.index("--jsonfile") + 1]).write_text(
                    json.dumps([{"id": "TLS1_3", "severity": "OK"}]))
                return type("Exit", (), {"returncode": code})()

            with self.subTest(code=code), patch.dict(os.environ, {"GITHUB_RUN_ID": "12345"}):
                with patch.object(MODULE.subprocess, "run", side_effect=fake_scan):
                    report = MODULE.audit(Path("testssl.sh"))
                self.assertEqual({row["status"] for row in report["results"]}, {expected})

    def test_legacy_protocol_policy_is_not_a_pqc_verdict(self):
        rows = [{"id": name, "severity": "OK"} for name in MODULE.LEGACY_PROTOCOL_IDS]
        self.assertEqual(MODULE.legacy_protocol_policy(rows), "NO_LEGACY_PROTOCOL_INDICATED")
        self.assertEqual(MODULE.legacy_protocol_policy(rows[:-1]), "UNKNOWN")
        self.assertEqual(MODULE.legacy_protocol_policy(rows + [{"id": "TLS1", "severity": "HIGH"}]),
                         "REVIEW_LEGACY_PROTOCOL")
        self.assertEqual(MODULE.legacy_protocol_policy([{"id": "TLS1", "severity": "WARN"}]),
                         "UNKNOWN")

    def test_testssl_http_probes_identify_the_scan_run(self):
        calls = []

        def fake_scan(command, **_kwargs):
            calls.append(command)
            return type("Exit", (), {"returncode": 1})()

        with patch.dict(os.environ, {"GITHUB_RUN_ID": "12345"}):
            with patch.object(MODULE.subprocess, "run", side_effect=fake_scan):
                report = MODULE.audit(Path("testssl.sh"))
        self.assertEqual(report["result"], "INCOMPLETE")
        self.assertEqual(len(calls), len(MODULE.TARGETS))
        for command in calls:
            self.assertIn("-h", command)
            self.assertIn("--reqheader", command)
            self.assertIn("X-Nabla-Scan: nabla-compose/testssl/12345", command)
            self.assertIn("--user-agent", command)
            self.assertIn("Nabla-Security-Scan/1.0 (nabla-compose; testssl)", command)
        self.assertNotIn("X-Nabla-Scan", json.dumps(report))

    def test_deep_ciphers_keeps_scope_and_timeout(self):
        calls = []

        def fake_scan(command, **kwargs):
            calls.append((command, kwargs))
            Path(command[command.index("--jsonfile") + 1]).write_text(
                json.dumps([{"id": "TLS1_3", "severity": "OK"}]))
            return type("Exit", (), {"returncode": 0})()

        # L'attribution exige GITHUB_RUN_ID : sans lui, aucun scan ne part hors CI.
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "12345"}):
            with patch.object(MODULE.subprocess, "run", side_effect=fake_scan):
                report = MODULE.audit(Path("testssl.sh"), deep_ciphers=True)
        self.assertTrue(report["cipher_enumeration_requested"])
        self.assertEqual([command[-1] for command, _ in calls], list(MODULE.TARGETS))
        self.assertTrue(all("-E" in command and kw["timeout"] == 600
                            for command, kw in calls))

    def test_timeout_is_not_zero_findings(self):
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "12345"}):
            with patch.object(MODULE.subprocess, "run",
                              side_effect=MODULE.subprocess.TimeoutExpired("testssl", 1)):
                report = MODULE.audit(Path("testssl.sh"))
            self.assertEqual(report["result"], "INCOMPLETE")
            self.assertTrue(all(row["status"] == "INCOMPLETE"
                                for row in report["results"]))


if __name__ == "__main__":
    unittest.main()
