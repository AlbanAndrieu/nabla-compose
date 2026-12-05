"""Offline tests for the catalogue-driven Prometheus relevance reconciler."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/truenas/reconcile-prometheus-relevance.py"
SPEC = importlib.util.spec_from_file_location("reconcile_prometheus_relevance", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def monitored(service, entry, states=None, statuses=None):
    return MODULE.is_monitored(service, entry, states or {}, statuses or {})


class RelevancePrecedenceTest(unittest.TestCase):
    def test_explicit_override_wins_over_state(self):
        self.assertFalse(monitored("sentry", {"monitored": False}, states={"sentry": "running"}))
        self.assertTrue(monitored("x", {"monitored": True}, states={"x": "stopped"}))

    def test_custom_apps_stopped_silences(self):
        self.assertFalse(monitored("keycloak", {}, states={"keycloak": "stopped"}))
        self.assertTrue(monitored("keycloak", {}, states={"keycloak": "running"}))

    def test_catalogue_status_silences(self):
        self.assertFalse(monitored("a", {}, statuses={"a": "disabled"}))
        self.assertFalse(monitored("a", {}, statuses={"a": "planned"}))
        self.assertTrue(monitored("a", {}, statuses={"a": "active"}))

    def test_default_is_monitored(self):
        self.assertTrue(monitored("unknown", {}))


class ReconcileFilesTest(unittest.TestCase):
    def _fixture(self, root: Path, *, keycloak_state: str, keycloak_enabled: bool) -> None:
        rules = root / "rules"
        scrape = root / "scrape"
        rules.mkdir()
        scrape.mkdir()
        # sentry rule starts enabled though the service is silenced via override -> drift.
        (rules / "sentry-kafka.rules.yml").write_text("groups: []\n")
        suffix = ".scrape.yml" if keycloak_enabled else ".scrape.disabled.yml"
        (scrape / f"keycloak{suffix}").write_text("scrape_configs: []\n")
        MODULE.KINDS = {
            "rules": (rules, ".rules.yml", ".rules.disabled.yml"),
            "scrapes": (scrape, ".scrape.yml", ".scrape.disabled.yml"),
        }
        MODULE.RELEVANCE = root / "relevance.yml"
        MODULE.RELEVANCE.write_text(yaml.safe_dump({"services": {
            "sentry": {"monitored": False, "rules": ["sentry-kafka"]},
            "keycloak": {"scrapes": ["keycloak"]},
        }}))
        MODULE.CUSTOM_APPS = root / "custom-apps.yml"
        MODULE.CUSTOM_APPS.write_text(yaml.safe_dump({"apps": [{"name": "keycloak", "state": keycloak_state}]}))
        MODULE.SERVICES = root / "services.json"
        MODULE.SERVICES.write_text(json.dumps({"services": []}))

    def test_check_flags_drift_then_apply_fixes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root, keycloak_state="stopped", keycloak_enabled=True)
            self.assertEqual(MODULE.main(["--check"]), 1)  # both should be silenced
            self.assertEqual(MODULE.main(["--apply"]), 0)
            self.assertTrue((root / "rules" / "sentry-kafka.rules.disabled.yml").exists())
            self.assertFalse((root / "rules" / "sentry-kafka.rules.yml").exists())
            self.assertTrue((root / "scrape" / "keycloak.scrape.disabled.yml").exists())
            self.assertEqual(MODULE.main(["--check"]), 0)

    def test_running_service_is_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root, keycloak_state="running", keycloak_enabled=False)
            self.assertEqual(MODULE.main(["--apply"]), 0)
            self.assertTrue((root / "scrape" / "keycloak.scrape.yml").exists())
            self.assertFalse((root / "scrape" / "keycloak.scrape.disabled.yml").exists())

    def test_missing_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root, keycloak_state="stopped", keycloak_enabled=True)
            (root / "scrape" / "keycloak.scrape.yml").unlink()  # now neither form exists
            with self.assertRaises(RuntimeError):
                MODULE.main(["--check"])


if __name__ == "__main__":
    unittest.main()
