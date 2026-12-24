"""Offline profile state contracts, with no middleware calls."""
from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "operational_profile_state", ROOT / "scripts/truenas/operational_profile_state.py"
)
assert SPEC and SPEC.loader
state = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(state)


def fixture(phase="ACTIVE", profiles=None):
    return {
        "schemaVersion": 1,
        "phase": phase,
        "profiles": ["core", "devsecops"] if profiles is None else profiles,
        "planHash": "sha256:" + "a" * 64,
    }


def test_missing_state_legacy_before_rollout(tmp_path):
    path = tmp_path / "not-installed.json"
    assert state.read_state(path)["phase"] == "LEGACY"
    state.require_legacy(path)


@pytest.mark.parametrize("phase", ["ACTIVE", "TRANSITION", "FAILED_SAFE"])
def test_managed_phases_block_legacy_mutations(monkeypatch, phase):
    record = state.validate_state(fixture(phase))
    monkeypatch.setattr(state, "read_state", lambda path: record)
    with pytest.raises(RuntimeError, match="legacy mutation blocked"):
        state.require_legacy()


@pytest.mark.parametrize("profiles", [
    [], ["unknown"], ["deception", "core"], ["core", "core"], [None],
])
def test_invalid_profile_selection(profiles):
    with pytest.raises(ValueError):
        state.validate_state(fixture(profiles=profiles))


def test_deception_exclusive_state_never_enables_legacy():
    result = state.validate_state(fixture(profiles=["deception"]))
    assert result["phase"] == "ACTIVE"
    assert result["profiles"] == ["deception"]


@pytest.mark.parametrize("field,value", [
    ("schemaVersion", True), ("schemaVersion", 2),
    ("phase", "LEGACY"), ("phase", []), ("planHash", "bad"),
])
def test_invalid_state_rejected(field, value):
    record = fixture()
    record[field] = value
    with pytest.raises(ValueError):
        state.validate_state(record)


def test_symlink_and_public_file_refused(tmp_path):
    target = tmp_path / "state.json"
    target.write_text("{}")
    target.chmod(0o644)
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(ValueError):
        state.read_state(link)
    with pytest.raises(ValueError):
        state.read_state(target)


def test_main_mutators_reference_common_guard():
    scripts = ROOT / "scripts/truenas"
    for filename in (
        "restore-optional-apps.sh", "restore-app-set.sh", "reboot-homelab.sh",
        "recovery-reboot-homelab.sh", "reconcile-reboot-resume.sh", "clamav-scan.sh",
    ):
        assert "nabla_profile_guard_legacy_mutation" in (scripts / filename).read_text()
    assert "with legacy_mutation()" in (scripts / "reconcile-custom-apps.py").read_text()
    bundle = (scripts / "materialize-reboot-bundle.sh").read_text()
    assert "scripts/truenas/operational_profile_state.py" in bundle
    assert "scripts/truenas/operational-profile-guard.sh" in bundle


@pytest.mark.parametrize(("phase", "active"), [
    ("PREPARING", True), ("PREPARED", True), ("RESUMED", True), ("VERIFIED", False), (None, False),
])
def test_scheduled_jobs_skip_during_reboot_transaction(tmp_path, phase, active):
    # 14/12/2026 : la fenêtre de nuit a démarré 5 Apps hors manifeste en pleine reprise.
    guard = ROOT / "scripts/truenas/operational-profile-guard.sh"
    if phase:
        tx = tmp_path / "tx"
        tx.mkdir()
        (tx / "phase").write_text(phase + "\n")
        (tmp_path / "latest").write_text(f"{tx}\n")
    result = subprocess.run(
        ["bash", "-c", f'source "{guard}"; nabla_reboot_transaction_active'],
        env={**os.environ, "NABLA_REBOOT_STATE_ROOT": str(tmp_path)},
        capture_output=True, text=True, check=False)
    assert (result.returncode == 0) is active
    for name in ("restore-optional-apps.sh", "clamav-scan.sh"):
        assert "nabla_reboot_transaction_active" in (ROOT / "scripts/truenas" / name).read_text()


@pytest.mark.parametrize(("accepted", "rebooted", "active"), [
    (True, True, False), (True, False, True), (False, True, True),
])
def test_accepted_deferred_reboot_releases_scheduled_jobs(tmp_path, accepted, rebooted, active):
    # 18-21/12/2026 : PREPARED + --accept-deferred ne peut jamais devenir VERIFIED.
    guard = ROOT / "scripts/truenas/operational-profile-guard.sh"
    tx = tmp_path / "tx"
    tx.mkdir()
    (tx / "phase").write_text("PREPARED\n")
    (tx / "boot-id-before").write_text("before\n")
    if accepted:
        (tx / "operator-acceptance.json").write_text("{}")
    (tmp_path / "latest").write_text(f"{tx}\n")
    boot = tmp_path / "boot_id"
    boot.write_text("after\n" if rebooted else "before\n")
    result = subprocess.run(
        ["bash", "-c", f'source "{guard}"; nabla_reboot_transaction_active'],
        env={**os.environ, "NABLA_REBOOT_STATE_ROOT": str(tmp_path), "NABLA_BOOT_ID_FILE": str(boot)},
        capture_output=True, text=True, check=False)
    assert (result.returncode == 0) is active


@pytest.mark.parametrize("phase", ["LEGACY", "ACTIVE", "FAILED_SAFE"])
def test_run_executes_only_under_the_guard(monkeypatch, tmp_path, phase):
    record = {"phase": "LEGACY"} if phase == "LEGACY" else state.validate_state(fixture(phase))
    called = tmp_path / "called"
    script = f'touch "{called}"; exit 7'
    monkeypatch.setattr(state, "read_state", lambda path: record)
    monkeypatch.setattr(state, "LOCK", tmp_path / "lock")
    monkeypatch.setattr(state, "private_regular", lambda info: True)
    monkeypatch.setattr("sys.argv", ["state", "run", "--", "sh", "-c", script])
    if phase == "LEGACY":
        assert state.main() == 7  # the exit status of the command, not of the guard
        assert called.exists()
        return
    with pytest.raises(SystemExit) as refused:
        state.main()
    assert refused.value.code == 2 and not called.exists()


@pytest.mark.parametrize("argv", [["run"], ["guard", "true"], ["status", "true"],
                                  ["run", "--state", "/tmp/x", "--", "true"]])
def test_run_needs_a_command_and_the_canonical_state(monkeypatch, argv):
    monkeypatch.setattr("sys.argv", ["state", *argv])
    monkeypatch.setattr(state, "legacy_mutation", lambda: pytest.fail("reached"))
    with pytest.raises(SystemExit) as refused:
        state.main()
    assert refused.value.code == 2
