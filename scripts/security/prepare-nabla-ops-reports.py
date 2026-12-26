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


def prepare_dir(path: Path, uid: int, gid: int, mode: int, *, traversal_only: bool = False) -> None:
    """Never follow symlinks or change permissions of existing foreign data."""
    _validate_dir_mode(mode, traversal_only=traversal_only)
    if path.resolve() != path:
        raise ValueError("symlink in report path")
    if not path.exists():
        path.mkdir(mode=mode)
        os.chown(path, uid, gid)
        os.chmod(path, mode)  # TrueNAS inherited ACLs may override mkdir mode.
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != uid
            or info.st_gid != gid or stat.S_IMODE(info.st_mode) != mode):
        # Docker can create an empty bind-mount directory before the producer.
        if (stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
                and not any(path.iterdir())):
            os.chown(path, uid, gid)
            os.chmod(path, mode)
        else:
            raise ValueError("report directory ownership or permissions need review")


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
