#!/usr/bin/env python3
"""Check privately captured H17 runtime receipts without networking or mutation.

A PASS proves structural parity of the supplied snapshots only. It never
asserts that GitHub HEAD equals the running TrueNAS/Vercel deployments.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
from typing import Any

REV = re.compile(r"sha256:[0-9a-f]{64}\Z")
MAX_BYTES = 8 * 1024 * 1024
MAX_AGE = timedelta(minutes=30)


def read_receipt(path: Path, *, private: bool = True) -> dict[str, Any]:
    """Fail closed on symlinks, oversized files or public operator evidence."""
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or not 0 < metadata.st_size <= MAX_BYTES:
        raise ValueError("invalid receipt file")
    if private and stat.S_IMODE(metadata.st_mode) & 0o077:
        raise ValueError("receipt permissions must deny group and others")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("receipt exceeds size limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("receipt must be an object")
    return value


def catalog_refs(payload: dict[str, Any]) -> tuple[str, set[str]]:
    if payload.get("schemaVersion") != 2 or payload.get("model") != "backstage":
        raise ValueError("not a Backstage V2 catalog")
    revision = payload.get("catalogRevision")
    entities = payload.get("entities")
    if not isinstance(revision, str) or not REV.fullmatch(revision):
        raise ValueError("catalogRevision is not a verified digest")
    if not isinstance(entities, list) or not entities:
        raise ValueError("empty or invalid catalog")
    refs = []
    for entity in entities:
        if not isinstance(entity, dict) or not isinstance(entity.get("entityRef"), str):
            raise ValueError("invalid Backstage entity")
        refs.append(entity["entityRef"])
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate entityRef")
    return revision, set(refs)


def verify(
    compose: dict[str, Any],
    sample: dict[str, Any],
    site: dict[str, Any],
    status: dict[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Require a same-revision graph and one unambiguous TrueNAS Sentry App."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("timezone-aware clock required")
    revision, source_refs = catalog_refs(compose)
    sorted_entities = sorted(compose["entities"], key=lambda e: e["entityRef"])
    canonical = json.dumps(
        sorted_entities, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    if "sha256:" + sha256(canonical).hexdigest() != revision:
        raise ValueError("Compose source catalog digest mismatch")
    if "component:default/sentry-edge" not in source_refs:
        raise ValueError("Sentry edge is missing from source")
    for label, payload in (("FastAPI", sample), ("Site", site)):
        candidate_revision, refs = catalog_refs(payload)
        if candidate_revision != revision:
            raise ValueError(f"{label} catalogRevision mismatch")
        if refs != source_refs:
            raise ValueError(f"{label} entityRef inventory mismatch")
    if status.get("catalogRevision") != revision:
        raise ValueError("runtime catalogRevision mismatch")
    runtime = status.get("runtime")
    if not isinstance(runtime, dict) or runtime.get("reachable") is not True:
        raise ValueError("TrueNAS runtime not independently reachable")
    if runtime.get("stale") is True:
        raise ValueError("TrueNAS runtime evidence is stale")
    observed_at = status.get("checkedAt")
    if not isinstance(observed_at, str):
        raise ValueError("runtime observation timestamp missing")
    try:
        checked = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("runtime timestamp invalid") from exc
    if checked.tzinfo is None or not -timedelta(minutes=1) <= now - checked <= MAX_AGE:
        raise ValueError("runtime observation stale or in the future")
    summary = status.get("driftSummary")
    if not isinstance(summary, dict) or summary.get("bindingConflicts") != 0:
        raise ValueError("ambiguous TrueNAS runtime bindings")
    rows = status.get("services")
    if not isinstance(rows, list):
        raise ValueError("runtime service inventory missing")
    sentry = [
        row for row in rows
        if isinstance(row, dict) and row.get("id") == "sentry-edge"
    ]
    if len(sentry) != 1:
        raise ValueError("Sentry edge runtime identity is not unique")
    row = sentry[0]
    observed = row.get("observed")
    if (
        row.get("reconciliation") != "in_sync"
        or not isinstance(observed, dict)
        or observed.get("appId") != "sentry"
        or row.get("matchingApps") not in (None, [])
    ):
        raise ValueError("Sentry edge does not resolve uniquely to the sentry App")
    return {
        "result": "CONTRACT_PASS",
        "catalogRevision": revision,
        "entityRefs": len(source_refs),
        "sentryEdge": "in_sync",
        "runtimeObservedAt": checked.isoformat(),
        "deploymentShaVerification": "NOT_VERIFIED",
        "runtimeAcceptance": "NOT_VERIFIED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose", type=Path, default=Path("catalog/generated/entities.json"))
    parser.add_argument("--fastapi", type=Path, required=True)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--status", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(
            read_receipt(args.compose, private=False),
            read_receipt(args.fastapi),
            read_receipt(args.site),
            read_receipt(args.status),
        )
    except (OSError, ValueError, UnicodeError, json.JSONDecodeError):
        print(json.dumps({"result": "CONTRACT_FAIL", "runtimeAcceptance": "NOT_VERIFIED"}))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
