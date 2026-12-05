"""Synthetic offline restart-policy observations, never runtime acceptance."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/truenas/audit-operational-profile-autostart.py"
SPEC = importlib.util.spec_from_file_location("autostart_review", SCRIPT)
assert SPEC and SPEC.loader
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class AutostartReviewTests(unittest.TestCase):
    def test_autostart_is_independent_of_current_state(self):
        vms = [{"id": 1, "state": "STOPPED", "autostart": True},
               {"id": 2, "state": "RUNNING", "autostart": False}]
        containers = [{"id": letter * 64, "state": "exited", "restartPolicy": policy}
                      for letter, policy in zip("abcd", ("no", "always", "unless-stopped", "on-failure"))]
        result = review.audit(vms, containers)
        self.assertEqual(result["vmAutostartReview"], [1])
        self.assertEqual(result["containerRestartReview"], [letter * 64 for letter in "bcd"])
        self.assertEqual(result, review.audit(vms[::-1], containers[::-1]))
        self.assertIs(result["activationAllowed"], False)
        self.assertIs(result["runtimeVerified"], False)

    def test_unknown_values_are_redacted_and_reviewed(self):
        secret = "SYNTHETIC_SECRET"
        result = review.audit([{"id": 1, "state": secret, "autostart": False, "name": secret}],
                              [{"id": "a" * 64, "state": secret, "restartPolicy": secret, "env": secret}])
        self.assertNotIn(secret, json.dumps(result))
        self.assertEqual(result["unknownVMStates"], [1])
        self.assertEqual(result["unknownContainerStates"], ["a" * 64])
        self.assertEqual(result["containerRestartReview"], ["a" * 64])

    def test_empty_snapshot_does_not_prove_isolation(self):
        result = review.audit([], [])
        self.assertIs(result["activationAllowed"], False)
        self.assertIs(result["runtimeVerified"], False)
        self.assertIn("snapshot_completeness_and_freshness", result["remainingSurfaces"])

    def test_invalid_or_duplicate_rows_refused(self):
        vm = {"id": 1, "state": "STOPPED", "autostart": True}
        container = {"id": "a" * 64, "state": "exited", "restartPolicy": "no"}
        for vms, containers in (([vm, vm], []), ([{**vm, "id": True}], []),
                                ([{**vm, "autostart": "false"}], []), ([{}], []),
                                ([], [container, container]), ([], [{**container, "id": "short"}]),
                                ([], [{**container, "restartPolicy": None}]), ({}, [])):
            with self.subTest(vms=vms, containers=containers), self.assertRaises(ValueError):
                review.audit(vms, containers)

    def test_boundary_review_requires_exact_coverage_and_never_accepts(self):
        identifier = "a" * 64
        row = {"id": identifier, "dockerSocket": "none", **dict.fromkeys(review.BOUNDARY_FIELDS, False)}
        row["noNewPrivileges"] = True
        for candidate in (row, {**row, "dockerSocket": "read-only", "hostMounts": True,
                                "privileged": None, "noNewPrivileges": False}):
            result = review.review_boundaries([candidate], {identifier})
            self.assertIs(result["activationAllowed"], False)
            self.assertIs(result["runtimeVerified"], False)
            self.assertEqual(result["coverage"], "MATCHED_INPUT_IDS_ONLY")
        self.assertEqual(review.review_boundaries([row], {identifier})["reviewCount"], 0)
        reasons = result["containersToReview"][0]["reviewReasons"]
        self.assertEqual(set(reasons), {"directDockerSocket", "hostMounts", "unknown:privileged", "noNewPrivilegesMissing"})
        self.assertEqual(review.review_boundaries([], set())["reviewCount"], 0)
        for snapshot in ([], [row, row], [{**row, "id": "b" * 64}],
                         [{**row, "hostPID": "false"}], [{**row, "dockerSocket": "SYNTH_SECRET"}],
                         [{**row, "env": "SYNTH_SECRET"}], [{key: value for key, value in row.items() if key != "hostIPC"}]):
            with self.subTest(snapshot=snapshot), self.assertRaises(ValueError):
                review.review_boundaries(snapshot, {identifier})

    def test_file_bound_and_no_symlink_fifo_or_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "snapshot.json"
            path.write_text("[]")
            path.chmod(0o600)
            self.assertEqual(review.read_snapshot(path), [])
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                review.read_snapshot(path)
            path.chmod(0o600)
            path.write_text('[{"id":1,"id":2}]')
            with self.assertRaises(ValueError):
                review.read_snapshot(path)
            with open(path, "wb") as handle:
                handle.truncate(review.MAX_BYTES + 1)
            with self.assertRaises(ValueError):
                review.read_snapshot(path)
            alias = Path(temp) / "alias"
            alias.symlink_to(path)
            with self.assertRaises(OSError):
                review.read_snapshot(alias)
            fifo = Path(temp) / "fifo"
            os.mkfifo(fifo, 0o600)
            with self.assertRaises(ValueError):
                review.read_snapshot(fifo)
