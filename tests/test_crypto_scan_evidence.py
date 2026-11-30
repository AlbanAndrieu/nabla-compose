"""Synthetic tests for the crypto receipt adapter."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "crypto_evidence", Path(__file__).resolve().parents[1] /
    "scripts/security/crypto-scan-evidence.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CryptoEvidenceTest(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(MODULE.shape("ssh-audit", {"kex": [{"name": "dummy"}]}),
                         "SSH_KEX_LIST_PRESENT")
        self.assertEqual(MODULE.shape("pqcscan-tls", [{"dummy": True}]),
                         "PQC_JSON_UNVALIDATED")
        self.assertEqual(MODULE.shape("cbomkit-theia", {"bomFormat": "CycloneDX",
                         "specVersion": "1.6", "components": []}), "CBOM_ENVELOPE_ONLY")
        for scanner in MODULE.SCANNERS:
            with self.assertRaises(ValueError):
                MODULE.shape(scanner, {})

    def test_stage_and_failed_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receipts = root / "receipts"
            receipts.mkdir(mode=0o700)
            raw = root / "ssh.json"
            raw.write_text(json.dumps({"kex": [{"name": "dummy-secret"}]}))
            raw.chmod(0o600)
            kwargs = dict(entity="component:default/example", revision="abc",
                          segment="lan-ssh", version="3.0",
                          observed_at=datetime.now(timezone.utc).isoformat())
            for exit_code, expected in [(0, "STAGED_NOT_VALIDATED"), (2, "INCOMPLETE")]:
                receipt = MODULE.stage("ssh-audit", raw, receipts, exit_code=exit_code, **kwargs)
                self.assertEqual(receipt["status"], expected)
                self.assertNotIn("dummy-secret", json.dumps(receipt))
                report = MODULE.summarize(receipts, datetime.now(timezone.utc))
                self.assertIsNone(report["findings"])
                self.assertEqual(report["controls"][0]["coverage"], expected)
                self.assertEqual(report["controls"][1]["coverage"], "NOT_RUN")
            raw.chmod(0o644)
            with self.assertRaises(ValueError):
                MODULE.read_private(raw)

    def test_failure_without_report_supersedes_success(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receipts = root / "receipts"
            receipts.mkdir(mode=0o700)
            raw = root / "ssh.json"
            raw.write_text(json.dumps({"kex": [{"name": "dummy"}]}))
            raw.chmod(0o600)
            kwargs = dict(entity="component:default/example", revision="abc",
                          segment="lan-ssh", version="3.0",
                          observed_at=datetime.now(timezone.utc).isoformat())
            MODULE.stage("ssh-audit", raw, receipts, exit_code=0, **kwargs)
            raw.unlink()
            result = MODULE.stage("ssh-audit", raw, receipts, exit_code=124, **kwargs)
            self.assertIsNone(result["sha256"])
            self.assertEqual(result["format_check"], "NO_REPORT")
            self.assertEqual(MODULE.summarize(receipts, datetime.now(timezone.utc))
                             ["controls"][0]["coverage"], "INCOMPLETE")

    def test_missing_is_not_run(self):
        with tempfile.TemporaryDirectory() as folder:
            report = MODULE.summarize(Path(folder) / "missing", datetime.now(timezone.utc))
            self.assertTrue(all(x["coverage"] == "NOT_RUN" for x in report["controls"]))


if __name__ == "__main__":
    unittest.main()
