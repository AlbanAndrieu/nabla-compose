"""Offline contract for the TrueNAS read-only app update inventory."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
from unittest import TestCase, main, mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/audit-app-upgrades.py"
SPEC = importlib.util.spec_from_file_location("audit_app_upgrades", SCRIPT)
assert SPEC and SPEC.loader
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class AuditAppUpgrades(TestCase):
    def test_inventory_reports_catalog_and_image_updates_separately(self) -> None:
        apps = [
            {"name": "speedtest-tracker", "state": "RUNNING",
             "human_version": "1.15", "latest_version": "1.16",
             "upgrade_available": True, "image_updates_available": False},
            {"name": "open-speed-test", "state": "STOPPED",
             "human_version": "2.0", "latest_version": None,
             "upgrade_available": False, "image_updates_available": True},
            {"name": "unknown", "state": "RUNNING"},
        ]
        mapped = {"open-speed-test": {
            "entityRef": "component:default/open-speed-test", "operational_state": "retired"
        }}
        result = module.inventory(apps, mapped)
        self.assertTrue(result["read_only"])
        self.assertEqual(result["summary"], {
            "installed": 3, "catalog_upgrade_available": 1,
            "image_updates_available": 1, "unknown_upgrade_status": 1, "retired": 1
        })
        retired = next(x for x in result["apps"] if x["name"] == "open-speed-test")
        self.assertEqual(retired["upgrade_policy"], "manual_only")
        self.assertEqual(retired["compatibility"], "not_assessed")
        self.assertFalse(any("config" in x for x in result["apps"]))

    def test_no_true_nas_call_when_input_is_provided(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "apps.json"
            snapshot.write_text(json.dumps([{"name": "speedtest-tracker"}]))
            with mock.patch.object(module.subprocess, "run",
                                   side_effect=AssertionError("network not allowed")):
                self.assertEqual(module.load_apps(snapshot)[0]["name"], "speedtest-tracker")

    def test_catalog_exact_name_for_native_app(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp) / "entities.json"
            catalog.write_text(json.dumps({"entities": [{
                "kind": "Component",
                "entityRef": "component:default/open-speed-test",
                "metadata": {
                    "name": "open-speed-test",
                    "labels": {"albandrieu.com/operational-state": "retired"}
                },
            }]}))
            self.assertEqual(
                module.catalog_apps(catalog)["open-speed-test"]["operational_state"],
                "retired"
            )


if __name__ == "__main__":
    main()
