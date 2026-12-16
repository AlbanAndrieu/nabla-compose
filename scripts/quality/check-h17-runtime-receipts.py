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


def verify_on_demand(
    entities: list[dict[str, Any]], rows: list[Any], summary: dict[str, Any],
) -> dict[str, Any]:
    """Independently verify expected stops against canonical runtime bindings.

    FastAPI's OWNER status IDs are metadata.name, not entityRef. Match the
    exact Compose source and container binding too; never trust a label alone.
    """
    result = {"onDemandVerification": "NOT_VERIFIED", "onDemandRows": 0, "profileStoppedRows": 0}
    not_running = summary.get("notRunningServices")
    if not isinstance(not_running, list) or not all(isinstance(item, str) for item in not_running):
        return result  # Older receipt: parity is still meaningful.
    if (
        len(set(not_running)) != len(not_running)
        or type(summary.get("notRunning")) is not int
        or summary["notRunning"] != len(not_running)
        or type(summary.get("onDemand")) is not int
    ):
        return {**result, "onDemandVerification": "FAIL"}

    by_name: dict[str, list[dict[str, Any]]] = {}
    for entity in entities:
        metadata = entity.get("metadata")
        extension = entity.get("x-nabla")
        if (
            isinstance(metadata, dict) and isinstance(metadata.get("name"), str)
            and isinstance(extension, dict) and isinstance(extension.get("runtime"), dict)
        ):
            by_name.setdefault(metadata["name"], []).append(entity)

    claims = []
    ids = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in ids:
            return {**result, "onDemandVerification": "FAIL"}
        ids.add(row["id"])
        conditions = row.get("conditions", [])
        if not isinstance(conditions, list) or not all(isinstance(c, dict) for c in conditions):
            return {**result, "onDemandVerification": "FAIL"}
        running = [c for c in conditions if c.get("type") == "Running"]
        absent = row.get("reconciliation") == "on_demand"
        stopped = any(c.get("reason") == "ComposeProfileStopped" for c in running)
        if absent or stopped:
            claims.append((row, conditions, running, absent, stopped))
    if summary["onDemand"] != sum(claim[3] for claim in claims):
        return {**result, "onDemandVerification": "FAIL"}
    for row, conditions, running, absent, stopped in claims:
        matches = by_name.get(row["id"], [])
        if len(matches) != 1 or row["id"] in not_running or row.get("declared") is not True:
            return {**result, "onDemandVerification": "FAIL"}
        extension = matches[0].get("x-nabla")
        binding = extension.get("runtime") if isinstance(extension, dict) else None
        if not isinstance(binding, dict) or binding.get("provider") != "truenas-app":
            return {**result, "onDemandVerification": "FAIL"}
        profiles = binding.get("composeProfiles")
        source = binding.get("source")
        if (
            not isinstance(profiles, list) or not profiles
            or not all(isinstance(profile, str) and profile for profile in profiles)
            or not isinstance(source, str)
        ):
            return {**result, "onDemandVerification": "FAIL"}
        source_path, separator, compose_service = source.partition("#services/")
        expected_binding = {
            key: binding[key] for key in ("provider", "appId", "containerService", "networks")
            if key in binding
        }
        if (
            not separator or not compose_service or row.get("sourcePath") != source_path
            or row.get("composeService") != compose_service
            or row.get("runtimeBinding") != expected_binding
        ):
            return {**result, "onDemandVerification": "FAIL"}
        if absent:
            reconciled = [c for c in conditions if c.get("type") == "Reconciled"]
            if (
                stopped or running or row.get("observed") is not None
                or len(reconciled) != 1 or reconciled[0].get("status") != "True"
                or reconciled[0].get("reason") != "ComposeProfile"
            ):
                return {**result, "onDemandVerification": "FAIL"}
            result["onDemandRows"] += 1
        else:
            observed = row.get("observed")
            if (
                row.get("reconciliation") != "in_sync" or len(running) != 1
                or running[0].get("status") != "False"
                or not isinstance(observed, dict) or observed.get("appState") != "STOPPED"
                or (binding.get("appId") and observed.get("appId") != binding["appId"])
            ):
                return {**result, "onDemandVerification": "FAIL"}
            result["profileStoppedRows"] += 1
    if claims:
        result["onDemandVerification"] = "PASS"
    return result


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
        checked = datetime.fromisoformat(observed_at)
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
        **verify_on_demand(sorted_entities, rows, summary),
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
    parser.add_argument("--require-on-demand", action="store_true",
                        help="fail if the independent expected-stop evidence is not PASS")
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
    if args.require_on_demand and report["onDemandVerification"] != "PASS":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
