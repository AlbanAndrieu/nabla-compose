"""Synthetic scanner identity tests, no network or credentials."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/scan_identity_contract.py"
SPEC = importlib.util.spec_from_file_location("scan_identity_contract", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ScanIdentityContractTests(unittest.TestCase):
    def test_exact_identity_across_three_repositories(self):
        for repository in sorted(MODULE.REPOSITORIES):
            self.assertEqual(MODULE.marker(repository, "nuclei", "123456"),
                             f"{repository}/nuclei/123456")
            self.assertEqual(
                MODULE.user_agent(repository, "nuclei"),
                f"Nabla-Security-Scan/1.0 ({repository}; nuclei)",
            )
        self.assertEqual(
            sorted(MODULE.MARKER_PREFIXES),
            sorted(repo + "/" for repo in MODULE.REPOSITORIES),
        )

    def test_strict_scope_prevents_injection_and_unapproved_scanners(self):
        bad = ("", "evil\r\nX-Spoofed: yes", "../admin", " abc", "123:456",
               "manual-", "manual-" + "x" * 50)
        for run in bad:
            with self.subTest(run=repr(run)):
                with self.assertRaises(ValueError):
                    MODULE.marker("nabla-compose", "nuclei", run)
        with self.assertRaises(ValueError):
            MODULE.marker("unreviewed-site", "nuclei", "1")
        with self.assertRaises(ValueError):
            MODULE.marker("nabla-compose", "unknown", "1")
        with self.assertRaises(ValueError):
            MODULE.user_agent("unreviewed-site", "nuclei")

    def test_http_and_native_protocol_boundary_is_explicit(self):
        self.assertIn("retire", MODULE.HTTP_HELPERS)
        self.assertNotIn("retire", MODULE.HTTP_SCANNERS)
        self.assertIn("ssh-audit", MODULE.NON_HTTP_SCANNERS)
        self.assertEqual(
            MODULE.marker("nabla-compose", "ssh-audit", "manual-CHG123"),
            "nabla-compose/ssh-audit/manual-CHG123",
        )
        with self.assertRaises(ValueError):
            MODULE.user_agent("nabla-compose", "ssh-audit")

    def test_all_consumers_use_canonical_identity_without_widening_correlation(self):
        for file in ("scan_attribution.py", "correlate-scan-edge-events.py",
                     "normalize-traefik-scan-logs.py"):
            code = (ROOT / "scripts/security" / file).read_text(encoding="utf-8")
            self.assertIn("scan_identity_contract.py", code)
        correlation = (ROOT / "scripts/security/correlate-scan-edge-events.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('HTTP_SCANNERS = IDENTITY["HTTP_SCANNERS"]', correlation)


if __name__ == "__main__":
    unittest.main()
