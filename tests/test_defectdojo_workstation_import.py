"""Contrat hors ligne de l'import DefectDojo depuis la workstation (tous dépôts)."""

import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/import-defectdojo-workstation.py"
TOKEN = "a" * 40


def needs_validation(fingerprint="auth/maybe"):
    return {
        "verdict": "needs_validation",
        "fingerprint": fingerprint,
        "title": "Maybe bypass",
        "description": "Maybe.",
        "claimed_root_cause": "Unchecked.",
        "trace": [{"kind": "sink", "file": "app/api/route.ts", "line": 3, "scope": "handler", "description": "sink"}],
        "evidence": [],
        "blockers": [],
        "validation_plan": [],
    }


class WorkstationImportTests(unittest.TestCase):
    def setUp(self):
        self.mod = runpy.run_path(str(SCRIPT))
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name) / "run-1"
        self.run.mkdir(mode=0o700)
        findings = self.run / "findings.json"
        findings.write_text(json.dumps([needs_validation()]))
        findings.chmod(0o600)

    def tearDown(self):
        self.tmp.cleanup()

    def main(self, *args, stdin=None):
        with mock.patch("sys.stdin", stdin or io.StringIO("")):
            return self.mod["main"](list(args))

    def test_security_audit_check_exports_privately_without_network(self):
        with mock.patch("subprocess.run", side_effect=AssertionError("no network in --check")):
            code = self.main("--check", "--security-audit-run", str(self.run), "--repo", "nabla-site-alban")
        self.assertEqual(code, 0)
        report = self.run / "defectdojo-generic-findings.json"
        self.assertEqual(os.stat(report).st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(report.read_text())["name"], "Nabla security-audit nabla-site-alban")

    def test_shared_report_or_unknown_repo_is_refused(self):
        (self.run / "findings.json").chmod(0o644)
        self.assertEqual(self.main("--check", "--security-audit-run", str(self.run), "--repo", "nabla-site-alban"), 1)
        (self.run / "findings.json").chmod(0o600)
        self.assertEqual(self.main("--check", "--security-audit-run", str(self.run), "--repo", "unknown-repo"), 1)

    def test_apply_keeps_the_token_out_of_argv_and_writes_one_receipt(self):
        calls = []

        def fake_curl(command, **kwargs):
            calls.append((command, kwargs))
            Path(command[command.index("--output") + 1]).write_text('{"test_id": 42}')
            return mock.Mock(returncode=0, stdout="201")

        with mock.patch("subprocess.run", side_effect=fake_curl), mock.patch.dict(self.mod["main"].__globals__, {"lan_source": lambda: None}):
            args = ("--apply", "--security-audit-run", str(self.run), "--repo", "nabla-site-alban")
            self.assertEqual(self.main(*args, stdin=io.StringIO(TOKEN + "\n")), 0)
            # Un second envoi du même rapport est bloqué par le reçu.
            self.assertEqual(self.main(*args, stdin=io.StringIO(TOKEN)), 1)
        self.assertEqual(len(calls), 1)
        command, kwargs = calls[0]
        self.assertNotIn(TOKEN, " ".join(command))
        self.assertIn(TOKEN, kwargs["input"])
        for field in (
            "engagement=8",
            "auto_create_context=false",
            "close_old_findings=false",
            "verified=false",
            "test_title=nabla-nabla-site-alban-security-audit-Generic Findings Import",
        ):
            self.assertIn(field, command)
        receipt = self.run / "defectdojo-generic-findings.import-response.json"
        self.assertEqual(os.stat(receipt).st_mode & 0o777, 0o600)

    def test_first_import_uses_import_scan(self):
        urls = []

        def fake_curl(command, **kwargs):
            urls.append(next(arg for arg in command if arg.startswith("https://")))
            Path(command[command.index("--output") + 1]).write_text('{"test_id": 7}')
            return mock.Mock(returncode=0, stdout="201")

        with (
            mock.patch("subprocess.run", side_effect=fake_curl),
            mock.patch.dict(self.mod["main"].__globals__, {"lan_source": lambda: None}),
        ):
            args = ("--apply", "--first-import", "--security-audit-run", str(self.run), "--repo", "nabla-site-alban")
            self.assertEqual(self.main(*args, stdin=io.StringIO(TOKEN)), 0)
        self.assertTrue(urls[0].endswith("/api/v2/import-scan/"))

    def test_failed_upload_leaves_no_receipt(self):
        def fake_curl(command, **kwargs):
            Path(command[command.index("--output") + 1]).write_text('{"detail": "bad"}')
            return mock.Mock(returncode=0, stdout="400")

        with mock.patch("subprocess.run", side_effect=fake_curl), mock.patch.dict(self.mod["main"].__globals__, {"lan_source": lambda: None}):
            code = self.main("--apply", "--security-audit-run", str(self.run), "--repo", "nabla-site-alban", stdin=io.StringIO(TOKEN))
        self.assertEqual(code, 1)
        self.assertFalse((self.run / "defectdojo-generic-findings.import-response.json").exists())

    def test_token_must_be_piped(self):
        tty = mock.Mock(isatty=lambda: True)
        with self.assertRaises(RuntimeError):
            self.mod["read_token"](tty)
        with self.assertRaises(RuntimeError):
            self.mod["read_token"](io.StringIO("short"))


if __name__ == "__main__":
    unittest.main()
