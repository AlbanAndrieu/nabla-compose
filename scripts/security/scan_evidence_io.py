"""CTEM-specific validation over the shared private evidence I/O boundary."""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nabla_ops import private_io  # noqa: E402

MAX_BYTES = 16 * 1024 * 1024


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
    require(type(limit) is int and 0 < limit <= MAX_BYTES)
    return private_io.read_private_bytes(path, limit)


def read_private_json(path: Path, limit: int) -> object:
    return json.loads(read_private_bytes(path, limit).decode("utf-8"),
                      object_pairs_hook=no_duplicate_keys)


def write_private_bytes(path: Path, payload: bytes, limit: int) -> None:
    require(type(payload) is bytes and type(limit) is int and
            0 < len(payload) <= limit <= MAX_BYTES)
    private_io.write_private_bytes(path, payload, limit)
