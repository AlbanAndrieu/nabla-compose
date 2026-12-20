"""Offline regression fixtures: no real source, scanner, LLM or network."""
import importlib.util
from datetime import datetime, timedelta, timezone
import json
import os
import subprocess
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

    def test_shared_private_read_rejects_empty_directory_and_hardlink(self):
        path = self.root / "report"
        path.touch(mode=0o600)
        with self.assertRaises(ValueError):
            MODULE.private_read(path, 8)
        path.write_bytes(b"fixture")
        self.assertEqual(MODULE.private_read(path, 8), b"fixture")
        directory = self.root / "directory"
        directory.mkdir(mode=0o700)
        with self.assertRaises(ValueError):
            MODULE.private_read(directory, 8)
        os.link(path, self.root / "alias")
        with self.assertRaises(ValueError):
            MODULE.private_read(path, 8)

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
            # --strict retiré le 20/12/2026 : le profil SARIF borne les notifications.
            self.assertNotIn("--strict", command)
            self.assertNotIn("--metrics=off", command)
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

    def test_replacements_reject_overlap_out_of_bounds_and_ambiguous_offsets(self):
        def edit(start, end, text="x"):
            return {"deletedRegion": {"startLine": 1, "startColumn": start,
                                      "endColumn": end},
                    "insertedContent": {"text": text}}
        data = b"abcde\n"
        self.assertEqual(MODULE.simulate_replacements(data, [edit(2, 4), edit(5, 6, "z")]),
                         b"axdz\n")
        for edits in ([edit(2, 4), edit(3, 5)], [edit(1, 1), edit(1, 1)],
                      [edit(1, 99)], [edit(2, 1)], [edit(1, 2, "a")],
                      [{"deletedRegion": {"charOffset": 0, "charLength": 1}}]):
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                MODULE.simulate_replacements(data, edits)

    @unittest.skipUnless(os.environ.get("SAST_OASIS_SCHEMA"), "reviewed OASIS schema not supplied")
    def test_inspect_fix_real_git_blob_and_secret_free_receipt(self):
        schema = Path(os.environ["SAST_OASIS_SCHEMA"]).resolve()
        repo = self.root / "clone"
        repo.mkdir()

        def run(*args):
            return subprocess.check_output(["git", "-C", str(repo), *args],
                                           stderr=subprocess.DEVNULL, text=True).strip()

        run("init")
        run("remote", "add", "origin", "https://github.com/owner/repo.git")
        source = repo / "fixture.py"
        source.write_text("abcde\n")
        (repo / "link.py").symlink_to(source)
        run("add", "fixture.py", "link.py")
        run("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-m", "fixture")
        revision = run("rev-parse", "HEAD")

        def fix(uri):
            return {"artifactChanges": [{"artifactLocation": {"uri": uri},
                    "replacements": [{"deletedRegion": {"startLine": 1, "startColumn": 2,
                                        "endColumn": 4},
                                      "insertedContent": {"text": "PRIVATE_CANDIDATE"}}]}]}

        def review(snapshot, alt=0):
            return MODULE.inspect_fix(snapshot, repo, schema, "fixture-rule",
                                      "a" * 128 + "_0", alt)

        snapshot = self.fixture("candidate", [finding("a", fixes=[fix("fixture.py")])],
                                revision=revision)
        receipt = review(snapshot)
        self.assertEqual(receipt["state"], "NATIVE_FIX_SIMULATED")
        self.assertEqual(receipt["changed_files"], 1)
        self.assertEqual(receipt["finding_sha256"], MODULE.canonical_digest(
            ["owner/repo", "fixture-rule", "a" * 128 + "_0"]))
        self.assertNotIn("a" * 128, json.dumps(receipt))
        self.assertFalse(receipt["apply_authorized"])
        self.assertFalse(receipt["closure_authorized"])
        self.assertNotIn("PRIVATE_CANDIDATE", json.dumps(receipt))
        self.assertNotIn("fixture.py", json.dumps(receipt))
        self.assertEqual(receipt, review(snapshot))
        self.assertEqual(source.read_text(), "abcde\n")
        self.assertEqual(run("status", "--porcelain"), "")
        with self.assertRaises(ValueError):
            review(snapshot, 1)
        for i, uri in enumerate(("../fixture.py", "/etc/passwd", "link.py", "missing.py",
                                 "%2e%2e/fixture.py", "https://example.invalid/a")):
            invalid = self.fixture(f"bad-{i}", [finding("a", fixes=[fix(uri)])],
                                   revision=revision)
            with self.subTest(uri=uri), self.assertRaises(ValueError):
                review(invalid)
        nofix = self.fixture("no-fix", [finding("a"), finding("b")], revision=revision)
        first = review(nofix)
        second = MODULE.inspect_fix(nofix, repo, schema, "fixture-rule", "b" * 128 + "_0", 0)
        self.assertEqual(first["state"], "NO_NATIVE_FIX")
        self.assertEqual(first["report_sha256"], second["report_sha256"])
        self.assertEqual(first["finding_sha256"], receipt["finding_sha256"])
        self.assertNotEqual(first["finding_sha256"], second["finding_sha256"])
        source.write_text("changed\n")
        with self.assertRaises(ValueError):
            review(snapshot)

    def test_duplicate_keys_and_hardlinks_rejected(self):
        for raw in (b'{"version":"2.0","version":"2.1.0"}', b'{"a":NaN}'):
            with self.assertRaises(ValueError):
                MODULE.strict_json(raw)
        snapshot = self.fixture("hardlink", [finding("a")])
        os.link(snapshot / MODULE.REPORT, snapshot / "linked")
        with self.assertRaises(ValueError):
            MODULE.load_snapshot(snapshot)

    @unittest.skipUnless(os.environ.get("SAST_OASIS_SCHEMA"), "reviewed OASIS schema not supplied")
    def test_prepare_reimport_scope_and_history(self):
        schema = Path(os.environ["SAST_OASIS_SCHEMA"]).resolve()
        snapshot = self.fixture("pilot", [finding("a")], project=MODULE.PILOT_PROJECT)
        receipt, _, _ = MODULE.load_snapshot(snapshot)
        binding_file = self.root / "binding.json"
        observation_file = self.root / "observation.json"
        catalog = MODULE.load_catalog(MODULE.CATALOG)
        binding = {
            "schema_version": 1, "project": MODULE.PILOT_PROJECT, "entityRef": MODULE.PILOT_ENTITY,
            "catalogRevision": catalog["revision"], "branch": MODULE.PILOT_BRANCH,
            "scope": MODULE.SCOPE, "rules_sha256": receipt["rules_sha256"],
            "scanner_version": receipt["scanner_version"], "test_id": 17, "engagement_id": 18,
            "product_id": 19, "dojo_image_digest": "sha256:" + "d" * 64,
            "scan_type": "SARIF", "test_type": "Opengrep (SARIF)",
        }
        now = datetime(2026, 12, 8, 20, tzinfo=timezone.utc)
        observation = {
            "schema_version": 1, "binding_sha256": MODULE.canonical_digest(binding),
            "report_sha256": receipt["report_sha256"], "revision": receipt["revision"],
            "branch_head": receipt["revision"], "observed_at": now.isoformat(),
            **{key: binding[key] for key in ("test_id", "engagement_id", "product_id",
                                              "test_type", "dojo_image_digest")},
            "parser_fixture_verified": True, "fingerprint_dedup_verified": True,
            "coverage_reviewed": True, "exclusive_writer_verified": True, "history_complete": True,
            "latest_import": None, "matching_revision_imports": [],
        }

        def prepare(bind=None, obs=None, target=snapshot):
            for file, value in ((binding_file, binding if bind is None else bind),
                                (observation_file, observation if obs is None else obs)):
                file.write_text(json.dumps(value), encoding="utf-8")
                file.chmod(0o600)
            return MODULE.prepare_reimport(target, schema, binding_file, observation_file, now=now)

        plan = prepare()
        self.assertEqual(plan["state"], "PREPARED_NOT_RUN")
        self.assertEqual(plan, prepare())
        self.assertFalse(plan["import_authorized"])
        self.assertFalse(plan["closure_authorized"])
        self.assertFalse(plan["runtime_verified"])
        self.assertEqual(plan["request_preview"]["path"], "/api/v2/reimport-scan/")
        form = plan["request_preview"]["form"]
        self.assertEqual(form["test"], 17)
        self.assertEqual(form["scan_type"], "SARIF")
        self.assertEqual(form["commit_hash"], receipt["revision"])
        self.assertFalse(form["close_old_findings"])
        self.assertFalse(form["auto_create_context"])
        self.assertNotIn("synthetic scanner message", json.dumps(plan))
        self.assertNotIn("fixture.py", json.dumps(plan))

        done = {"import_id": 3, "state": "PROCESSED", "revision": receipt["revision"],
                "report_sha256": receipt["report_sha256"]}
        for imported, state in ((done, "ALREADY_OBSERVED_REVIEW_REQUIRED"),
                                ({**done, "state": "PENDING"}, "RECONCILE_REQUIRED"),
                                ({**done, "report_sha256": "e" * 64},
                                 "CONFLICTING_SNAPSHOT_REVIEW_REQUIRED")):
            with self.subTest(state=state):
                reviewed = prepare(obs={**observation, "latest_import": imported,
                                        "matching_revision_imports": [imported]})
                self.assertEqual(reviewed["state"], state)
                self.assertNotIn("request_preview", reviewed)
        # Replaying an older still-known revision after another commit is not a new import.
        later = {**done, "import_id": 4, "revision": "c" * 40}
        self.assertEqual(prepare(obs={**observation, "latest_import": later,
                                     "matching_revision_imports": [done]})["state"],
                         "ALREADY_OBSERVED_REVIEW_REQUIRED")
        self.assertEqual(prepare(obs={**observation, "latest_import": later})["state"],
                         "PREPARED_NOT_RUN")

        for changes in ({"test_id": 21}, {"engagement_id": True}, {"coverage_reviewed": False},
                        {"history_complete": False}, {"branch_head": "f" * 40},
                        {"parser_fixture_verified": False}, {"fingerprint_dedup_verified": False},
                        {"observed_at": (now - timedelta(minutes=16)).isoformat()},
                        {"observed_at": (now + timedelta(seconds=1)).isoformat()},
                        {"latest_import": done}, {"matching_revision_imports": [done]}):
            with self.subTest(observation=changes), self.assertRaises(ValueError):
                prepare(obs={**observation, **changes})
        for changes in ({"branch": "feature/other"}, {"entityRef": "component:default/other"},
                        {"catalogRevision": "sha256:" + "0" * 64},
                        {"test_type": "CodeQL Scan"}, {"scanner_version": "other"}):
            rebound = {**binding, **changes}
            with self.subTest(binding=changes), self.assertRaises(ValueError):
                prepare(bind=rebound, obs={**observation, "binding_sha256": MODULE.canonical_digest(rebound)})
        duplicate = self.fixture("ambiguous", [finding("a"), finding("a") | {"ruleId": "other"}],
                                 project=MODULE.PILOT_PROJECT)
        with self.assertRaises(ValueError):
            prepare(target=duplicate)

    def test_finding_mapping_rejects_nonconfirmed_or_foreign_evidence(self):
        receipt = {"project": MODULE.PILOT_PROJECT, "revision": "a" * 40,
                   "report_sha256": "b" * 64}
        fp = "c" * 128 + "_0"
        finding = {"id": 32, "test": 17, "unique_id_from_tool": fp,
                   "active": True, "verified": True, "static_finding": True,
                   "false_p": False, "duplicate": False, "out_of_scope": False,
                   "risk_accepted": False, "is_mitigated": False,
                   "description": "PRIVATE_SOURCE"}
        reconciled = {**receipt, "state": "PROCESSED_OBSERVED_UNVERIFIED",
                      "test_id": 17, "import_id": 31}
        keys = {("fixture-rule", fp)}

        def build(f=finding, r=reconciled, k=keys, i=32):
            return MODULE.finding_mapping(receipt, k, f, r, i)

        result = build()
        self.assertEqual(result, {"finding_id": 32, **receipt, "rule_id": "fixture-rule",
                                  "fingerprint": fp})
        self.assertNotIn("PRIVATE_SOURCE", json.dumps(result))
        for change in ({"verified": False}, {"active": False}, {"static_finding": False},
                       {"test": 18}, {"id": True}, {"id": 33},
                       {"unique_id_from_tool": "other"}, {"false_p": True},
                       {"duplicate": True}, {"out_of_scope": True},
                       {"risk_accepted": True}, {"is_mitigated": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build(f={**finding, **change})
        for change in ({"state": "RECONCILE_REQUIRED"}, {"import_id": None},
                       {"project": "owner/other"}, {"revision": "d" * 40},
                       {"report_sha256": "e" * 64}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build(r={**reconciled, **change})
        with self.assertRaises(ValueError):
            build(k={("first", fp), ("second", fp)})
        with self.assertRaises(ValueError):
            build(i=True)

    def test_reconcile_exact_import_id_and_action_history(self):
        plan = {
            "schema_version": 1, "project": MODULE.PILOT_PROJECT, "entityRef": MODULE.PILOT_ENTITY,
            "catalogRevision": "sha256:" + "a" * 64, "branch": MODULE.PILOT_BRANCH,
            "test_id": 17, "engagement_id": 18, "product_id": 19,
            "binding_sha256": "b" * 64, "revision": "c" * 40, "report_sha256": "d" * 64,
            "sarif_schema_sha256": MODULE.OASIS_SCHEMA_SHA256, "observed_findings": 3,
            "runtime_verified": False, "import_authorized": False, "closure_authorized": False,
            "state": "PREPARED_NOT_RUN",
        }
        plan["request_key"] = MODULE.canonical_digest(
            [plan["binding_sha256"], plan["revision"], plan["report_sha256"]])
        plan["request_preview"] = {"method": "POST", "path": "/api/v2/reimport-scan/",
            "file": MODULE.REPORT, "form": {"test": 17, "scan_type": "SARIF", "branch_tag": "master",
            "commit_hash": plan["revision"], "build_id": plan["request_key"], "minimum_severity": "Info",
            "active": True, "verified": False, "background_import": False,
            "auto_create_context": False, "close_old_findings": False, "do_not_reactivate": False}}
        response = {"test_id": 17, "engagement_id": 18, "product_id": 19, "background_import": False,
                    "test_import_id": 31, "deduplication_complete": True}
        test = {"id": 17, "engagement": 18, "status": "Processed", "processing": False}
        history = {"id": 31, "test": 17, "type": "reimport", "commit_hash": plan["revision"],
                   "branch_tag": "master", "build_id": plan["request_key"],
                   "import_settings": {"close_old_findings": False},
                   "test_import_finding_action_set": [
                       {"finding": 32, "action": "N", "private": "do not export"},
                       {"finding": 33, "action": "R"}, {"finding": 34, "action": "U"}]}

        def review(p=plan, r=response, t=test, h=history):
            paths = [self.root / (name + ".json") for name in ("plan", "response", "test", "history")]
            for file, value in zip(paths, (p, r, t, h)):
                file.write_text(json.dumps(value), encoding="utf-8")
                file.chmod(0o600)
            return MODULE.reconcile_reimport(*paths)

        result = review()
        self.assertEqual(result["state"], "PROCESSED_OBSERVED_UNVERIFIED")
        self.assertEqual(result["action_counts"], {"new": 1, "closed": 0, "reactivated": 1, "untouched": 1})
        self.assertFalse(result["provenance_verified"])
        self.assertFalse(result["retry_authorized"])
        self.assertFalse(result["closure_authorized"])
        self.assertNotIn("do not export", json.dumps(result))
        paths = [self.root / (name + ".json") for name in ("plan", "response", "test", "history")]
        self.assertEqual(MODULE.reconcile_reimport(*paths, selected_finding_id=32), result)
        with self.assertRaises(ValueError):
            MODULE.reconcile_reimport(*paths, selected_finding_id=99)
        for change in ({"background_import": True}, {"test_import_id": None},
                       {"deduplication_complete": False}):
            self.assertEqual(review(r={**response, **change})["state"], "RECONCILE_REQUIRED")
        self.assertEqual(review(t={**test, "status": "Processing", "processing": True})["state"],
                         "RECONCILE_REQUIRED")
        for change in ({"id": 32}, {"test": 99}, {"commit_hash": "e" * 40},
                       {"build_id": "f" * 64}, {"type": "import"},
                       {"test_import_finding_action_set": [{"finding": 1, "action": "N"},
                                                           {"finding": 1, "action": "R"}]},
                       {"test_import_finding_action_set": [{"finding": 1, "action": None}]}):
            with self.subTest(history=change), self.assertRaises(ValueError):
                review(h={**history, **change})
        for change in ({"import_settings": {"close_old_findings": True}},
                       {"test_import_finding_action_set": [{"finding": 35, "action": "C"}]}):
            self.assertEqual(review(h={**history, **change})["state"], "POLICY_VIOLATION_REVIEW_REQUIRED")
        with self.assertRaises(ValueError):
            review(r={**response, "test_id": 21})
        with self.assertRaises(ValueError):
            review(p={**plan, "import_authorized": True})

        # Exercise the complete offline mapping flow with real private files.
        # The schema validator is mocked here; real OASIS schema tests are separate.
        snapshot = self.fixture("mapping-snapshot", [finding("a")],
                                project=MODULE.PILOT_PROJECT, revision=plan["revision"])
        _, raw, _, _ = MODULE.read_snapshot(snapshot)
        matched_plan = {**plan, "report_sha256": MODULE.digest(raw), "observed_findings": 1}
        matched_plan["request_key"] = MODULE.canonical_digest(
            [matched_plan["binding_sha256"], matched_plan["revision"], matched_plan["report_sha256"]])
        matched_plan["request_preview"] = {**plan["request_preview"], "form": {
            **plan["request_preview"]["form"], "build_id": matched_plan["request_key"]}}
        matched_history = {**history, "build_id": matched_plan["request_key"],
                           "test_import_finding_action_set": [{"finding": 32, "action": "N"}]}
        review(p=matched_plan, h=matched_history)
        finding_path = self.root / "finding.json"
        finding_path.write_text(json.dumps({
            "id": 32, "test": 17, "active": True, "verified": True, "static_finding": True,
            "false_p": False, "duplicate": False, "out_of_scope": False, "risk_accepted": False,
            "is_mitigated": False, "unique_id_from_tool": "a" * 128 + "_0",
        }))
        finding_path.chmod(0o600)
        output = self.root / "mapping.json"
        schema = self.root / "schema.json"
        with patch.object(MODULE, "oasis_validator") as validator:
            validator.return_value.is_valid.return_value = True
            result = MODULE.prepare_finding_mapping(snapshot, schema, *paths, finding_path, 32, output)
            validator.assert_called_once_with(schema)
            self.assertEqual(result["state"], "MAPPING_OBSERVED_UNVERIFIED")
            mapping = json.loads(output.read_text())
            self.assertEqual(set(mapping), {"finding_id", "project", "revision", "report_sha256",
                                            "rule_id", "fingerprint"})
            self.assertEqual(mapping["fingerprint"], "a" * 128 + "_0")
            self.assertEqual(result["finding_sha256"], MODULE.canonical_digest(
                [mapping["project"], mapping["rule_id"], mapping["fingerprint"]]))
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(result["mapping_sha256"], MODULE.digest(output.read_bytes()))
            self.assertNotIn(mapping["fingerprint"], json.dumps(result))
            self.assertFalse(result["start_authorized"])
            self.assertFalse(result["publication_authorized"])
            with self.assertRaises(FileExistsError):
                MODULE.prepare_finding_mapping(snapshot, schema, *paths, finding_path, 32, output)
            validator.return_value.is_valid.return_value = False
            rejected = self.root / "rejected.json"
            with self.assertRaises(ValueError):
                MODULE.prepare_finding_mapping(snapshot, schema, *paths, finding_path, 32, rejected)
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
