#!/usr/bin/env python3
"""Count offline Zeek JSON logs of a stopped synthetic lab; not an HP-10 receipt."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import stat

from scan_evidence_io import no_duplicate_keys, read_private_bytes, write_private_bytes

LOGS = {"connections": "conn.log", "dns": "dns.log", "http": "http.log", "tls": "ssl.log"}
MAX_LOG = 1024 * 1024
MAX_RECORDS = 100_000
RUN_ID = re.compile(r"lab-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


def private_directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("private owner-only directory required")


def count_records(data: bytes) -> int:
    count = 0
    for line in data.splitlines():
        record = json.loads(line.decode("utf-8"), object_pairs_hook=no_duplicate_keys)
        timestamp = record.get("ts") if isinstance(record, dict) else None
        if type(timestamp) not in (int, float) or not math.isfinite(timestamp):
            raise ValueError("invalid Zeek record")
        count += 1
        if count > MAX_RECORDS:
            raise ValueError("record limit exceeded")
    return count


def count_log(path: Path) -> int | None:
    try:
        data = read_private_bytes(path, MAX_LOG)
    except FileNotFoundError:
        return None  # Absence is not a successful empty capture.
    return count_records(data)


def summarize(log_dir: Path, run_id: str) -> dict:
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("invalid run identifier")
    private_directory(log_dir)
    return {
        "schema_version": 1,
        "kind": "zeek-offline-counts",
        "scope": "synthetic-lab",
        "run_id": run_id,
        "status": "UNQUALIFIED",
        "records": {kind: count_log(log_dir / name) for kind, name in LOGS.items()},
        "dropped": None,  # Record counts alone prove neither loss nor isolation.
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = summarize(args.logs, args.run_id)
        if args.output:
            private_directory(args.output.parent)
            payload = (json.dumps(result, sort_keys=True) + "\n").encode()
            write_private_bytes(args.output, payload, 4096)
    except (OSError, ValueError, OverflowError, RecursionError):
        print("ZEEK_PROJECTION_REFUSED")
        return 2
    print("ZEEK_PROJECTION_VALID; UNQUALIFIED; no raw records exported")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
