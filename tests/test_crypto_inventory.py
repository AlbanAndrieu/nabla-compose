"""Regression tests for the offline cryptographic candidate projection."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "crypto_inventory", ROOT / "scripts/security/audit-crypto-inventory.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
SHA = "a" * 40


def row(line: bytes, number: int = 1) -> bytes:
    return f"{SHA}:apps/example/compose.yml\0{number}\0".encode() + line + b"\n"


class CryptoInventoryTest(unittest.TestCase):
    def test_only_locations_not_secret_values(self):
        source = row(b"token=secret-dummy-value hashlib.sha1")
        matches = MODULE.project_matches(source, SHA, "legacy-hash")
        self.assertEqual(matches[0]["line"], 1)
        self.assertEqual(matches[0]["classification"], "REVIEW_LEGACY")
        self.assertNotIn("secret-dummy-value", json.dumps(matches))

    def test_comments_and_context(self):
        source = row(b"# MD5 is prohibited") + row(b"hmac.new(token, msg, hashlib.sha1)", 2)
        matches = MODULE.project_matches(source, SHA, "legacy-hash")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["context_hint"], "MAC_CONTEXT")
        self.assertEqual(MODULE.context_hint(b"scram-sha-256", "hash-256"), "PROTOCOL_BOUND")
        self.assertEqual(MODULE.context_hint(b"image digest sha256:abcdef", "hash-256"), "DIGEST_CONTEXT")

    def test_reject_malformed_evidence(self):
        with self.assertRaises(ValueError):
            MODULE.project_matches(b"bad\n", SHA, "legacy-hash")

    def test_no_files_is_not_success(self):
        with patch.object(MODULE, "git", side_effect=[SHA.encode(), b""]):
            with self.assertRaises(ValueError):
                MODULE.inventory(Path("."), "HEAD")

    def test_report_never_certifies_or_observes_runtime(self):
        responses = [SHA.encode(), f"{SHA}:apps/example/compose.yml\0".encode()] + [b""] * len(MODULE.RULES)
        with patch.object(MODULE, "git", side_effect=responses):
            report = MODULE.inventory(Path("."), "HEAD")
        self.assertEqual(report["status"], "CANDIDATES_NOT_CERTIFIED")
        self.assertEqual(report["runtime_status"], "NOT_RUN")
        self.assertEqual(report["eligible_nonempty_text_files"], 1)
        self.assertEqual(report["candidate_count"], 0)


if __name__ == "__main__":
    unittest.main()
