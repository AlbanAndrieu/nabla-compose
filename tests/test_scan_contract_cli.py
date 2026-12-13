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


if __name__ == "__main__":
    unittest.main()
