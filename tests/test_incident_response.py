"""Offline checks for scoped emergency snapshots and incident skill."""

import importlib.util
import json
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "incident_snapshot", ROOT / "scripts/truenas/incident-snapshot.py")
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_snapshot_plan_is_explicit_nonrecursive():
    items = mod.plan(["cpool/test", "cpool/vms/test"], "IR-1", "26")
    assert len(items) == 2
    for target, argv in items:
        assert target.endswith("@ir-IR-1")
        assert argv[:3] == ["midclt", "call", "zfs.resource.snapshot.create"]
        assert json.loads(argv[3])["recursive"] is False
    assert mod.plan(["cpool/test"], "IR-1", "25")[0][1][2] == "pool.snapshot.create"


@pytest.mark.parametrize("dataset", ["cpool", "cpool/../root", "cpool/test@old", "other/test"])
def test_snapshot_rejects_unsafe_scope(dataset):
    with pytest.raises(ValueError):
        mod.plan([dataset], "IR-1", "26")


def test_check_runs_nothing_and_apply_requires_ack():
    args = ["--dataset", "cpool/test", "--incident", "IR-1", "--api", "26"]
    with mock.patch.object(mod, "_run") as run:
        assert mod.main(args) == 0
        assert mod.main([*args, "--apply"]) == 2
    run.assert_not_called()


def test_snapshot_reuses_confirmed_existing_snapshot():
    actions = mod.plan(["cpool/test"], "IR-1", "26")
    with mock.patch.object(mod, "_run", side_effect=["cpool/test", "cpool/test@ir-IR-1",
                                                   "cpool/test@ir-IR-1"]) as run:
        assert mod.apply_plan(actions) == 0
    assert all(c.args[0][0] == "zfs" for c in run.call_args_list)


def test_skill_and_runbook_reference_canonical_switch():
    skill = (ROOT / ".agents/skills/homelab-incident-response/SKILL.md").read_text()
    runbook = (ROOT / "docs/runbooks/incident-response-kill-switch.md").read_text()
    assert "kill-switch.py check" in skill
    for phase in range(1, 5):
        assert f"Phase {phase}" in runbook
    for evidence in ("refresh", "offline", "snapshot", "YubiKey", "PARTIAL"):
        assert evidence in runbook
