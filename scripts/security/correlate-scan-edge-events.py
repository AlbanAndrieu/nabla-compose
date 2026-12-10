#!/usr/bin/env python3
"""Offline, privacy-minimized correlation of marked HTTP scan traffic.

Input is a privately normalized event extract and an independently reviewed
run manifest. The HTTP marker is spoofable: correlation is a *candidate*,
not scanner authorization, proof of GitHub provenance or a WAF bypass.
No network, scanner, secret store or external API calls are made.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import stat

SCHEMA_VERSION = 1
MAX_BYTES = 2_000_000
MAX_EVENTS = 10_000
REPOSITORIES = frozenset({"nabla-compose", "nabla-site-alban", "nabla-site-bababou"})
HTTP_SCANNERS = frozenset({"nuclei", "httpx", "testssl", "head", "zap"})
RUN_ID = re.compile(r"(?:[0-9]{1,20}|manual-[A-Za-z0-9-]{1,32})\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
HOST = re.compile(r"(?=.{1,253}\Z)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z")
UTC_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)\Z")
ACTIONS = frozenset({"allow", "log", "challenge", "deny", "block", "skip", "unknown"})


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("invalid private scan-correlation evidence")


def _timestamp(value: object) -> datetime:
    _require(isinstance(value, str) and UTC_TIME.fullmatch(value) is not None)
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    _require(moment.utcoffset() == timedelta(0))
    return moment.astimezone(timezone.utc)


def _address(value: object) -> str:
    _require(isinstance(value, str) and len(value) <= 45)
    return str(ipaddress.ip_address(value))


def _host(value: object) -> str:
    _require(isinstance(value, str) and HOST.fullmatch(value) is not None)
    return value


def _bounded_unique(values: object, limit: int, check) -> frozenset[str]:
    _require(isinstance(values, list) and 0 < len(values) <= limit)
    normalized = [check(value) for value in values]
    _require(len(set(normalized)) == len(normalized))
    return frozenset(normalized)


def _required_object(data: object, keys: set[str]) -> dict:
    _require(type(data) is dict and set(data) == keys)
    return data


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def read_private_json(path: Path):
    # Open leaf without following symlinks, then fstat the same descriptor.
    # An untrusted manifest or WAF export must be a private owner-only copy.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_BYTES)
        _require(info.st_uid == os.geteuid() and (info.st_mode & 0o077) == 0)
        with os.fdopen(fd, "rb", closefd=False) as source:
            raw = source.read(MAX_BYTES + 1)
        _require(len(raw) <= MAX_BYTES)
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    finally:
        os.close(fd)


def correlate(manifest: object, log: object) -> dict:
    data = _required_object(manifest, {"schema_version", "run", "scope"})
    _require(type(data["schema_version"]) is int and data["schema_version"] == SCHEMA_VERSION)
    run = _required_object(data["run"], {"repository", "tool", "id", "sha", "started_at", "ended_at"})
    _require(run["repository"] in REPOSITORIES and run["tool"] in HTTP_SCANNERS)
    _require(isinstance(run["id"], str) and RUN_ID.fullmatch(run["id"]) is not None)
    _require(isinstance(run["sha"], str) and SHA.fullmatch(run["sha"]) is not None)
    start, end = _timestamp(run["started_at"]), _timestamp(run["ended_at"])
    _require(start <= end <= start + timedelta(hours=6))
    scope = _required_object(data["scope"], {"hosts", "egress_ips"})
    hosts = _bounded_unique(scope["hosts"], 25, _host)
    egress = _bounded_unique(scope["egress_ips"], 32, _address)

    events = _required_object(log, {"schema_version", "events"})
    _require(type(events["schema_version"]) is int and events["schema_version"] == SCHEMA_VERSION)
    rows = events["events"]
    _require(isinstance(rows, list) and len(rows) <= MAX_EVENTS)

    ref = f'{run["repository"]}/{run["tool"]}/{run["id"]}'
    agent = f'Nabla-Security-Scan/1.0 ({run["repository"]}; {run["tool"]})'
    counts = Counter()
    waf_actions = Counter()
    for row in rows:
        event = _required_object(row, {
            "timestamp", "client_ip", "host", "scan_marker", "user_agent", "action"
        })
        moment = _timestamp(event["timestamp"])
        ip = _address(event["client_ip"])
        host = _host(event["host"])
        marker, ua, action = event["scan_marker"], event["user_agent"], event["action"]
        _require(marker is None or (
            isinstance(marker, str) and len(marker) <= 128 and
            not any(ord(ch) < 32 or ord(ch) > 126 for ch in marker)
        ))
        _require(ua is None or (
            isinstance(ua, str) and len(ua) <= 200 and
            not any(ord(ch) < 32 or ord(ch) > 126 for ch in ua)
        ))
        _require(isinstance(action, str) and action in ACTIONS)
        in_scope = start <= moment <= end and ip in egress and host in hosts
        if marker == ref:
            if in_scope and ua == agent:
                counts["correlated_candidates"] += 1
                waf_actions[action] += 1
            else:
                counts["marked_mismatch_review"] += 1
        elif in_scope and ua == agent:
            counts["missing_or_conflicting_marker_review"] += 1
        else:
            counts["unattributed"] += 1

    n = counts["correlated_candidates"]
    inconsistent = counts["marked_mismatch_review"] + counts["missing_or_conflicting_marker_review"]
    verdict = ("CANDIDATES_ONLY" if n and not inconsistent else
               "PARTIAL_REVIEW" if n else "NO_CORRELATION")
    return {
        "schema_version": SCHEMA_VERSION,
        "run_ref": ref,
        "run_sha": run["sha"],
        "status": verdict,
        "authenticity": "NOT_VERIFIED",
        "scan_completion": "NOT_VERIFIED",
        "needs_independent_run_and_egress_proof": True,
        "events_total": len(rows),
        "counts": {key: counts[key] for key in (
            "correlated_candidates", "marked_mismatch_review",
            "missing_or_conflicting_marker_review", "unattributed"
        )},
        "candidate_waf_actions": {key: waf_actions[key] for key in sorted(ACTIONS)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="Validate the offline contract only; no files or network")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.check:
        if any((args.manifest, args.events, args.output)):
            parser.error("--check cannot read or write evidence")
        print("CTEM_SCAN_CORRELATION_OFFLINE_READY")
        return 0
    if not all((args.manifest, args.events, args.output)):
        parser.error("--manifest, --events and --output are required")
    try:
        summary = correlate(read_private_json(args.manifest), read_private_json(args.events))
        # Never overwrite previously accepted evidence; private, owner-only file.
        with open(args.output, "x", encoding="utf-8",
                  opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
            json.dump(summary, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(f"SCAN_CORRELATION_{summary['status']}: candidates={summary['counts']['correlated_candidates']}")
        return 0 if summary["status"] == "CANDIDATES_ONLY" else 3
    except (OSError, ValueError, UnicodeError, TypeError, json.JSONDecodeError):
        print("SCAN_CORRELATION_REJECTED: invalid or unsafe private evidence")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
