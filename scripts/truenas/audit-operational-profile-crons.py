#!/usr/bin/env python3
"""Compare a private cronjob.query snapshot with repository-owned cron contracts.

No middleware, commands, credentials, timestamps inferred from the file,
or acceptance decisions. The JSON report is intended for private OWNER review.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 4 * 1024 * 1024
MAX_JOBS = 4096
FIELDS = ("user", "command", "schedule", "stdout", "stderr")
# This set mirrors the early refusal branch of cron-notify.sh. Contract tests
# exercise every declared job against that branch to prevent silent drift.
EARLY_GUARDED = frozenset({
    "fastapi-rss-publish",
    "nabla-postgresbackup",
    "nabla-postgresbackup-sentry-monthly",
    "nabla-postgresbackup-sentry-yearly",
    "nabla-night-window-start",
    "nabla-night-window-stop",
    "clamav-scan",
    "clamav-scan-exposed",
    "nabla-docker-image-prune",
    "nabla-defectdojo-github-actions-artifact-pull",
    "nabla-opengrep-sast",
})
SAFETY_JOBS = frozenset({"disk-temperature-guard"})


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / f"{name}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("missing repository cron contract")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical_jobs() -> dict:
    cron = load("reconcile-cron-jobs")
    # Optional Apprise refresh is owned by a separate reconciler and has no
    # cron-notify wrapper. It is still an actor, not an implicit exemption.
    refresh = cron.load("reconcile-fastapi-apprise-alert-cron")
    specs = [*cron.OWNED, *cron.borrowed(), refresh.SPEC]
    result = {spec["description"]: spec for spec in specs}
    if len(result) != len(specs) or not (EARLY_GUARDED | SAFETY_JOBS) <= result.keys():
        raise RuntimeError("inconsistent repository cron contracts")
    return result


def unique_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read_snapshot(path: Path) -> object:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            raise ValueError("snapshot must be a bounded regular file")
        data = handle.read(MAX_BYTES + 1)
        if len(data) != info.st_size or len(data) > MAX_BYTES:
            raise ValueError("snapshot size changed")
    return json.loads(data, object_pairs_hook=unique_keys)


def validate_rows(payload: object) -> list[dict]:
    if not isinstance(payload, list) or len(payload) > MAX_JOBS:
        raise ValueError("expected bounded cronjob.query array")
    ids = set()
    for row in payload:
        if not isinstance(row, dict):
            raise ValueError("invalid cron row")
        identifier = row.get("id")
        if type(identifier) is not int or identifier <= 0 or identifier in ids:
            raise ValueError("invalid or duplicate cron ID")
        ids.add(identifier)
        if (
            not isinstance(row.get("description"), str)
            or not isinstance(row.get("command"), str)
            or not isinstance(row.get("user"), str)
            or not isinstance(row.get("schedule"), dict)
            or any(type(row.get(field)) is not bool for field in ("enabled", "stdout", "stderr"))
        ):
            raise ValueError("incomplete or invalid cron row")
    return payload


def guard_kind(name: str) -> str:
    if name in EARLY_GUARDED:
        return "EARLY_GUARD_IN_SOURCE"
    if name in SAFETY_JOBS:
        return "SAFETY_REVIEW_REQUIRED"
    return "UNGUARDED_REVIEW_REQUIRED"


def audit(snapshot: object, specs: dict) -> dict:
    rows = validate_rows(snapshot)
    by_name: dict[str, list[dict]] = {}
    for row in rows:
        by_name.setdefault(row["description"], []).append(row)
    declared = []
    for name, spec in sorted(specs.items()):
        matches = by_name.get(name, [])
        changed = []
        enabled = None
        if not matches:
            status = "ABSENT_FROM_SNAPSHOT"
        elif len(matches) != 1:
            status = "DUPLICATE"
        else:
            row = matches[0]
            enabled = row["enabled"]  # never infer from desired enabled flag
            # Exact match: no shell parsing, no substring-based adoption.
            changed = [field for field in FIELDS if row[field] != spec[field]]
            status = "DRIFT" if changed else "MATCH"
        declared.append({
            "name": name,
            "jobIds": sorted(row["id"] for row in matches),
            "contractStatus": status,
            "enabled": enabled,
            "driftFields": changed,
            "guardSource": guard_kind(name),
        })
    # Never echo descriptions, users, commands, schedules, secrets, or even
    # command hashes from unrecognized/changed jobs; only numeric IDs and flags.
    unknown = [
        {"jobId": row["id"], "enabled": row["enabled"]}
        for row in sorted(rows, key=lambda row: row["id"])
        if row["description"] not in specs
    ]
    baseline = {
        name: {**{field: spec[field] for field in FIELDS}, "guardSource": guard_kind(name)}
        for name, spec in specs.items()
    }
    digest = hashlib.sha256(json.dumps(baseline, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {
        "schemaVersion": 1,
        "kind": "operational-profile-cron-review",
        "contractRevision": f"sha256:{digest}",
        "observation": "UNVERIFIED_OFFLINE_SNAPSHOT",
        "activationAllowed": False,
        "runtimeVerified": False,
        "declared": declared,
        "unknown": unknown,
        "remainingSurfaces": [
            "installed_guard_and_boot_environment",
            "running_jobs_and_cron_reconcilers",
            "os_timers_and_crontabs",
            "docker_middleware_and_vm_autostart",
            "backup_replication_and_restore",
            "direct_api_ssh_and_kill_switch_disarm",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cron-json", type=Path, required=True, help="private cronjob.query snapshot")
    args = parser.parse_args()
    try:
        report = audit(read_snapshot(args.cron_json), canonical_jobs())
    except (OSError, ValueError, RuntimeError, RecursionError) as exc:
        # Never log the input or an exception containing a secret-bearing value.
        parser.exit(2, f"REFUSED: invalid cron snapshot or contract ({type(exc).__name__})\n")
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
