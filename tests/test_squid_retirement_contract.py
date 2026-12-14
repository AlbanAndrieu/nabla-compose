"""Static retirement gate: no TrueNAS, Docker or network access."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/plan-squid-retirement.py"
SPEC = importlib.util.spec_from_file_location("squid_retirement", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SquidRetirementTests(unittest.TestCase):
    def fixture(self):
        return (
            {
                "schemaVersion": 2,
                "catalogRevision": "fixture",
                "operatorRevision": "fixture",
                "identityBindings": {"squid": "component:default/squid"},
                "services": [{"id": "squid", "status": "disabled"}],
                "relations": [],
            },
            {"apps": [{"name": "squid", "state": "stopped"}]},
            set(),
        )

    def test_static_readiness_never_authorizes_runtime(self):
        result = MODULE.plan(*self.fixture())
        self.assertTrue(result["staticStopPrerequisitesMet"])
        self.assertFalse(result["runtimeStopAuthorized"])
        self.assertFalse(result["runtimeConsumersVerified"])

    def test_refuse_each_restart_or_consumer_path(self):
        for case in ("active", "running", "optional", "dependency"):
            with self.subTest(case=case):
                inventory, manifest, optional = self.fixture()
                if case == "active":
                    inventory["services"][0]["status"] = "active"
                elif case == "running":
                    manifest["apps"][0]["state"] = "running"
                elif case == "optional":
                    optional.add("squid")
                else:
                    inventory["relations"].append(
                        {"target": "squid", "type": "dependsOn"}
                    )
                self.assertFalse(
                    MODULE.plan(inventory, manifest, optional)[
                        "staticStopPrerequisitesMet"
                    ]
                )

    def test_ambiguous_binding_refused(self):
        inventory, manifest, optional = self.fixture()
        inventory["identityBindings"]["squid"] = "component:default/other"
        with self.assertRaises(ValueError):
            MODULE.plan(inventory, manifest, optional)

    def test_stop_only_and_profile_guard(self):
        script = (ROOT / "scripts/truenas/stop-squid-for-retirement.sh").read_text()
        self.assertIn("app.stop squid", script)
        self.assertIn("--require-disabled", script)
        self.assertIn("nabla_profile_guard_legacy_mutation", script)
        self.assertNotIn("app.delete", script)
        self.assertNotIn("app.start", script)
