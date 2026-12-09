"""Offline security-scanner attribution contracts; no network or private assets."""
from __future__ import annotations

from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(ROOT / "scripts/security/scan_attribution.py"))


class ScanAttributionTest(unittest.TestCase):
    def test_identical_run_format_across_http_tools(self):
        env = {"GITHUB_RUN_ID": "48169337873"}
        headers = MODULE["http_scan_headers"]("nuclei", env)
        self.assertEqual(headers, {
            "User-Agent": "Nabla-Security-Scan/1.0 (nabla-compose; nuclei)",
            "X-Nabla-Scan": "nabla-compose/nuclei/48169337873",
        })
        for tool in ("httpx", "testssl", "head", "zap"):
            fields = MODULE["http_scan_headers"](tool, env)
            self.assertEqual(fields["X-Nabla-Scan"],
                             f"nabla-compose/{tool}/48169337873")

    def test_rejects_header_injection_and_untracked_runs(self):
        for run in ("", "evil\r\nX-Injected: yes", "../admin", " abc", "x" * 100):
            with self.subTest(run=repr(run)):
                with self.assertRaises(ValueError):
                    MODULE["http_scan_headers"]("nuclei", {"GITHUB_RUN_ID": run})
        with self.assertRaises(ValueError):
            MODULE["http_scan_headers"]("nuclei", {})
        with self.assertRaises(ValueError):
            MODULE["http_scan_headers"]("arbitrary", {"GITHUB_RUN_ID": "123"})
        self.assertEqual(
            MODULE["scan_run_ref"]("testssl", {"NABLA_SCAN_RUN_ID": "manual-CHG123"}),
            "nabla-compose/testssl/manual-CHG123",
        )

    def test_httpx_future_adapter_and_testssl_http_only_flags(self):
        env = {"GITHUB_RUN_ID": "12345"}
        self.assertEqual(MODULE["scan_httpx_args"](env), [
            "-H", "User-Agent: Nabla-Security-Scan/1.0 (nabla-compose; httpx)",
            "-H", "X-Nabla-Scan: nabla-compose/httpx/12345",
        ])
        self.assertEqual(MODULE["scan_testssl_args"](env), [
            "--user-agent", "Nabla-Security-Scan/1.0 (nabla-compose; testssl)",
            "--reqheader", "X-Nabla-Scan: nabla-compose/testssl/12345",
        ])
        self.assertEqual(MODULE["scan_run_ref"]("ssh-audit", env),
                         "nabla-compose/ssh-audit/12345")
        with self.assertRaises(ValueError):
            MODULE["http_scan_headers"]("ssh-audit", env)
        for scanner in ("nmap", "amass", "checkdmarc", "prowler", "opengrep", "trivy"):
            self.assertEqual(MODULE["scan_run_ref"](scanner, env),
                             f"nabla-compose/{scanner}/12345")
            with self.assertRaises(ValueError):
                MODULE["http_scan_headers"](scanner, env)

    def test_actual_compose_nuclei_workflow_uses_same_identity(self):
        source = (ROOT / ".github/workflows/external-attack-surface.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn('X-Nabla-Scan: nabla-compose/nuclei/${GITHUB_RUN_ID}', source)
        self.assertIn('User-Agent: Nabla-Security-Scan/1.0 (nabla-compose; nuclei)', source)
        self.assertIn("-rl 20 -c 10 -timeout 5 -retries 0", source)


if __name__ == "__main__":
    unittest.main()
