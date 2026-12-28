#!/usr/bin/env python3
"""Prepare private TrueNAS report directories; --check is offline and read-only."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import pwd
import stat

OPS = Path("/mnt/cpool/nabla-ops")
FASTAPI_UID = 999  # FastAPI production Dockerfile USER 999:999.


def _validate_dir_mode(mode: int, *, traversal_only: bool = False) -> None:
    """Allow only private directories or explicit traverse-only parents."""
    if traversal_only:
        if mode != 0o711:
            raise ValueError("report parent must permit traversal, not listing")
        return
    if mode not in {0o700, 0o750}:
        raise ValueError("report directory must be private or service-group readable")


def _open_parent(path: Path) -> int:
    """Open every ancestor without following symlinks; caller owns the returned fd."""
    if not path.is_absolute() or path.name in {"", ".", ".."} or ".." in path.parts:
        raise ValueError("absolute report directory required")
    # O_PATH: ancestors are 0711, so traversal must be enough; symlinks are still refused.
    flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _matches(info: os.stat_result, uid: int, gid: int, mode: int) -> bool:
    return stat.S_ISDIR(info.st_mode) and info.st_uid == uid and info.st_gid == gid and stat.S_IMODE(info.st_mode) == mode


def prepare_dir(path: Path, uid: int, gid: int, mode: int, *, traversal_only: bool = False) -> None:
    """Apply the validated directory policy to an inode, never a path or a regular file."""
    _validate_dir_mode(mode, traversal_only=traversal_only)
    parent_fd = _open_parent(path)
    try:
        try:
            os.mkdir(path.name, mode=0o700, dir_fd=parent_fd)
        except FileExistsError:
            created = False  # Existing entries are validated before any change.
        else:
            created = True
        fd = os.open(path.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
        try:
            info = os.fstat(fd)
            if not created and _matches(info, uid, gid, mode):
                return
            # Docker can create an empty root-owned bind mount before the producer.
            # Do not adopt a nonempty directory, and never broaden file permissions.
            expected_owner = os.geteuid() if created else 0
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != expected_owner or (not created and info.st_mode & 0o022) or os.listdir(fd):
                raise ValueError("report directory ownership or permissions need review")
            # Inherited TrueNAS ACLs may override mkdir mode. Restrict the verified
            # directory before reassignment, then apply only the allowlisted mode.
            os.fchmod(fd, 0o700)
            os.fchown(fd, uid, gid)
            os.fchmod(fd, mode)
            current = os.fstat(fd)
            named = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
            if (named.st_dev, named.st_ino) != (current.st_dev, current.st_ino):
                raise ValueError("report directory was replaced during preparation")
            if not _matches(current, uid, gid, mode):
                raise ValueError("report directory policy did not converge")
        finally:
            os.close(fd)
    finally:
        os.close(parent_fd)


def prepare_base() -> None:
    for path in (OPS, OPS / "reports", OPS / "logs", OPS / "logs/cron"):
        prepare_dir(path, 0, 0, 0o711, traversal_only=True)


def prepare_ctem() -> None:
    prepare_base()
    prepare_dir(OPS / "reports/ctem", 0, 0, 0o700)
    prepare_dir(OPS / "reports/ctem/amass", 0, 0, 0o700)
    for name in ("external", "mail"):
        prepare_dir(OPS / "reports/ctem/amass" / name, 0, 0, 0o700)
    prepare_dir(OPS / "reports/fastapi-ctem", 0, FASTAPI_UID, 0o750)


def prepare_all() -> None:
    prepare_ctem()
    user = pwd.getpwnam("albandrieu")
    for name in ("scans", "sbom"):
        prepare_dir(OPS / "reports" / name, user.pw_uid, user.pw_gid, 0o700)
    for name in ("prowler", "clamav"):
        prepare_dir(OPS / "reports" / name, 0, 0, 0o700)
    prepare_dir(OPS / "reports/fastapi-audit", 0, FASTAPI_UID, 0o750)
    prepare_dir(OPS / "logs/cron/root", 0, 0, 0o700)
    prepare_dir(OPS / "logs/cron/albandrieu", user.pw_uid, user.pw_gid, 0o700)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.check:
        print(f"NABLA_OPS_REPORTS_CONTRACT_OK {OPS}/reports; no filesystem mutation")
        return 0
    if os.geteuid() != 0:
        raise ValueError("TrueNAS root required")
    prepare_all()
    print("NABLA_OPS_REPORTS_READY; no scans, imports or service changes")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError):
        raise SystemExit("NABLA_OPS_REPORTS_REFUSED") from None
