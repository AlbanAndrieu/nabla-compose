#!/usr/bin/env python3
"""Small, offline-only private evidence I/O boundary for CTEM projections.

The parsers belong to mature OSS tools. This module is deliberately limited to
ownership, no-follow, bounds, duplicate JSON keys, and exclusive output.
Never log evidence, mutate a scanner, or authorize traffic using its marker.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("invalid or unsafe private CTEM evidence")


def no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    item = {}
    for key, value in pairs:
        require(key not in item)
        item[key] = value
    return item


def read_private_bytes(path: Path, limit: int) -> bytes:
    require(type(limit) is int and 0 < limit <= 16 * 1024 * 1024)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_size <= limit)
        require(info.st_uid == os.geteuid() and (info.st_mode & 0o077) == 0)
        with os.fdopen(fd, "rb", closefd=False) as source:
            data = source.read(limit + 1)
        require(len(data) <= limit)
        return data
    finally:
        os.close(fd)


def read_private_json(path: Path, limit: int) -> object:
    return json.loads(read_private_bytes(path, limit).decode("utf-8"),
                      object_pairs_hook=no_duplicate_keys)


def write_private_bytes(path: Path, payload: bytes, limit: int) -> None:
    require(type(payload) is bytes and type(limit) is int and
            0 < len(payload) <= limit <= 16 * 1024 * 1024)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        try:
            with os.fdopen(fd, "wb", closefd=False) as destination:
                destination.write(payload)
                destination.flush()
                os.fsync(destination.fileno())
        except (OSError, ValueError):
            # Only the new exclusive file can be removed, never an old receipt.
            os.unlink(path)
            raise
    finally:
        os.close(fd)
