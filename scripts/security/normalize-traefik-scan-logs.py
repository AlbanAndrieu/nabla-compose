#!/usr/bin/env python3
"""Offline, privacy-minimized Traefik JSON access-log projection for CTEM.

No network, deployment, WAF policy changes or secret access. Never authorize
traffic from a self-declared HTTP header. This is a private event projection,
not proof of a scanner's origin or a record of WAF enforcement.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import stat

MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_LINE_BYTES = 16_384
MAX_RECORDS = 10_000
MAX_OUTPUT_BYTES = 2_000_000  # Existing correlator input limit.
TRUSTED_TUNNEL_PEER = ipaddress.ip_network("10.200.2.0/24")
SOURCE_MODES = ("observed-peer", "cloudflare-tunnel")
TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|\+00:00)\Z")
HOST = re.compile(r"(?=.{1,253}\Z)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z")
SCAN_UA = "Nabla-Security-Scan/1.0 ("
SCAN_MARKER_PREFIXES = ("nabla-compose/", "nabla-site-alban/", "nabla-site-bababou/")


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("invalid private Traefik access-log projection")


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict:
    item = {}
    for key, value in pairs:
        _require(key not in item)
        item[key] = value
    return item


def _header(record: dict, key: str) -> str | None:
    # Traefik JSON access logs normally flatten kept request headers.
    flat_key = "request_" + key
    flat = record.get(flat_key)
    nested = record.get("RequestHeaders")
    _require(nested is None or type(nested) is dict)
    values = []
    if nested is not None:
        values = [value for name, value in nested.items()
                  if isinstance(name, str) and name.casefold() == key.casefold()]
        _require(len(values) <= 1)
    _require(not (flat is not None and values))
    value = flat if flat is not None else (values[0] if values else None)
    _require(value is None or type(value) is str)
    return value


def _source_ip(row: dict, mode: str) -> str:
    _require(mode in SOURCE_MODES)
    address = row.get("ClientHost")
    _require(type(address) is str and len(address) <= 45)
    peer = ipaddress.ip_address(address)
    _require(getattr(peer, "scope_id", None) is None)
    if mode == "observed-peer":
        _require(peer not in TRUSTED_TUNNEL_PEER)
        return str(peer)
    # Explicit opt-in; the declared network must be reviewed at runtime.
    _require(peer in TRUSTED_TUNNEL_PEER)
    forwarded = _header(row, "Cf-Connecting-Ip")
    _require(type(forwarded) is str and len(forwarded) <= 45)
    visitor = ipaddress.ip_address(forwarded)
    _require(visitor.is_global and not visitor.is_multicast and getattr(visitor, "scope_id", None) is None)
    return str(visitor)


def normalize_record(row: object, source_mode: str = "observed-peer") -> dict | None:
    _require(type(row) is dict and source_mode in SOURCE_MODES)
    marker = _header(row, "X-Nabla-Scan")
    agent = _header(row, "User-Agent")
    # Discard other users' traffic before inspecting any private fields.
    if not ((marker is not None and marker.startswith(SCAN_MARKER_PREFIXES))
            or (agent is not None and agent.startswith(SCAN_UA))):
        return None
    # Validate selected scan-like traffic strictly, without rejecting benign
    # user agents with long but otherwise irrelevant browser identifiers.
    for value, limit in ((marker, 128), (agent, 200)):
        _require(value is None or (len(value) <= limit and
                                  all(32 <= ord(ch) <= 126 for ch in value)))

    timestamp = row.get("StartUTC")
    host = row.get("RequestHost")
    _require(type(timestamp) is str and TIME.fullmatch(timestamp) is not None)
    observed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    _require(observed.utcoffset() == timedelta(0))
    ip = _source_ip(row, source_mode)
    # X-Forwarded-For and X-Real-IP are never trusted.
    _require(type(host) is str and HOST.fullmatch(host) is not None)
    return {
        "timestamp": observed.astimezone(timezone.utc).isoformat(
            timespec="microseconds").replace("+00:00", "Z"),
        "client_ip": ip,
        "host": host,
        "scan_marker": marker,
        "user_agent": agent,
        # HTTP status codes do not establish which security middleware acted.
        "action": "unknown",
    }


def normalize_bytes(source: bytes, source_mode: str = "observed-peer") -> tuple[dict, int]:
    _require(source_mode in SOURCE_MODES and 0 < len(source) <= MAX_INPUT_BYTES)
    lines = source.splitlines()
    _require(0 < len(lines) <= MAX_RECORDS)
    selected = []
    for line in lines:
        _require(0 < len(line) <= MAX_LINE_BYTES)
        row = json.loads(line.decode("utf-8"), object_pairs_hook=_unique_pairs)
        event = normalize_record(row, source_mode)
        if event is not None:
            selected.append(event)
    return {"schema_version": 1, "events": selected}, len(lines) - len(selected)


def _read_private(path: Path) -> bytes:
    # O_NOFOLLOW and fstat prevent leaf symlink/FIFO/TOCTOU content reads.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_INPUT_BYTES)
        _require(info.st_uid == os.geteuid() and (info.st_mode & 0o077) == 0)
        with os.fdopen(fd, "rb", closefd=False) as stream:
            return stream.read(MAX_INPUT_BYTES + 1)
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="No file or network access")
    parser.add_argument("--input", type=Path, help="Private Traefik JSONL, mode 0600")
    parser.add_argument("--output", type=Path, help="New private normalized JSON")
    parser.add_argument("--source-mode", choices=SOURCE_MODES, help="Explicit proxy trust mode; default observed-peer")
    args = parser.parse_args()
    if args.check:
        if args.input or args.output or args.source_mode:
            parser.error("--check cannot read or write evidence")
        print("CTEM_TRAEFIK_NORMALIZER_OFFLINE_READY")
        return 0
    if not args.input or not args.output:
        parser.error("--input and --output are required")
    try:
        report, ignored = normalize_bytes(_read_private(args.input), args.source_mode or "observed-peer")
        payload = json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
        _require(len(payload.encode("utf-8")) <= MAX_OUTPUT_BYTES)
        # Do not overwrite private evidence; never print request contents.
        with open(args.output, "x", encoding="utf-8",
                  opener=lambda path, flags: os.open(
                      path, flags | os.O_NOFOLLOW, 0o600)) as stream:
            stream.write(payload)
        print(f"TRAEFIK_SCAN_PROJECTION: candidates={len(report['events'])} ignored={ignored}")
        return 0 if report["events"] else 3
    except (OSError, ValueError, UnicodeError, TypeError, RecursionError, json.JSONDecodeError):
        print("TRAEFIK_SCAN_PROJECTION_REJECTED: invalid or unsafe private evidence")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
