"""Waiting contract of the pass triage and context budget of the root policy."""

import importlib.util
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location(
        "agent_pass_triage_wait", ROOT / "scripts/agent-pass-triage.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, 110.0), ("1500", 1500.0), ("99999", 1800.0), ("-1", 0.0)],
)
def test_wait_is_configurable_and_bounded(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("AGENT_PASS_WAIT", raising=False)
    else:
        monkeypatch.setenv("AGENT_PASS_WAIT", value)
    assert expected == load().WAIT


def test_dead_worker_does_not_consume_the_whole_wait(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT_PASS_WAIT", "20")
    module = load()
    popen = subprocess.Popen
    monkeypatch.setattr(
        module.subprocess, "Popen",
        lambda *_a, **_k: popen([sys.executable, "-c", ""]),
    )
    started = time.monotonic()
    assert module.resume(tmp_path, tmp_path / "state", "nabla-compose", "a" * 40) is None
    assert time.monotonic() - started < 10


def test_root_policy_stays_within_context_budget():
    # Loaded in every request of every session: move details to the playbook.
    assert len((ROOT / "AGENTS.md").read_bytes()) <= 7000
