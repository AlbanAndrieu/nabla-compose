"""Comportement des enseignements de la reprise TrueNAS 27 (13-14/12/2026)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "scripts/lib/common.sh"
REBOOT = ROOT / "scripts/truenas/reboot-homelab.sh"
RECONCILE = ROOT / "scripts/truenas/reconcile-reboot-resume.sh"
CHECK = ROOT / "scripts/truenas/check-homelab-services.sh"


def bash_function(path: Path, name: str) -> str:
    """Extrait une fonction bash de premier niveau (de « name() { » à « } »)."""
    match = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", path.read_text(encoding="utf-8"), re.S | re.M)
    assert match, name
    return match.group(0)


def run_bash(script: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
        check=False,
    )


class StartWaitTest(unittest.TestCase):
    def wait(self, app: str, overrides: str = "") -> str:
        result = run_bash(
            f'source "{COMMON}"; nabla_app_start_wait {app} 600',
            {"NABLA_APP_START_WAIT_OVERRIDES": overrides},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_versioned_defaults_cover_slow_apps_observed_after_reboot(self) -> None:
        self.assertEqual(self.wait("n8n"), "1500")
        self.assertEqual(self.wait("openclaw-gateway"), "900")
        self.assertEqual(self.wait("redis"), "600")

    def test_environment_override_wins_over_versioned_default(self) -> None:
        self.assertEqual(self.wait("n8n", "n8n=60"), "60")
        self.assertEqual(self.wait("redis", "redis=abc"), "600")

    def test_both_wave_runners_use_the_shared_helper(self) -> None:
        for path in (RECONCILE, ROOT / "scripts/truenas/restore-app-set.sh"):
            self.assertIn('nabla_app_start_wait "$1" "${APP_WAIT}"', path.read_text(encoding="utf-8"))


class HotfixChainTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "orchestrator-identity.txt").write_text("prep sha0\n", encoding="utf-8")
        self.function = bash_function(REBOOT, "validate_or_record_resume_bundle_identity")

    def record(self, identity: str, allow: bool = True) -> subprocess.CompletedProcess[str]:
        script = (
            'fail() { echo "FAIL: $*" >&2; exit 1; }\n'
            f'bundle_identity() {{ echo "{identity}"; }}\n'
            f'ALLOW_BUNDLE_HOTFIX={"true" if allow else "false"}\n'
            'HOTFIX_NOTE="test note"\n'
            f"{self.function}\n"
            f'validate_or_record_resume_bundle_identity "{self.tmp}"\n'
        )
        return run_bash(script)

    def chain(self) -> list[dict]:
        return json.loads((self.tmp / "resume-bundle-hotfix.json").read_text(encoding="utf-8"))["hotfixes"]

    def test_same_identity_needs_no_sidecar(self) -> None:
        self.assertEqual(self.record("prep sha0", allow=False).returncode, 0)
        self.assertFalse((self.tmp / "resume-bundle-hotfix.json").exists())

    def test_second_hotfix_appends_to_legacy_single_record(self) -> None:
        legacy = {"schemaVersion": 1, "preparedIdentity": "prep sha0", "resumeIdentity": "fix1 sha1"}
        (self.tmp / "resume-bundle-hotfix.json").write_text(json.dumps(legacy), encoding="utf-8")

        self.assertEqual(self.record("fix1 sha1", allow=False).returncode, 0)
        refused = self.record("fix2 sha2", allow=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("NABLA_REBOOT_ALLOW_BUNDLE_HOTFIX", refused.stderr)

        self.assertEqual(self.record("fix2 sha2").returncode, 0)
        self.assertEqual([h["resumeIdentity"] for h in self.chain()], ["fix1 sha1", "fix2 sha2"])
        self.assertEqual(self.record("fix2 sha2", allow=False).returncode, 0)
        self.assertEqual(len(self.chain()), 2)

    def test_chain_from_another_prepare_is_refused(self) -> None:
        foreign = {"hotfixes": [{"preparedIdentity": "other", "resumeIdentity": "fix1 sha1"}]}
        (self.tmp / "resume-bundle-hotfix.json").write_text(json.dumps(foreign), encoding="utf-8")
        result = self.record("fix1 sha1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("prepared identity", result.stderr)


class RestartUnhealthyTest(unittest.TestCase):
    def run_restart(self, enabled: str, unhealthy: str) -> tuple[subprocess.CompletedProcess[str], str]:
        tmp = Path(tempfile.mkdtemp())
        log = tmp / "docker.log"
        docker = tmp / "docker"
        docker.write_text(
            "#!/usr/bin/env bash\n"
            f'echo "$*" >>"{log}"\n'
            f'[[ "$1" == ps ]] && printf "%s" "{unhealthy}"\n'
            "exit 0\n",
            encoding="utf-8",
        )
        docker.chmod(0o755)
        gate = tmp / "gate.sh"
        gate.write_text("exit 0\n", encoding="utf-8")
        script = (
            f'RESTART_UNHEALTHY={enabled}\nHEALTH_GATE="{gate}"\n'
            "app_timeout() { echo 5; }\n"
            f"{bash_function(RECONCILE, 'restart_unhealthy_once')}\n"
            "restart_unhealthy_once langfuse\n"
        )
        result = run_bash(script, {"PATH": f"{tmp}:{os.environ['PATH']}"})
        return result, log.read_text(encoding="utf-8") if log.exists() else ""

    def test_unhealthy_container_gets_one_bounded_restart(self) -> None:
        result, calls = self.run_restart("true", "langfuse-worker\\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("RESTART langfuse unhealthy: langfuse-worker", result.stdout)
        self.assertIn("restart -t 60 langfuse-worker", calls)

    def test_no_restart_without_unhealthy_container_or_when_disabled(self) -> None:
        result, calls = self.run_restart("true", "")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("restart", calls)
        result, calls = self.run_restart("false", "langfuse-worker\\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, "")


class CheckGateTimeoutTest(unittest.TestCase):
    def test_each_probe_is_bounded(self) -> None:
        text = CHECK.read_text(encoding="utf-8")
        self.assertIn('timeout "${GATE_TIMEOUT}" "${@}"', text)
        self.assertIn("NABLA_CHECK_GATE_TIMEOUT_SECONDS", text)


if __name__ == "__main__":
    unittest.main()
