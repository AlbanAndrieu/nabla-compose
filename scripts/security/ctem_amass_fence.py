"""Cooperative Amass producer fence; no provisioning or state mutation."""

from __future__ import annotations

import argparse
import fcntl
import os
from pathlib import Path
import stat
import subprocess

OWNER_UID = 0
FENCE_GID = 10001
WORKER_FENCE = Path("/fence")
PRODUCERS = {"truenas", "workstation", "blocked"}


def validate_metadata(info: os.stat_result, mode: int, *, directory: bool = False) -> None:
    kind_ok = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if not kind_ok or info.st_uid != OWNER_UID or info.st_gid != FENCE_GID or stat.S_IMODE(info.st_mode) != mode:
        raise ValueError("unsafe Amass fence metadata")


def acquire(directory: Path, producer: str) -> int:
    """Hold the *same* precreated lock inode, then validate the selected producer.

    Both producers use POSIX byte-range locks (not flock, whose local and
    NFS semantics can differ). The owning process retains its descriptor
    until its workload finishes; lockf requires write access on both ends.
    Never create, truncate, replace, unlock explicitly, or alter the fence.
    """
    if producer not in PRODUCERS - {"blocked"}:
        raise ValueError("unknown Amass producer")
    dir_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    lock_fd = None
    try:
        validate_metadata(os.fstat(dir_fd), 0o750, directory=True)
        lock_fd = os.open("lock", os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        info = os.fstat(lock_fd)
        validate_metadata(info, 0o660)
        named = os.stat("lock", dir_fd=dir_fd, follow_symlinks=False)
        if not os.path.samestat(info, named):
            raise ValueError("lock inode mismatch")
        fcntl.lockf(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state_fd = os.open("producer", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        try:
            validate_metadata(os.fstat(state_fd), 0o440)
            if os.read(state_fd, 32) != (producer + "\n").encode("ascii"):
                raise ValueError("Amass producer is not selected")
        finally:
            os.close(state_fd)
        return lock_fd
    except (OSError, ValueError):
        if lock_fd is not None:
            os.close(lock_fd)
        raise
    finally:
        os.close(dir_fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    # Only the existing TrueNAS wrapper calls this CLI under its local lock.
    # The child is a fixed repository script; no caller-supplied command.
    try:
        fd = acquire(args.directory, "truenas")
    except (OSError, ValueError):
        print("CTEM_AMASS_FENCE_REFUSED")
        return 75
    try:
        return subprocess.run(
            ["/bin/bash", "/mnt/cpool/compose/nabla-compose/scripts/security/run-ctem-amass-truenas-worker.sh"],
            check=False,
            pass_fds=(9,),  # Preserve the already-held local TrueNAS lock in the worker.
        ).returncode
    except (OSError, ValueError):
        print("CTEM_AMASS_WORKER_REFUSED")
        return 75
    finally:
        os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
