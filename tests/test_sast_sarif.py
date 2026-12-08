"""Offline regression fixtures: no real source, scanner, LLM or network."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/security/sast-sarif.py"
SPEC = importlib.util.spec_from_file_location("sast_sarif", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def finding(c, line=4, fixes=None):
    return {"ruleId": "fixture-rule", "fingerprints": {MODULE.FINGERPRINT: c * 128 + "_0"},
            "message": {"text": "synthetic scanner message"},
            "locations": [{"physicalLocation": {"artifactLocation": {"uri": "fixture.py"}, "region": {"startLine": line}}}],
            "fixes": fixes or []}


def document(results, successful=True):
    return {"version": "2.1.0", "runs": [{
        "tool": {"driver": {"name": "Opengrep", "semanticVersion": "1.16.0"}},
        "invocations": [{"executionSuccessful": successful}],
        "results": results,
    }]}


class TestSastSarif(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def fixture(self, name, results, **changes):
        root = self.root / name
        root.mkdir(mode=0o700)
        content = json.dumps(document(results)).encode()
        receipt = {"schema_version": 1, "state": "complete",
                   "project": "owner/repo", "scope": MODULE.SCOPE,
                   "revision": "a" * 40, "rules_sha256": "b" * 64,
                   "scanner_version": "1.16.0", "report_sha256": MODULE.digest(content)}
        receipt.update(changes)
        for file, data in ((MODULE.REPORT, content),
                           (MODULE.RECEIPT, json.dumps(receipt).encode())):
            path = root / file
            path.write_bytes(data)
            path.chmod(0o600)
        return root

    def test_scan_creates_private_receipt_only_after_success(self):
        root = self.root / "clone"
        root.mkdir()
        rules = self.root / "rules.yml"
        rules.write_bytes(b"fixture")
        scanner = self.root / "opengrep"
        scanner.write_bytes(b"fixture")
        scanner.chmod(0o700)
        output = self.root / "output"

        def fake_git(_root, *args):
            return {
                ("rev-parse", "--show-toplevel"): str(root),
                ("status", "--porcelain", "--untracked-files=all"): "",
                ("rev-parse", "HEAD"): "a" * 40,
                ("remote", "get-url", "origin"): "https://github.com/owner/repo.git",
            }[args]

        def fake_scan(command, **kwargs):
            self.assertIn("--strict", command)
            self.assertIn("--no-rewrite-rule-ids", command)
            self.assertNotIn("--autofix", command)
            self.assertNotIn("GITHUB_TOKEN", kwargs["env"])
            kwargs["stdout"].write(json.dumps(document([finding("a")])).encode())

        old_umask = os.umask(0o077)
        try:
            with patch.object(MODULE, "git", fake_git), patch.object(
                    MODULE.subprocess, "run", fake_scan):
                result = MODULE.scan(root, output, rules, MODULE.digest(b"fixture"),
                                     scanner, "owner/repo")
            self.assertEqual(result["findings"], 1)
            self.assertEqual((output / MODULE.RECEIPT).stat().st_mode & 0o777, 0o600)
            self.assertEqual(len(MODULE.load_snapshot(output)[1]), 1)
            failed = self.root / "failed"
            with patch.object(MODULE, "git", fake_git), patch.object(
                    MODULE.subprocess, "run", side_effect=MODULE.subprocess.TimeoutExpired("scanner", 900)):
                with self.assertRaises(MODULE.subprocess.TimeoutExpired):
                    MODULE.scan(root, failed, rules, MODULE.digest(b"fixture"),
                                scanner, "owner/repo")
            self.assertFalse((failed / MODULE.RECEIPT).exists())
        finally:
            os.umask(old_umask)

    def test_line_move_not_new_and_missing_not_resolved(self):
        before = self.fixture("a", [finding("a"), finding("b")])
        after = self.fixture("b", [finding("a", 19), finding("c", fixes=[{}])])
        self.assertEqual(MODULE.compare(before, after), {
            "state": "OBSERVED", "new": 1, "persisting": 1, "not_observed": 1,
            "current": 2, "with_fix": 1, "closure_authorized": False,
        })

    def test_empty_success_is_only_not_observed(self):
        before = self.fixture("a", [finding("a")])
        after = self.fixture("b", [])
        self.assertEqual(MODULE.compare(before, after)["not_observed"], 1)
        self.assertFalse(MODULE.compare(before, after)["closure_authorized"])

    def test_different_rules_rejected(self):
        before = self.fixture("a", [])
        after = self.fixture("b", [], rules_sha256="c" * 64)
        with self.assertRaises(ValueError):
            MODULE.compare(before, after)

    def test_incomplete_or_duplicate_rejected(self):
        for doc in (document([], False), document([finding("a"), finding("a")]),
                    document([{"ruleId": "fixture"}])):
            with self.subTest(), self.assertRaises(ValueError):
                MODULE.sarif_snapshot(json.dumps(doc).encode())

    def test_suppressed_or_differential_rejected(self):
        for extra in ({"baselineState": "new"}, {"suppressions": [{"kind": "inSource"}]}):
            with self.subTest(), self.assertRaises(ValueError):
                MODULE.sarif_snapshot(json.dumps(document([finding("a") | extra])).encode())

    def test_tampering_and_public_permissions_rejected(self):
        root = self.fixture("a", [])
        path = root / MODULE.REPORT
        path.write_text(json.dumps(document([finding("a")])))
        with self.assertRaises(ValueError):
            MODULE.load_snapshot(root)
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            MODULE.load_snapshot(root)

    @unittest.skipUnless(os.environ.get("SAST_OASIS_SCHEMA"), "reviewed OASIS schema not supplied")
    def test_oasis_baseline_all_states_and_invalid_inputs(self):
        schema = Path(os.environ["SAST_OASIS_SCHEMA"]).resolve()
        before = self.fixture("a", [finding("a"), finding("b"), finding("c")])
        after = self.fixture("b", [finding("a", 19), finding("c") | {"level": "error"},
                                   finding("d")], revision="d" * 40)
        output = self.root / "baseline.sarif"
        valid_fix = {"artifactChanges": [{"artifactLocation": {"uri": "fixture.py"},
                                         "replacements": [{"deletedRegion": {"startLine": 4,
                                                                              "startColumn": 1,
                                                                              "endColumn": 2},
                                                           "insertedContent": {"text": "x"}}]}]}
        candidate = self.fixture("candidate", [finding("c", fixes=[valid_fix])])
        validated = MODULE.validate_snapshot(candidate, schema)
        self.assertEqual(validated["with_fix"], 1)
        self.assertEqual(validated["sarif_schema_sha256"], MODULE.OASIS_SCHEMA_SHA256)
        self.assertFalse(validated["closure_authorized"])
        report = MODULE.export_baseline(before, after, output, schema)
        self.assertEqual(report, {"state": "OBSERVED", "new": 1, "unchanged": 1,
                                  "updated": 1, "absent": 1, "closure_authorized": False})
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        content = json.loads(output.read_text())
        self.assertTrue(MODULE.oasis_validator(schema).is_valid(content))
        self.assertEqual({r["fingerprints"][MODULE.FINGERPRINT][0]: r["baselineState"]
                          for r in content["runs"][0]["results"]},
                         {"a": "unchanged", "b": "absent", "c": "updated", "d": "new"})
        self.assertNotIn("synthetic scanner message", output.read_text())
        self.assertNotIn("physicalLocation", output.read_text())
        self.assertFalse(content["runs"][0]["properties"]["nabla"]["closureAuthorized"])
        with self.assertRaises(FileExistsError):
            MODULE.export_baseline(before, after, output, schema)
        malformed = self.fixture("malformed", [finding("a", fixes=[{}])])
        rejected = self.root / "rejected.sarif"
        with self.assertRaises(ValueError):
            MODULE.validate_snapshot(malformed, schema)
        with self.assertRaises(ValueError):
            MODULE.export_baseline(before, malformed, rejected, schema)
        self.assertFalse(rejected.exists())
        wrong = self.fixture("wrong", [], rules_sha256="c" * 64)
        with self.assertRaises(ValueError):
            MODULE.export_baseline(before, wrong, rejected, schema)
        self.assertFalse(rejected.exists())

    def test_unapproved_schema_digest_rejected(self):
        schema = self.root / "schema.json"
        schema.write_text("{}")
        with self.assertRaises(ValueError):
            MODULE.oasis_validator(schema)

    def test_symlink_rejected(self):
        root = self.fixture("a", [])
        path = root / MODULE.REPORT
        moved = root / "moved"
        path.rename(moved)
        os.symlink(moved, path)
        with self.assertRaises(OSError):
            MODULE.load_snapshot(root)


if __name__ == "__main__":
    unittest.main()
