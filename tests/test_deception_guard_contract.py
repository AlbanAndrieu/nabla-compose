"""Offline deny-latch and scheduled-job guard regressions; no TrueNAS calls."""

from __future__ import annotations

import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import unittest.mock as mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/truenas"
SPEC = importlib.util.spec_from_file_location(
    "profile_state", SCRIPTS / "operational_profile_state.py"
)
assert SPEC and SPEC.loader
state = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(state)


class DenyLatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "state.json"
        self.marker = self.directory / "enrolled"

    def read(self):
        return state.read_state(self.path, enrollment=self.marker)

    def test_pre_enrollment_missing_state_is_legacy(self):
        self.assertEqual(self.read()["phase"], "LEGACY")

    def test_missing_state_denied_after_enrollment(self):
        self.marker.touch()
        with self.assertRaises(RuntimeError):
            self.read()

    def test_dangling_marker_is_still_a_deny_latch(self):
        self.marker.symlink_to(self.directory / "missing")
        with self.assertRaises(RuntimeError):
            self.read()

    def test_invalid_marker_directory_is_still_a_deny_latch(self):
        self.marker.mkdir()
        with self.assertRaises(RuntimeError):
            self.read()

    def test_enrollment_io_error_is_not_legacy(self):
        with mock.patch.object(Path, "lstat", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.read()

    def write(self, payload):
        self.path.write_bytes(payload)
        self.path.chmod(0o600)

    @unittest.skipUnless(os.geteuid() == 0 and os.getegid() == 0, "root fixture required")
    def test_managed_state_blocks_even_without_marker(self):
        self.write(json.dumps({
            "schemaVersion": 1, "phase": "FAILED_SAFE", "profiles": ["deception"],
            "planHash": "sha256:" + "a" * 64,
        }).encode())
        self.assertEqual(self.read()["phase"], "FAILED_SAFE")
        with self.assertRaises(RuntimeError):
            state.require_legacy(self.path)

    @unittest.skipUnless(os.geteuid() == 0 and os.getegid() == 0, "root fixture required")
    def test_duplicate_json_keys_and_oversized_state_rejected(self):
        for payload in (b'{"schemaVersion":1,"schemaVersion":1}', b"x" * 65537):
            with self.subTest(payload_size=len(payload)):
                self.write(payload)
                with self.assertRaises(ValueError):
                    self.read()

    @unittest.skipUnless(os.geteuid() == 0 and os.getegid() == 0, "root fixture required")
    def test_hardlinked_or_wrong_mode_state_rejected(self):
        self.write(b"{}")
        self.path.chmod(0o400)
        with self.assertRaises(ValueError):
            self.read()
        self.path.chmod(0o600)
        os.link(self.path, self.directory / "alias")
        with self.assertRaises(ValueError):
            self.read()

    def test_fifo_rejected_without_opening(self):
        os.mkfifo(self.path, 0o600)
        with self.assertRaises(ValueError):
            self.read()

    @unittest.skipUnless(os.geteuid() == 0 and os.getegid() == 0, "root fixture required")
    def test_exclusive_lock_refuses_legacy_before_callback(self):
        lock = self.directory / "lock"
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with mock.patch.object(state, "LOCK", lock), mock.patch.object(
                state, "require_legacy"
            ) as check:
                with self.assertRaises(BlockingIOError), state.legacy_mutation():
                    self.fail("mutation entered while exclusive lock was held")
                check.assert_not_called()
        finally:
            os.close(fd)

    @unittest.skipUnless(os.geteuid() == 0 and os.getegid() == 0, "root fixture required")
    def test_legacy_holds_shared_lock_until_callback_finishes(self):
        lock = self.directory / "lock"
        with mock.patch.object(state, "LOCK", lock), mock.patch.object(
            state, "require_legacy"
        ):
            with state.legacy_mutation():
                fd = os.open(lock, os.O_RDWR)
                try:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.close(fd)
            fd = os.open(lock, os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)

    def test_guarded_cron_refuses_before_work_or_notification(self):
        # A stub denies admission; no cron, notifier, credential or socket exists.
        script = self.directory / "cron-notify.sh"
        script.write_bytes((SCRIPTS / script.name).read_bytes())
        (self.directory / "operational-profile-guard.sh").write_text(
            "nabla_profile_guard_legacy_mutation() { return 2; }\n"
        )
        target = self.directory / "executed"
        logs = self.directory / "logs"
        for name in (
            "fastapi-rss-publish", "nabla-postgresbackup",
            "nabla-postgresbackup-sentry-monthly", "nabla-postgresbackup-sentry-yearly",
        ):
            with self.subTest(name=name):
                result = subprocess.run(
                    ["bash", str(script), name, "--", "touch", str(target)],
                    env={"PATH": "/usr/bin:/bin", "NABLA_CRON_LOG_DIR": str(logs)},
                    capture_output=True, text=True, timeout=5, check=False,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("profile guard blocked scheduled job", result.stderr)
                self.assertFalse(target.exists())
                self.assertFalse(logs.exists())

    def test_planner_refuses_deception_even_if_policy_flags_are_overridden(self):
        apps = self.directory / "apps.json"
        apps.write_text("[]")
        policy = json.loads((ROOT / "config/truenas/operational-profiles.json").read_text())
        policy["profiles"]["deception"] = {
            "rootEntityRefs": policy["profiles"]["core"]["rootEntityRefs"],
            "blocked": False,
            "exclusive": False,
        }
        override = self.directory / "profiles.json"
        override.write_text(json.dumps(policy))
        inventory = ROOT / "catalog/generated/operator-inventory.json"
        for selection in ("deception", "core,deception"):
            with self.subTest(selection=selection):
                result = subprocess.run(
                    [
                        sys.executable, str(SCRIPTS / "plan-app-lifecycle-order.py"),
                        "--apps", str(apps), "--services", str(inventory),
                        "--topology", str(inventory), "--states", "__NONE__",
                        "--profile", selection, "--profiles-file", str(override),
                    ],
                    capture_output=True, text=True, timeout=5, check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("independent security gates", result.stderr)
                self.assertFalse(result.stdout)

    def test_deception_remains_exclusive_blocked_and_rootless(self):
        policy = json.loads((ROOT / "config/truenas/operational-profiles.json").read_text())
        profile = policy["profiles"]["deception"]
        self.assertIs(profile["blocked"], True)
        self.assertIs(profile["exclusive"], True)
        self.assertEqual(profile["rootEntityRefs"], [])


if __name__ == "__main__":
    unittest.main()
