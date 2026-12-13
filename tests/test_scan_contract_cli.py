"""Exercise the common CLI against the existing contracts, entirely offline."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/scan-contract.py"
CLI = runpy.run_path(str(SCRIPT))


class ScanContractCli(unittest.TestCase):
    def test_http_canonical_vectors(self):
        fixture = ROOT / "tests/fixtures/security/http-preflight-v1.json"
        cases = json.loads(fixture.read_text())["cases"]
        with tempfile.TemporaryDirectory() as directory:
            headers = Path(directory) / "headers"
            for row in cases:
                with self.subTest(case=row["id"]):
                    headers.write_bytes(row["raw"].encode("utf-8"))
                    self.assertEqual(
                        CLI["http_preflight"](row["status"], headers, row["mode"]),
                        row["expected"],
                    )

    def test_cli_failure_is_bounded_and_redacted(self):
        with tempfile.TemporaryDirectory() as directory:
            headers = Path(directory) / "headers"
            headers.write_bytes(b"HTTP/2 402\r\nX-Private: synthetic\r\n\r\n")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "http-preflight", "402",
                 str(headers), "--mode", "exact200"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout.strip(), "QUOTA_BLOCKED")
            self.assertNotIn("synthetic", result.stdout + result.stderr)

    def test_missing_schema_never_becomes_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report.sarif"
            report.write_text('{"version":"2.1.0","runs":[]}')
            report.chmod(0o600)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "sarif-validate", str(report),
                 "--schema", str(Path(directory) / "missing"), "--tool", "ZAP"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout.strip(), "EVIDENCE_REJECTED")

    def test_import_check_denies_unregistered_service(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report.json"
            report.write_text("{}")
            report.chmod(0o600)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "import-check", str(report),
                 "--service", "unregistered", "--scan-type", "SARIF"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout.strip(), "EVIDENCE_REJECTED")

    def test_zap_project_shared_profile(self):
        collector = runpy.run_path(str(ROOT / "scripts/security/pull-site-alban-security-report.py"))
        for service, host in (
            ("nabla-site-alban", "www.albanandrieu.com"),
            ("nabla-site-bababou", "www.bababou.com"),
        ):
            with self.subTest(service=service), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "raw.json"
                target = Path(directory) / "safe.json"
                report = {"site": [{"@name": f"https://{host}", "alerts": [
                    {"pluginid": "10035", "riskcode": "3", "alert": "PRIVATE",
                     "instances": [{"uri": "PRIVATE"}]},
                    {"pluginid": "10035", "riskcode": "3"},
                    {"pluginid": "10055", "riskcode": "2"},
                ]}]}
                source.write_text(json.dumps(report))
                source.chmod(0o600)
                CLI["zap_project"](source, target, service)
                data = target.read_bytes()
                self.assertNotIn(b"PRIVATE", data)
                self.assertNotIn(b"10055", data)
                self.assertEqual(len(json.loads(data)["site"][0]["alerts"]), 1)
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
                xml = collector["filter_findings"]("zap", data, {host})
                self.assertIn(b"OWASPZAPReport", xml)
                self.assertIn(b"10035", xml)
                with self.assertRaises((ValueError, OSError)):
                    CLI["zap_project"](source, target, service)

    def test_zap_project_refuses_wrong_scope_and_malformed_scan(self):
        profile = runpy.run_path(str(ROOT / "scripts/security/zap_report_contract.py"))
        for sites in ([], [{"@name": "https://other.invalid", "alerts": []}],
                      [{"@name": "https://www.bababou.com", "alerts": None}],
                      [{"@name": "https://www.bababou.com", "alerts": [{}]}]):
            with self.subTest(sites=sites), self.assertRaises(ValueError):
                profile["project"]({"site": sites}, {"www.bababou.com"})
        with self.assertRaises(ValueError):
            profile["decode_report"](b'{"site":[],"site":[]}')
        valid = {"site": [{"@name": "https://www.bababou.com", "alerts": []}]}
        profile["validate_minimized"](valid, {"www.bababou.com"})
        valid["site"][0]["raw"] = "PRIVATE"
        with self.assertRaises(ValueError):
            profile["validate_minimized"](valid, {"www.bababou.com"})


if __name__ == "__main__":
    unittest.main()
