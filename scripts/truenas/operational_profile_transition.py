"""Transactional writer for managed operational profiles (TP-03), fixtures only.

Library without CLI. The canonical state, marker and lock paths are refused
until TP-06/07 are received: this module cannot enrol or activate a host.

Order: exclusive lock -> pool check -> deny marker -> TRANSITION -> work ->
ACTIVE. Each step is durable before the next one, so an interruption anywhere
leaves either the untouched pre-enrolment host or a state that denies legacy
mutations. A failure ends in FAILED_SAFE, which has no exit here.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import stat
from collections.abc import Iterator
from pathlib import Path

import operational_profile_state as state

ALLOWED = {
    "LEGACY": {"TRANSITION"},
    "TRANSITION": {"ACTIVE", "FAILED_SAFE"},
    "ACTIVE": {"TRANSITION"},
    "FAILED_SAFE": set(),
}


def refuse_canonical(*paths: Path) -> None:
    """Compare resolved paths: an alias or symlink must not reach the host files."""
    canonical = {p.resolve() for p in (state.STATE, state.ENROLLMENT, state.LOCK)}
    if any(path.resolve() in canonical for path in paths):
        raise RuntimeError("canonical profile paths are blocked until TP-06/07 are received")


@contextlib.contextmanager
def exclusive_lock(lock: Path) -> Iterator[None]:
    """Exclude every legacy mutation (shared holders) and any other transition."""
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not state.private_regular(os.fstat(fd)):
            raise RuntimeError("invalid operational profile lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def device(path: Path) -> int:
    return path.stat().st_dev


def require_pool(state_path: Path, marker: Path) -> None:
    """An unmounted pool would silently put the state in the boot environment."""
    if device(state_path.parent) == device(marker.parent):
        raise RuntimeError("profile state and deny marker share a device; pool not mounted")


def write_private(path: Path, payload: bytes) -> None:
    """Replace path atomically and durably. The caller holds the exclusive lock."""
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if stat.S_IMODE(os.fstat(directory).st_mode) & 0o022:
            raise ValueError("profile directory must not be group or world writable")
        temporary = f".{path.name}.tmp"
        # Left by an interrupted writer; the exclusive lock proves it is stale.
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=directory)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)  # an inherited ACL or umask can alter it
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        os.close(directory)


def write_state(path: Path, marker: Path, phase: str, profiles: list[str], plan_hash: str) -> None:
    """Persist one allowed phase change; the caller holds the exclusive lock."""
    refuse_canonical(path, marker)
    record = state.validate_state(
        {"schemaVersion": 1, "phase": phase, "profiles": profiles, "planHash": plan_hash})
    current = state.read_state(path, enrollment=marker)
    if current["phase"] != "LEGACY" and not os.path.lexists(marker):
        # Boot environment rollback or reinstall: only an approved recovery may re-enrol.
        raise RuntimeError("managed state without its deny marker")
    if phase not in ALLOWED[current["phase"]]:
        raise RuntimeError(f"phase change {current['phase']} -> {phase} refused")
    if current["phase"] == "TRANSITION" and (
        (current["profiles"], current["planHash"]) != (record["profiles"], record["planHash"])
    ):
        raise RuntimeError("transition must finish with the approved plan")
    if phase == "ACTIVE" and "deception" in record["profiles"]:
        raise RuntimeError("deception stays blocked until its security gates are received")
    require_pool(path, marker)
    if current["phase"] == "LEGACY":
        # Marker first: losing the state from here on denies instead of LEGACY.
        write_private(marker, b"enrolled\n")
    write_private(path, json.dumps(record, sort_keys=True).encode() + b"\n")
    if state.read_state(path, enrollment=marker) != record:
        raise RuntimeError("persisted profile state differs from the requested one")


@contextlib.contextmanager
def transition(path: Path, marker: Path, lock: Path, profiles: list[str],
               plan_hash: str) -> Iterator[None]:
    """Run approved work under the exclusive lock; any failure ends in FAILED_SAFE.

    An earlier interrupted TRANSITION or a FAILED_SAFE state is refused: only an
    approved recovery procedure, not delivered here, may leave them.
    """
    refuse_canonical(path, marker, lock)
    with exclusive_lock(lock):
        write_state(path, marker, "TRANSITION", profiles, plan_hash)
        try:
            yield
            write_state(path, marker, "ACTIVE", profiles, plan_hash)
        except BaseException:
            write_state(path, marker, "FAILED_SAFE", profiles, plan_hash)
            raise
