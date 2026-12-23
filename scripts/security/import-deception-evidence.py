#!/usr/bin/env python3
"""Validate and store the redacted evidence of a stopped Deception Lab run (H04 HP-06/HP-07).

Runs on a trusted host, never in the guest: no network, no activation, no DefectDojo finding.
Contract: config/security/deception/evidence.schema.json.

  import-deception-evidence.py --check evidence.json
  import-deception-evidence.py --import evidence.json --store /private/directory

A replayed file is reported and ignored; another content under a known runId is refused.
Refusals print a closed code, never a value taken from the file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import jsonschema
except ImportError:  # pragma: no cover - run it with `uv run`
    sys.exit("REFUSED: DEPENDENCY_MISSING (jsonschema)")

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "config/security/deception/evidence.schema.json").read_text(encoding="utf-8"))
CATALOG = ROOT / "catalog/generated/entities.json"
MAX_BYTES = 64 * 1024
MAX_RUN = timedelta(hours=24)
CLOCK_SKEW = timedelta(minutes=5)


class Refused(Exception):
    """A closed code: the content of a refused file stays private."""


def read_private(path: Path) -> bytes:
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise Refused("UNREADABLE") from None
    with os.fdopen(descriptor, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise Refused("NOT_PRIVATE")
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Refused("TOO_LARGE")
    return data


def unique(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def canonical(evidence: dict) -> str:
    return json.dumps(evidence, sort_keys=True, separators=(",", ":"))


def parse(data: bytes) -> dict:
    try:
        evidence = json.loads(data, object_pairs_hook=unique)
        jsonschema.Draft202012Validator(SCHEMA).validate(evidence)
    except (ValueError, RecursionError, jsonschema.ValidationError):
        raise Refused("INVALID_CONTRACT") from None
    # `$` also matches before a final newline: no valid value needs an escape.
    if "\\" in canonical(evidence):
        raise Refused("INVALID_CONTRACT")
    return evidence


def instant(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise Refused("INVALID_TIME") from None


def verify(evidence: dict, catalog: dict, now: datetime) -> str:
    """Check what the schema cannot express; return the status of the receipt."""
    started, stopped = instant(evidence["startedAt"]), instant(evidence["stoppedAt"])
    if not started <= stopped <= now + CLOCK_SKEW or stopped - started > MAX_RUN:
        raise Refused("INVALID_TIME")
    if evidence["catalogRevision"] != catalog["catalogRevision"]:
        raise Refused("CATALOG_REVISION_MISMATCH")
    if evidence["entityRef"] not in {entity["entityRef"] for entity in catalog["entities"]}:
        raise Refused("UNKNOWN_ENTITY")
    sensors = {sensor["name"]: sensor for sensor in evidence["sensors"]}
    if len(sensors) != len(evidence["sensors"]):
        raise Refused("DUPLICATE_SENSOR")
    seen: set[tuple] = set()
    counted = dict.fromkeys(sensors, 0)
    for event in evidence["events"]:
        key = tuple(event.get(name) for name in ("sensor", "action", "verdict", "technique", "artifactSha256"))
        if key in seen:
            raise Refused("DUPLICATE_EVENT")
        seen.add(key)
        if event["sensor"] not in sensors:
            raise Refused("UNDECLARED_SENSOR")
        if not started <= instant(event["firstSeen"]) <= stopped:
            raise Refused("INVALID_TIME")
        counted[event["sensor"]] += event["count"]
    if any(counted[name] > sensor["records"] for name, sensor in sensors.items()):
        raise Refused("COUNT_MISMATCH")
    reliable = all(sensor["dropped"] == 0 and sensor["records"] > 0 for sensor in sensors.values())
    passed = all(control == "passed" for control in evidence["controls"].values())
    return "QUALIFIED" if reliable and passed else "UNQUALIFIED"


def store(directory: Path, receipt: dict) -> str:
    try:
        info = directory.lstat()
    except OSError:
        raise Refused("STORE_UNAVAILABLE") from None
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise Refused("STORE_NOT_PRIVATE")
    target = directory / f"{receipt['evidence']['runId']}.json"
    descriptor, temporary = tempfile.mkstemp(dir=directory, prefix=".import-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(receipt, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, target)  # atomic, and never replaces a receipt
        except FileExistsError:
            try:
                known = json.loads(target.read_text(encoding="utf-8"))["evidenceSha256"]
            except (OSError, ValueError, KeyError, TypeError):
                raise Refused("STORED_RECEIPT_INVALID") from None
            if known != receipt["evidenceSha256"]:
                raise Refused("RUN_ID_CONFLICT") from None
            return "REPLAYED"
    finally:
        os.unlink(temporary)
    return "IMPORTED"


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, metavar="FILE")
    mode.add_argument("--import", type=Path, metavar="FILE", dest="source")
    parser.add_argument("--store", type=Path, help="existing private directory (0700), outside Git")
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    options = parser.parse_args(argv)
    if bool(options.source) != bool(options.store):
        parser.error("--import and --store go together")
    now = now or datetime.now(timezone.utc)
    try:
        evidence = parse(read_private(options.check or options.source))
        status = verify(evidence, json.loads(options.catalog.read_text(encoding="utf-8")), now)
        # The digest ignores formatting: the same evidence is the same run.
        receipt = {
            "schemaVersion": 1,
            "status": status,
            "evidenceSha256": hashlib.sha256(canonical(evidence).encode()).hexdigest(),
            "importedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evidence": evidence,
        }
        outcome = store(options.store, receipt) if options.store else "VALID"
    except Refused as refusal:
        print(f"REFUSED: {refusal}", file=sys.stderr)
        return 2
    print(f"{outcome}: {evidence['runId']} status={status} events={len(evidence['events'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
