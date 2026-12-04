"""Private, read-only cron contract review and guard parity; no middleware calls."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/audit-operational-profile-crons.py"
SPEC = importlib.util.spec_from_file_location("cron_review", SCRIPT)
assert SPEC and SPEC.loader
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class CronReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.specs = review.canonical_jobs()

    def row(self, name, identifier=1, **overrides):
        return {**self.specs[name], "id": identifier, **overrides}

    def report(self, rows):
        result = review.audit(rows, self.specs)
        self.assertIs(result["activationAllowed"], False)
        self.assertIs(result["runtimeVerified"], False)
        return result

    def by_name(self, result, name):
        return next(row for row in result["declared"] if row["name"] == name)

    def test_exact_contract_does_not_imply_runtime_acceptance(self):
        rows = [self.row(name, index) for index, name in enumerate(self.specs, 1)]
        report = self.report(rows)
        self.assertTrue(all(row["contractStatus"] == "MATCH" for row in report["declared"]))
        self.assertEqual(report["unknown"], [])
        self.assertRegex(report["contractRevision"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(report, self.report(list(reversed(rows))))
        self.assertIn("direct_api_ssh_and_kill_switch_disarm", report["remainingSurfaces"])

    def test_disabled_runtime_flag_is_not_inferred_from_desired_state(self):
        row = self.row("fastapi-rss-publish", enabled=False)
        found = self.by_name(self.report([row]), "fastapi-rss-publish")
        self.assertFalse(found["enabled"])
        self.assertEqual(found["contractStatus"], "MATCH")
        absent = self.by_name(self.report([row]), "nabla-hourly-sync")
        self.assertIsNone(absent["enabled"])
        self.assertEqual(absent["contractStatus"], "ABSENT_FROM_SNAPSHOT")

    def test_drift_and_unknown_redact_all_untrusted_strings(self):
        secret = "PRIVATE_SYNTHETIC_SECRET_SHOULD_NOT_APPEAR"
        drift = self.row("fastapi-rss-publish", command="echo " + secret, user=secret)
        unknown = self.row(
            "nabla-hourly-sync", 2, description=secret, command=secret, user=secret
        )
        result = self.report([drift, unknown])
        self.assertNotIn(secret, json.dumps(result))
        found = self.by_name(result, "fastapi-rss-publish")
        self.assertEqual(found["contractStatus"], "DRIFT")
        self.assertEqual(found["driftFields"], ["user", "command"])
        self.assertEqual(result["unknown"], [{"jobId": 2, "enabled": True}])

    def test_duplicate_description_and_invalid_id(self):
        row = self.row("nabla-night-window-start")
        result = self.report([row, {**row, "id": 2}])
        found = self.by_name(result, "nabla-night-window-start")
        self.assertEqual(found["contractStatus"], "DUPLICATE")
        self.assertEqual(found["jobIds"], [1, 2])
        self.assertIsNone(found["enabled"])
        for bad in ([row, row], [{**row, "id": True}], [{**row, "enabled": 1}], [{}], {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.report(bad)

    def test_safety_and_known_unguarded_actors_remain_visible(self):
        result = self.report([])
        for name, kind in (
            ("disk-temperature-guard", "SAFETY_REVIEW_REQUIRED"),
            ("nabla-hourly-sync", "UNGUARDED_REVIEW_REQUIRED"),
            ("nabla-fastapi-apprise-health-refresh", "UNGUARDED_REVIEW_REQUIRED"),
            ("fastapi-rss-publish", "EARLY_GUARD_IN_SOURCE"),
        ):
            self.assertEqual(self.by_name(result, name)["guardSource"], kind)

    def test_cli_rejects_duplicate_keys_and_invalid_snapshot_without_echo(self):
        path = self.directory / "snapshot.json"
        secret = "PRIVATE_SYNTHETIC_SECRET_SHOULD_NOT_APPEAR"
        for bad in (f'[{{"id":1,"id":2,"command":"{secret}"}}]', f'["{secret}"]', "{"):
            path.write_text(bad)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--cron-json", str(path)],
                capture_output=True, text=True, timeout=5, check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn(secret, result.stderr)

    def test_cli_emits_only_json_report(self):
        path = self.directory / "snapshot.json"
        path.write_text(json.dumps([self.row("fastapi-rss-publish")]))
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--cron-json", str(path)],
            capture_output=True, text=True, timeout=5, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), self.report([self.row("fastapi-rss-publish")]))

    def test_audit_guard_membership_matches_real_notifier_branch(self):
        # All commands are synthetic; a guard stub denies before any work.
        script = self.directory / "cron-notify.sh"
        script.write_bytes((SCRIPT.with_name("cron-notify.sh")).read_bytes())
        (self.directory / "operational-profile-guard.sh").write_text(
            "nabla_profile_guard_legacy_mutation() { return 2; }\n"
        )
        for name, spec in self.specs.items():
            with self.subTest(name=name):
                target = self.directory / f"ran-{name}"
                logs = self.directory / f"logs-{name}"
                result = subprocess.run(
                    ["bash", str(script), name, "--", "touch", str(target)],
                    env={
                        "PATH": "/usr/bin:/bin",
                        "NABLA_CRON_LOG_DIR": str(logs),
                        "NABLA_CRON_NOTIFY_ENV": str(self.directory / "absent"),
                    },
                    capture_output=True, text=True, timeout=5, check=False,
                )
                if name in review.EARLY_GUARDED:
                    self.assertIn(f"cron-notify.sh {name} -- ", spec["command"])
                    self.assertEqual(spec["user"], "root")
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertFalse(target.exists())
                    self.assertFalse(logs.exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
