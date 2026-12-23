"""TP-03 transactional writer on fixtures: atomicity, contention, interruption, loss."""
from __future__ import annotations

import fcntl
import os
import signal
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts/truenas"
sys.path.insert(0, str(SCRIPTS))
import operational_profile_state as state  # noqa: E402
import operational_profile_transition as writer  # noqa: E402

PLAN = "sha256:" + "a" * 64
PROFILES = ["core", "devsecops"]

# Fixtures belong to the test user, and one tmp_path cannot hold two devices.
PATCHES = """
import os, stat
def private_regular(info):
    return (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1)
state.private_regular = private_regular
writer.device = lambda path: str(path)
"""


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "private_regular", state.private_regular)
    monkeypatch.setattr(writer, "device", writer.device)
    exec(PATCHES, {"state": state, "writer": writer})  # noqa: S102 - constant above
    for name in ("pool", "etc"):
        (tmp_path / name).mkdir(mode=0o700)
    return tmp_path / "pool/state.json", tmp_path / "etc/enrolled", tmp_path / "lock"


def phase(host):
    return state.read_state(host[0], enrollment=host[1])["phase"]


def denied(host):
    """True when legacy mutations are refused, whatever the reason."""
    try:
        return phase(host) != "LEGACY"
    except (OSError, ValueError, RuntimeError):
        return True


def test_success_persists_private_state_and_marker(host):
    with writer.transition(*host, PROFILES, PLAN):
        assert phase(host) == "TRANSITION"
        assert host[1].exists()
    assert phase(host) == "ACTIVE"
    assert stat.S_IMODE(host[0].stat().st_mode) == 0o600
    assert [p.name for p in host[0].parent.iterdir()] == ["state.json"]


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_failed_work_is_failed_safe_and_final(host, error):
    def work():
        raise error("synthetic")

    with pytest.raises(error), writer.transition(*host, PROFILES, PLAN):
        work()
    assert phase(host) == "FAILED_SAFE"
    with pytest.raises(RuntimeError, match="FAILED_SAFE -> TRANSITION refused"):
        with writer.transition(*host, PROFILES, PLAN):
            pytest.fail("work ran from FAILED_SAFE")


def test_canonical_paths_refused_even_through_an_alias(host, tmp_path):
    alias = tmp_path / "alias"
    alias.symlink_to(state.ENROLLMENT)
    for paths in ((state.STATE, *host[1:]), (host[0], alias, host[2]), (*host[:2], state.LOCK)):
        with pytest.raises(RuntimeError, match="canonical"):
            with writer.transition(*paths, PROFILES, PLAN):
                pytest.fail("canonical path accepted")
    assert not host[2].exists()


def test_deception_cannot_become_active(host):
    with pytest.raises(RuntimeError, match="deception stays blocked"):
        with writer.transition(*host, ["deception"], PLAN):
            pass
    assert phase(host) == "FAILED_SAFE"


def test_unmounted_pool_refused_before_any_write(host, monkeypatch):
    monkeypatch.setattr(writer, "device", lambda path: 1)
    with pytest.raises(RuntimeError, match="pool not mounted"):
        with writer.transition(*host, PROFILES, PLAN):
            pytest.fail("work ran without its pool")
    assert not host[0].exists() and not host[1].exists()


def test_plan_cannot_change_during_transition(host):
    writer.write_state(*host[:2], "TRANSITION", PROFILES, PLAN)
    with pytest.raises(RuntimeError, match="approved plan"):
        writer.write_state(*host[:2], "ACTIVE", PROFILES, "sha256:" + "b" * 64)
    assert phase(host) == "TRANSITION"


@pytest.mark.parametrize("mode", [fcntl.LOCK_SH, fcntl.LOCK_EX])
def test_concurrent_holder_blocks_transition(host, mode):
    # A shared holder is a legacy mutation, an exclusive one another transition.
    fd = os.open(host[2], os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, mode)
        with pytest.raises(BlockingIOError), writer.transition(*host, PROFILES, PLAN):
            pytest.fail("work ran concurrently")
    finally:
        os.close(fd)
    assert not host[0].exists() and not host[1].exists()


def test_legacy_mutation_refused_during_transition(host, monkeypatch):
    monkeypatch.setattr(state, "LOCK", host[2])
    monkeypatch.setattr(writer, "refuse_canonical", lambda *paths: None)
    with writer.transition(*host, PROFILES, PLAN):
        with pytest.raises(BlockingIOError), state.legacy_mutation():
            pytest.fail("legacy mutation ran during a transition")


@pytest.mark.parametrize("lost", ["state", "marker"])
def test_losing_one_file_keeps_denying_and_blocks_new_transition(host, lost):
    # state: pool lost or replaced. marker: boot environment rollback.
    with writer.transition(*host, PROFILES, PLAN):
        pass
    host[0 if lost == "state" else 1].unlink()
    assert denied(host)
    with pytest.raises(RuntimeError), writer.transition(*host, PROFILES, PLAN):
        pytest.fail("transition ran on a damaged enrolment")


def test_residual_losing_both_files_returns_to_legacy(host):
    # Known gap, not an acceptance: why the marker storage must be qualified on
    # the real host before any enrolment (runbook, TP-03).
    with writer.transition(*host, PROFILES, PLAN):
        pass
    host[0].unlink()
    host[1].unlink()
    assert not denied(host)


def kill_at(host, step):
    """SIGKILL a real transition just before its Nth durable operation."""
    code = f"""
import sys
sys.path.insert(0, {str(SCRIPTS)!r})
from pathlib import Path
import signal
import operational_profile_state as state, operational_profile_transition as writer
{PATCHES}
count = 0
def counted(real):
    def call(*args, **kwargs):
        global count
        count += 1
        if count == {step}:
            os.kill(os.getpid(), signal.SIGKILL)
        return real(*args, **kwargs)
    return call
os.fsync, os.replace = counted(os.fsync), counted(os.replace)
with writer.transition(*map(Path, {[str(p) for p in host]!r}), {PROFILES!r}, {PLAN!r}):
    pass
"""
    return subprocess.run([sys.executable, "-c", code], capture_output=True,
                          text=True, timeout=30, check=False)


# Three writes (marker, TRANSITION, ACTIVE), each: fsync file, replace, fsync directory.
@pytest.mark.parametrize("step", range(1, 10))
def test_kill_at_every_durable_step_never_reopens_an_enrolled_host(host, step):
    result = kill_at(host, step)
    assert result.returncode == -signal.SIGKILL, result.stderr
    enrolled = step > 2
    assert host[1].exists() is enrolled
    assert denied(host) is enrolled
    if step > 5:
        assert phase(host) == ("ACTIVE" if step == 9 else "TRANSITION")
    if step in (1, 2):
        # Nothing was enrolled: a clean retry succeeds over the stale temporary file.
        with writer.transition(*host, PROFILES, PLAN):
            pass
        assert phase(host) == "ACTIVE"


def test_kill_steps_cover_the_whole_transition(host):
    result = kill_at(host, 10)
    assert result.returncode == 0, result.stderr
