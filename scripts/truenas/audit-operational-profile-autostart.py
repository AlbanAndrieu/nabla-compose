#!/usr/bin/env python3
"""Review projected VM and container restart configuration, without live calls.

Input arrays must be captured privately by the operator. A digest identifies
only the normalized snapshot, not its authenticity, age, or completeness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

BOUNDARY_FIELDS = (
    "privileged", "hostNetwork", "hostPID", "hostIPC", "hostMounts",
    "extraDevices", "addedCapabilities", "noNewPrivileges",
)
SOCKET_STATES = frozenset({"none", "read-only", "read-write", "unknown"})

MAX_BYTES = 4 * 1024 * 1024
MAX_ROWS = 4096
VM_STATES = frozenset({"RUNNING", "STOPPED", "SUSPENDED", "ERROR"})
CONTAINER_STATES = frozenset({"created", "running", "paused", "restarting", "removing", "exited", "dead"})
RESTART_POLICIES = frozenset({"no", "always", "unless-stopped", "on-failure"})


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
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES
                or stat.S_IMODE(info.st_mode) & 0o077):
            raise ValueError("snapshot must be a bounded private regular file")
        data = handle.read(MAX_BYTES + 1)
        current = os.fstat(handle.fileno())
        if (len(data) != info.st_size or len(data) > MAX_BYTES
                or current.st_nlink != 1 or current.st_size != info.st_size
                or current.st_mtime_ns != info.st_mtime_ns):
            raise ValueError("snapshot changed")
    return json.loads(data, object_pairs_hook=unique_keys)


def rows(payload: object) -> list[dict]:
    if not isinstance(payload, list) or len(payload) > MAX_ROWS or any(not isinstance(row, dict) for row in payload):
        raise ValueError("expected a bounded array of objects")
    return payload


def enum_value(value: object, allowed: frozenset[str]) -> str:
    if not isinstance(value, str):
        raise ValueError("missing or malformed state or policy")
    return value if value in allowed else "UNKNOWN"


def review_vms(payload: object) -> list[dict]:
    normalized = {}
    for row in rows(payload):
        identifier = row.get("id")
        autostart = row.get("autostart")
        if type(identifier) is not int or not 0 < identifier <= 2**31 - 1 or identifier in normalized:
            raise ValueError("invalid or duplicate VM id")
        if type(autostart) is not bool:
            raise ValueError("missing or invalid VM autostart")
        normalized[identifier] = {
            "id": identifier,
            "state": enum_value(row.get("state"), VM_STATES),
            "autostart": autostart,
        }
    return [normalized[key] for key in sorted(normalized)]


def review_containers(payload: object) -> list[dict]:
    normalized = {}
    for row in rows(payload):
        identifier = row.get("id")
        if not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f]{64}", identifier) or identifier in normalized:
            raise ValueError("invalid or duplicate container id")
        normalized[identifier] = {
            "id": identifier,
            "state": enum_value(row.get("state"), CONTAINER_STATES),
            "restartPolicy": enum_value(row.get("restartPolicy"), RESTART_POLICIES),
        }
    return [normalized[key] for key in sorted(normalized)]


def boundary_reasons(row: dict) -> list[str]:
    findings = [key for key in BOUNDARY_FIELDS[:-1] if row[key] is True]
    if row["noNewPrivileges"] is False:
        findings.append("noNewPrivilegesMissing")
    if row["dockerSocket"] in {"read-only", "read-write"}:
        findings.append("directDockerSocket")
    unknown = [key for key in BOUNDARY_FIELDS if row[key] is None]
    if row["dockerSocket"] == "unknown":
        unknown.append("dockerSocket")
    return sorted(findings + [f"unknown:{key}" for key in unknown])


def validate_boundary(row: dict) -> None:
    if set(row) != {"id", "dockerSocket", *BOUNDARY_FIELDS}:
        raise ValueError("boundary projection fields must match the contract")
    socket = row["dockerSocket"]
    if not isinstance(socket, str) or socket not in SOCKET_STATES:
        raise ValueError("invalid socket classification")
    if any(row[key] is not None and type(row[key]) is not bool for key in BOUNDARY_FIELDS):
        raise ValueError("boundary flags must be booleans or null")


def review_boundaries(payload: object, container_ids: set[str]) -> dict:
    """Review a private, explicitly projected boundary inventory (not Docker inspect).

    Compare identities to the restart snapshot to detect partial collections.
    Null flags mean unknown, not false. Even a matching clean snapshot cannot
    prove absence of indirect socket access, host paths or deployed isolation.
    """
    normalized: dict[str, dict] = {}
    for row in rows(payload):
        identifier = row.get("id")
        if not isinstance(identifier, str) or identifier not in container_ids or identifier in normalized:
            raise ValueError("unexpected or duplicate container boundary id")
        validate_boundary(row)
        normalized[identifier] = {key: row[key] for key in sorted(row)}
    if set(normalized) != container_ids:
        raise ValueError("boundary snapshot does not cover the same container ids")

    records = [{"id": key, "reviewReasons": boundary_reasons(row)} for key, row in sorted(normalized.items())]
    canonical = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
    return {
        "schemaVersion": 1,
        "kind": "container-boundary-review",
        "snapshotRevision": "sha256:" + hashlib.sha256(canonical).hexdigest(),
        "containerCount": len(records),
        "reviewCount": sum(bool(record["reviewReasons"]) for record in records),
        "containersToReview": [record for record in records if record["reviewReasons"]],
        "coverage": "MATCHED_INPUT_IDS_ONLY",
        "runtimeVerified": False,
        "activationAllowed": False,
    }


def audit(vm_snapshot: object, container_snapshot: object) -> dict:
    vms = review_vms(vm_snapshot)
    containers = review_containers(container_snapshot)
    canonical = json.dumps({"vms": vms, "containers": containers}, sort_keys=True, separators=(",", ":")).encode()
    return {
        "schemaVersion": 1,
        "kind": "operational-profile-autostart-review",
        "observation": "UNVERIFIED_OFFLINE_SNAPSHOT",
        "snapshotRevision": "sha256:" + hashlib.sha256(canonical).hexdigest(),
        "runtimeVerified": False,
        "activationAllowed": False,
        "vms": vms,
        "containers": containers,
        "vmAutostartReview": [row["id"] for row in vms if row["autostart"]],
        "containerRestartReview": [row["id"] for row in containers if row["restartPolicy"] != "no"],
        "unknownVMStates": [row["id"] for row in vms if row["state"] == "UNKNOWN"],
        "unknownContainerStates": [row["id"] for row in containers if row["state"] == "UNKNOWN"],
        "remainingSurfaces": [
            "snapshot_completeness_and_freshness",
            "critical_vm_and_app_ownership",
            "middleware_and_orchestrator_reconciliation",
            "installed_guard_and_boot_environment",
            "independent_reboot_and_fail_closed_acceptance",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vm-json", required=True, type=Path)
    parser.add_argument("--containers-json", required=True, type=Path)
    parser.add_argument("--boundaries-json", type=Path, help="optional private Docker boundary projection")
    args = parser.parse_args()
    try:
        report = audit(read_snapshot(args.vm_json), read_snapshot(args.containers_json))
        if args.boundaries_json is not None:
            report["containerBoundaryReview"] = review_boundaries(
                read_snapshot(args.boundaries_json), {row["id"] for row in report["containers"]}
            )
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f"REFUSED: invalid autostart snapshot ({type(exc).__name__})\n")
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
