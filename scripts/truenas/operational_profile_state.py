"""Persistent operational-profile guard; never writes the state nor activates a profile.

`run -- COMMAND` executes one legacy mutation under the shared lock, for callers
that reach this host over SSH and cannot hold the lock themselves.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import stat
import subprocess
from pathlib import Path

STATE = Path("/mnt/cpool/var/nabla/profiles/state.json")
# Independent, host-side deny latch: never store it on cpool or under /run.
# Its persistence across TrueNAS boot environments must be qualified before enrollment.
ENROLLMENT = Path("/etc/nabla-operational-profile-enrolled")
LOCK = Path("/run/nabla-operational-profile.lock")
MAX_STATE_BYTES = 65536
PHASES = {"TRANSITION", "ACTIVE", "FAILED_SAFE"}
PROFILES = {
    "core", "devsecops", "private-ai", "smart-home-security",
    "media", "maintenance", "eco-night", "deception",
}


def private_regular(info: os.stat_result) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == info.st_gid == 0
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_nlink == 1
    )


def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in profile state")
        result[key] = value
    return result


def read_state(path: Path, *, enrollment: Path | None = None) -> dict:
    """A missing runtime state is LEGACY only while not enrolled.

    Any object at the independent enrollment path is a deny latch, including
    malformed files, directories and dangling symlinks. No enrollment writer
    or activation command exists. Fixture paths never implicitly read the host.
    """
    if enrollment is None and path == STATE:
        enrollment = ENROLLMENT
    enrolled = False
    if enrollment is not None:
        try:
            enrollment.lstat()
            enrolled = True
        except FileNotFoundError:
            pass  # no enrolment marker on disk -> host not enrolled (enrolled stays False)
    try:
        info = path.lstat()
    except FileNotFoundError:
        if enrolled:
            raise RuntimeError("enrolled host has no profile state; legacy mutation blocked")
        return {"schemaVersion": 1, "phase": "LEGACY", "profiles": []}
    if not private_regular(info) or info.st_size > MAX_STATE_BYTES:
        raise ValueError("profile state must be a bounded root:root 0600 regular file")
    # NONBLOCK prevents a swapped FIFO from hanging the guard before fstat.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        current = os.fstat(handle.fileno())
        if (
            not private_regular(current)
            or current.st_size > MAX_STATE_BYTES
            or (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino)
        ):
            raise ValueError("invalid private profile state file")
        raw = handle.read(MAX_STATE_BYTES + 1)
        if len(raw) != current.st_size or len(raw) > MAX_STATE_BYTES:
            raise ValueError("profile state changed or exceeded its size bound")
    return validate_state(json.loads(raw, object_pairs_hook=reject_duplicate_keys))


def validate_state(data: object) -> dict:
    if not isinstance(data, dict) or type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
        raise ValueError("unsupported profile state schema")
    phase = data.get("phase")
    profiles = data.get("profiles")
    if not isinstance(phase, str) or phase not in PHASES or not isinstance(profiles, list) or not profiles:
        raise ValueError("invalid profile phase or selection")
    if any(not isinstance(name, str) or name not in PROFILES for name in profiles):
        raise ValueError("unknown profile in persisted selection")
    if len(set(profiles)) != len(profiles) or ("deception" in profiles and len(profiles) != 1):
        raise ValueError("invalid exclusive or duplicate profile selection")
    revision = data.get("planHash")
    if not isinstance(revision, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", revision):
        raise ValueError("profile state requires a plan hash")
    return {"schemaVersion": 1, "phase": phase, "profiles": sorted(profiles),
            "planHash": revision}


def require_legacy(path: Path = STATE) -> None:
    state = read_state(path)
    if state["phase"] != "LEGACY":
        raise RuntimeError(
            "operational profile state is managed; legacy mutation blocked "
            f"(phase={state['phase']})"
        )


@contextlib.contextmanager
def legacy_mutation():
    """Hold a shared guard throughout a legacy mutation.

    Future profile transitions must acquire the same lock exclusively.
    Shared locks permit existing nested recovery helpers; this does not
    serialize legacy actors with one another or cover direct middleware calls.
    """
    fd = os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not private_regular(info):
            raise RuntimeError("invalid operational profile lock")
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        require_legacy()
        yield
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "guard", "run"))
    parser.add_argument("argv", nargs="*", metavar="COMMAND", help="only after `run --`")
    parser.add_argument("--state", type=Path, default=STATE,
                        help="offline status fixture; not a runtime guard override")
    args = parser.parse_args()
    if args.command != "status" and args.state != STATE:
        parser.error(f"{args.command} must use the canonical state path")
    if bool(args.argv) != (args.command == "run"):
        parser.error("a command is required after `run --`, and only there")
    try:
        if args.command == "run":
            with legacy_mutation():
                return subprocess.run(args.argv, check=False).returncode
        if args.command == "guard":
            require_legacy()
        else:
            print(json.dumps(read_state(args.state), sort_keys=True))
    except (OSError, ValueError, RuntimeError) as exc:
        # Do not expose state-file contents or credentials.
        parser.exit(2, f"REFUSED: operational profile check failed ({type(exc).__name__})\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
