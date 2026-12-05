"""Offline regression for observed App state versus candidate profile membership."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/plan-app-lifecycle-order.py"
SPEC = importlib.util.spec_from_file_location("profile_planner", SCRIPT)
assert SPEC and SPEC.loader
planner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(planner)


class ProfileDeltaTests(unittest.TestCase):
    def fixture(self):
        apps = [
            {"id": "sample", "state": "STOPPED", "config": "synthetic-secret"},
            {"id": "postgres", "state": "RUNNING"},
            {"id": "redis", "state": "DEPLOYING"},
            {"id": "vaultwarden", "state": "RUNNING"},
            {"id": "code", "state": "RUNNING"},
            {"id": "retired", "state": "STOPPED"},
            {"id": "unknown", "state": "synthetic-secret"},
            {"id": "no-state"},
        ]
        nodes = [
            {"id": name, "runtime": {"provider": "truenas-app", "appId": name}}
            for name in ("sample", "postgres", "redis", "vaultwarden", "code", "retired")
        ]
        nodes[4]["status"] = "disabled"
        relations = [
            {"source": "sample", "target": "postgres", "type": "dependsOn", "strength": "required"},
            {"source": "sample", "target": "redis", "type": "dependsOn", "strength": "required"},
        ]
        inventory = {
            "schemaVersion": 2, "catalogRevision": "sha256:" + "a" * 64,
            "operatorRevision": "sha256:" + "b" * 64, "services": [], "nodes": nodes,
            "identityBindings": {"sample": "component:default/sample", "postgres": "resource:default/postgres"},
            "relations": relations,
        }
        policy = {"schemaVersion": 1, "profiles": {
            "devsecops": {"rootEntityRefs": ["component:default/sample"]},
            "core": {"rootEntityRefs": ["resource:default/postgres"]},
        }}
        return apps, inventory, policy

    def preview(self, apps, inventory, policy, selected="devsecops"):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("apps.json", "inventory.json", "policy.json")]
            for path, data in zip(paths, (apps, inventory, policy), strict=True):
                path.write_text(json.dumps(data))
            return subprocess.run(
                [sys.executable, str(SCRIPT), "--apps", str(paths[0]),
                 "--services", str(paths[1]), "--topology", str(paths[1]),
                 "--profiles-file", str(paths[2]), "--states", "__NONE__", "--profile", selected],
                capture_output=True, text=True, timeout=5, check=False,
            )

    def test_delta_classifies_all_states_without_actions(self):
        result = self.preview(*self.fixture(), selected="devsecops,core")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("synthetic-secret", result.stdout)
        plan = json.loads(result.stdout)
        meta = plan["profile_preview"]
        delta = meta["delta"]
        self.assertEqual(meta["profiles"], ["core", "devsecops"])
        self.assertEqual(delta["keptRunning"], ["postgres"])
        self.assertEqual(delta["stoppedTargetReview"], ["sample"])
        self.assertEqual(delta["targetStateReview"], ["redis"])
        self.assertEqual(delta["runningOutsideTargetReview"], ["code", "vaultwarden"])
        self.assertEqual(delta["outsideStateReview"], ["no-state", "unknown"])
        self.assertEqual(delta["outsideStopped"], ["retired"])
        self.assertEqual(delta["unmappedObservedApps"], ["no-state", "unknown"])
        self.assertEqual(delta["nonActiveCatalogRunning"], ["code"])
        self.assertFalse(delta["applySupported"])
        self.assertFalse(delta["currentProfileVerified"])
        self.assertEqual(meta["schemaVersion"], 1)
        self.assertFalse(meta["securityAccepted"])
        self.assertEqual(delta["mode"], "REVIEW_ONLY")
        self.assertEqual(delta["snapshotState"], "UNVERIFIED")
        self.assertEqual(plan["start_order"], ["postgres", "redis", "sample"])
        self.assertEqual(meta["observedOutsideProfile"], ["code", "vaultwarden"])

    def test_snapshot_revision_is_order_independent_and_changes_with_known_state(self):
        apps, inventory, policy = self.fixture()

        def digest(rows):
            result = self.preview(rows, inventory, policy)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)["profile_preview"]["delta"]["snapshotRevision"]

        initial = digest(apps)
        self.assertRegex(initial, r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(initial, digest(list(reversed(apps))))
        self.assertNotEqual(initial, digest([{**apps[0], "state": "RUNNING"}, *apps[1:]]))

    def test_invalid_or_duplicate_app_ids_refused_before_mapping(self):
        apps, inventory, policy = self.fixture()
        for bad in ([*apps, apps[0]], [{"id": "../secret", "state": "RUNNING"}],
                    [{"id": True, "state": "RUNNING"}], [{"id": "sample", "state": []}], {}):
            with self.subTest(bad=bad):
                result = self.preview(bad, inventory, policy)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_missing_and_unknown_state_never_become_stopped(self):
        self.assertEqual(planner.profile_app_states([
            {"id": "a"}, {"id": "b", "state": "undefined"}, {"id": "c", "state": "stopped"},
        ]), {"a": "UNKNOWN", "b": "UNKNOWN", "c": "STOPPED"})


if __name__ == "__main__":
    unittest.main()
