"""Fail-closed, offline contracts for the workstation Big Bang tooling workflow."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/maintenance/stage-bigbang-tooling.py"


def test_tooling_script_is_read_only_in_check_mode() -> None:
    output = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert output.returncode == 0, output.stderr
    assert "LOCK_GENERATION_NOT_RUN" in output.stdout


def test_tooling_script_requires_explicit_workstation_for_mutation() -> None:
    import os

    env = dict(os.environ)
    env.pop("AGENT_EXECUTION_MODE", None)
    output = subprocess.run(
        [sys.executable, str(SCRIPT), "--apply"],
        cwd=ROOT, capture_output=True, text=True, env=env, check=False,
    )
    assert output.returncode == 2
    assert "AGENT_EXECUTION_MODE=workstation" in output.stderr


def test_tooling_script_regenerates_both_locks_and_never_fabricates_digests() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    for marker in ('["mise", "lock"]', '"--package-lock-only"', '"--ignore-scripts"',
                   '"mise.lock"', '"package-lock.json"', '"2.6.10"',
                   "AGENT_EXECUTION_MODE", "--porcelain",
                   "write_bytes(value)"):
        assert marker in source
    assert "curl " not in source
    assert "subprocess.run([\"sudo\"" not in source


def test_generated_dagger_and_biome_contracts_are_preserved() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    for marker in ("DAGGER_STABLE", "BIOME_VERSION", "0.21.12", "1.59.0",
                   "0.13.13", "1.2.4"):
        assert marker in source
    assert "tests/test_dagger_agent_contract.py" in source
