"""Read-only persistent operational-profile guard; no activation or TrueNAS API."""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import stat
from pathlib import Path

STATE = Path("/mnt/cpool/var/nabla/profiles/state.json")
LOCK = Path("/run/nabla-operational-profile.lock")
PHASES = {"TRANSITION", "ACTIVE", "FAILED_SAFE"}
PROFILES = {
    "core", "devsecops", "private-ai", "smart-home-security",
    "media", "maintenance", "eco-night", "deception",
}


def read_state(path: Path) -> dict:
    """An absent state is legacy only during the pre-activation rollout.

    A present, invalid, inaccessible or symlink state must never be treated
    as legacy. No writer/activation command is provided in this increment.
    """
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {"schemaVersion": 1, "phase": "LEGACY", "profiles": []}
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise ValueError("profile state must be a root-owned private regular file")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "r", encoding="utf-8") as handle:
        current = os.fstat(handle.fileno())
        if (
            current.st_uid != 0
            or current.st_mode & 0o077
            or not stat.S_ISREG(current.st_mode)
            or current.st_size > 65536
        ):
            raise ValueError("invalid private profile state file")
        data = json.load(handle)
    return validate_state(data)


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
    fd = os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
            raise RuntimeError("invalid operational profile lock")
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        require_legacy()
        yield
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "guard"))
    parser.add_argument("--state", type=Path, default=STATE,
                        help="offline status fixture; not a runtime guard override")
    args = parser.parse_args()
    if args.command == "guard" and args.state != STATE:
        parser.error("guard must use the canonical state path")
    try:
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
