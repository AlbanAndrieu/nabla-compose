"""Bounded private evidence I/O on Linux; no network or third-party dependency.

Caller owns the private parent directory and semantic validation. This is not a
secret store, signature verifier, or general-purpose filesystem sandbox.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
import tempfile


class PrivateFileError(ValueError):
    """Unsafe ownership, permissions or size."""


def read_private_bytes(path: Path, limit: int) -> bytes:
    """Read an owner-only regular file, refusing symlinks, FIFOs and hardlinks."""
    if limit <= 0:
        raise ValueError("positive size limit required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid() or before.st_mode & 0o077:
            raise PrivateFileError("owner-only regular file required")
        if before.st_nlink != 1 or before.st_size > limit:
            raise PrivateFileError("private file link count or size invalid")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        after = os.fstat(fd)
        if len(data) > limit or len(data) != before.st_size or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns:
            raise PrivateFileError("private file changed or exceeded size limit")
        return data
    finally:
        os.close(fd)


def write_private_bytes(path: Path, data: bytes, limit: int) -> None:
    """Publish a complete 0600 file without replacing an existing destination.

    The caller must control the parent directory. A same-directory temporary
    file and exclusive hardlink publication avoid a partially written receipt.
    """
    if limit <= 0 or len(data) > limit:
        raise PrivateFileError("private output exceeds size limit")
    fd, temporary = tempfile.mkstemp(prefix=".evidence-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path, follow_symlinks=False)
    finally:
        Path(temporary).unlink(missing_ok=True)
