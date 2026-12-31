"""Contract of the thin PT-01 transport; no service, credentials, install or network."""

# ruff: noqa: S603, S607
# All subprocesses are fixed test commands against temporary fixtures.
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "scripts/agent-pass-routing.sh").is_file())
TRANSPORT = ROOT / "scripts/agent-pass-routing.sh"


class CanonicalTransport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work / "nabla-openclaw"
        self.source.mkdir()
        self.clone = self.work / "consumer"
        self.clone.mkdir()
        self.calls = self.work / "calls.json"
        self.env = {**os.environ, "PASS_ROUTING_OPENCLAW_ROOT": str(self.source), "CALLS": str(self.calls), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        self.git("init", "-q")
        self.git("config", "user.name", "fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("remote", "add", "origin", "https://github.com/AlbanAndrieu/nabla-openclaw.git")
        coder = self.source / "scripts/coder"
        coder.mkdir(parents=True)
        for name in ("devbox-pass-triage.py", "pass-routing-execute.py"):
            (coder / name).write_text(
                "import json, os, sys\nfrom pathlib import Path\n"
                "Path(os.environ['CALLS']).write_text(json.dumps(sys.argv))\n"
                "print(json.dumps({'schema':'pass-routing/v1','type':'IDLE'}))\n"
                "sys.exit(int(os.environ.get('FIXTURE_RC', 0)))\n"
            )
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.env["PASS_ROUTING_OPENCLAW_SHA"] = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.source), *args], env=self.env, text=True).strip()

    def invoke(self, mode="plan", lane="maintenance"):
        return subprocess.run(["bash", str(TRANSPORT), mode, str(self.clone), lane], env=self.env, capture_output=True, text=True, timeout=15, check=False)

    def test_plan_is_forwarded_without_model_or_publication(self):
        response = self.invoke()
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(json.loads(response.stdout)["schema"], "pass-routing/v1")
        args = json.loads(self.calls.read_text())
        self.assertEqual(Path(args[0]).name, "devbox-pass-triage.py")
        self.assertEqual(args[1:], ["start", "--root", str(self.clone), "--lane", "maintenance", "--json"])

    def test_execution_and_dry_run_have_single_canonical_target(self):
        for mode, tail in (("dry-run", ["--dry-run"]), ("execute", [])):
            with self.subTest(mode=mode):
                response = self.invoke(mode, "delivery")
                self.assertEqual(response.returncode, 0, response.stderr)
                args = json.loads(self.calls.read_text())
                self.assertEqual(Path(args[0]).name, "pass-routing-execute.py")
                self.assertEqual(args[1:], [str(self.clone), "--lane", "delivery", *tail])

    def test_worker_refusals_preserve_evidence_without_legacy_fallback(self):
        # Fixtures de transport uniquement : aucun worker réel ni appel LiteLLM.
        fixtures = json.loads((ROOT / "tests/fixtures/openhands/routing-refusals.json").read_text())
        executor = self.source / "scripts/coder/pass-routing-execute.py"
        executor.write_text(
            "import json, os, sys\nfrom pathlib import Path\n"
            "fixture = json.loads(os.environ['WORKER_REFUSAL'])\n"
            "Path(os.environ['CALLS']).write_text(json.dumps(sys.argv))\n"
            "sys.stdout.write(fixture['stdout'])\n"
            "sys.stderr.write(fixture['stderr'])\n"
            "sys.exit(fixture['exit_code'])\n"
        )
        self.git("add", "scripts/coder/pass-routing-execute.py")
        self.git("commit", "-qm", "fixture: refus du worker simulé")
        sha = self.git("rev-parse", "HEAD")
        self.env["PASS_ROUTING_OPENCLAW_SHA"] = sha
        scripts = self.clone / "scripts"
        scripts.mkdir()
        (scripts / "agent-pass-routing.sh").write_text(TRANSPORT.read_text())
        marker = self.work / "legacy-called"
        # Le chemin v1 doit sortir avant toute invocation du triage legacy.
        (scripts / "agent-pass-triage.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).touch()\nraise SystemExit(99)\n"
        )
        ops = self.work / "ops"
        for fixture in fixtures:
            for mode in ("execute", "dry-run"):
                with self.subTest(refusal=fixture["name"], mode=mode):
                    self.calls.unlink(missing_ok=True)
                    result = subprocess.run(
                        ["bash", str(ROOT / "scripts/agent-pass-gate.sh"), str(self.clone)],
                        env={**self.env, "AGENT_PASS_ROUTING": "v1",
                             "AGENT_PASS_LANE": "delivery", "AGENT_PASS_OPS_DIR": str(ops),
                             "AGENT_PASS_DRY_RUN": "1" if mode == "dry-run" else "0",
                             "WORKER_REFUSAL": json.dumps(fixture)},
                        capture_output=True, text=True, timeout=15, check=False,
                    )
                    self.assertEqual(result.returncode, fixture["exit_code"], result.stderr)
                    self.assertEqual(result.stdout, fixture["stdout"])
                    self.assertEqual(result.stderr, f"PASS_ROUTING_SOURCE_SHA={sha}\n" + fixture["stderr"])
                    args = json.loads(self.calls.read_text())
                    self.assertEqual(Path(args[0]), executor)
                    self.assertEqual(args[1:], [str(self.clone), "--lane", "delivery"]
                                     + (["--dry-run"] if mode == "dry-run" else []))
                    self.assertFalse(marker.exists())
                    self.assertFalse(ops.exists())

    def test_refusals_never_execute_or_fallback(self):
        self.env["PASS_ROUTING_OPENCLAW_SHA"] = "0" * 40
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn("NOT_RUN", result.stderr)
        self.assertFalse(self.calls.exists())
        self.env["PASS_ROUTING_OPENCLAW_SHA"] = self.git("rev-parse", "HEAD")
        (self.source / "scripts/coder/devbox-pass-triage.py").write_text("raise SystemExit(99)\n")
        self.assertEqual(self.invoke().returncode, 2)
        self.assertFalse(self.calls.exists())
        self.git("restore", "scripts/coder/devbox-pass-triage.py")
        self.git("remote", "set-url", "origin", "https://github.com/other/nabla-openclaw.git")
        self.assertEqual(self.invoke().returncode, 2)
        self.assertFalse(self.calls.exists())

    def test_native_cli_route_and_legacy_writer_refusal(self):
        cli = ROOT / "scripts/agent-pass-triage.py"
        root_arg = ["--repo-root", str(ROOT)]
        env = {**self.env, "AGENT_PASS_ROUTING": "v1"}
        plan = subprocess.run(
            [sys.executable, str(cli), "route", *root_arg, "--lane", "delivery"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        check=False,
        )
        self.assertEqual(plan.returncode, 0, plan.stderr)
        self.assertEqual(json.loads(plan.stdout)["schema"], "pass-routing/v1")
        self.calls.unlink()
        refused = subprocess.run(
            [sys.executable, str(cli), "start", *root_arg],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        check=False,
        )
        self.assertEqual(refused.returncode, 2)
        self.assertIn("LEGACY_WRITER_REFUSED", refused.stderr)
        self.assertFalse(self.calls.exists())

    def test_invalid_lane_and_canonical_failure(self):
        self.assertEqual(self.invoke(lane="other").returncode, 2)
        self.assertFalse(self.calls.exists())
        self.env["FIXTURE_RC"] = "17"
        self.assertEqual(self.invoke().returncode, 17)
        self.assertTrue(self.calls.exists())


def test_v1_legacy_launcher_refuses_before_kubectl(tmp_path):
    task = tmp_path / "task.txt"
    task.write_text("fixture")
    fake = tmp_path / "kubectl"
    marker = tmp_path / "called"
    fake.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 99\n")
    fake.chmod(0o755)
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/talos/start-openhands-task.sh"), str(task)],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "OPENHANDS_ROUTING_V1": "1"},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 2 and "route_refused" in result.stderr
    assert not marker.exists()


def test_v1_gate_delegates_before_legacy_state(tmp_path):
    root = tmp_path / "nabla-compose"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts/agent-pass-routing.sh").write_text('printf "%s\\n" "$@"\nexit 17\n')
    ops = tmp_path / "ops"
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/agent-pass-gate.sh"), str(root)],
        env={**os.environ, "AGENT_PASS_ROUTING": "v1", "AGENT_PASS_DRY_RUN": "1", "AGENT_PASS_LANE": "delivery", "AGENT_PASS_OPS_DIR": str(ops)},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 17
    assert result.stdout.splitlines() == ["dry-run", str(root), "delivery"]
    assert not ops.exists()


def test_direct_aliases_and_budget_scope_are_strict():
    import yaml  # noqa: PLC0415 — keep the stdlib-only offline gate independent of PyYAML.

    config = yaml.safe_load((ROOT / "apps/litellm/config.yaml").read_text())
    routes = {route["model_name"]: route["litellm_params"] for route in config["model_list"]}
    chains = {k: v for row in config["litellm_settings"]["fallbacks"] for k, v in row.items()}
    for alias, backend in (("gpt-4.1-code", "openai/gpt-4.1"), ("gpt-6-astra", "openai/gpt-6-astra")):
        assert routes[alias]["model"] == backend
        assert routes[alias]["extra_body"]["disable_fallbacks"] is True
        assert chains[alias] == []
    assert config["general_settings"]["enforce_fallback_model_access"] is True
    keys = json.loads((ROOT / "config/litellm/app-keys.json").read_text())["keys"]
    key = next(k for k in keys if k["alias"] == "openhands-pass")
    assert set(key["models"]) == {"coder", "coder-small", "gpt-6-astra", "gpt-4.1-code"}
    assert (key["maxBudgetUsd"], key["budgetDuration"]) == (20, "7d")
    # Legacy groups still own their fallback chains; no direct alias can silently change type.
    assert chains["coder"] == ["gpt-6-astra", "gpt-4.1-code", "coder-small"]
