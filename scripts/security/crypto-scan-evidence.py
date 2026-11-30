#!/usr/bin/env python3
"""Stage private crypto scan evidence; no scan execution or import."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

SCANNERS = ("ssh-audit", "pqcscan-ssh", "pqcscan-tls", "cbomkit-theia")
SEGMENTS = {
    "ssh-audit": {"lan-ssh", "wan-ssh"},
    "pqcscan-ssh": {"lan-ssh", "wan-ssh"},
    "pqcscan-tls": {"wan-edge", "lan-ingress", "origin"},
    "cbomkit-theia": {"image", "directory"},
}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,199}")
HEX = re.compile(r"[0-9a-f]{64}")
LIMIT = 16 * 1024 * 1024


def private_dir(path: Path) -> None:
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077):
        raise ValueError("private owned directory required")


def read_private(path: Path, limit: int = LIMIT, *, allow_empty: bool = False) -> bytes:
    private_dir(path.parent)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1
                or not (0 if allow_empty else 1) <= info.st_size <= limit):
            raise ValueError("unsafe report")
        data = handle.read(limit + 1)
        if len(data) != info.st_size or len(data) > limit:
            raise ValueError("changed or oversized report")
        return data


def write_private(path: Path, value: dict) -> None:
    private_dir(path.parent)
    fd, name = tempfile.mkstemp(prefix=".crypto-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def shape(scanner: str, data: object) -> str:
    """Coarse envelope checks only, not upstream schema validation."""
    if scanner == "cbomkit-theia":
        if (isinstance(data, dict) and data.get("bomFormat") == "CycloneDX"
                and data.get("specVersion") in {"1.6", "1.7"}
                and isinstance(data.get("components", []), list)):
            return "CBOM_ENVELOPE_ONLY"
    elif scanner == "ssh-audit":
        if isinstance(data, dict) and isinstance(data.get("kex"), list) and data["kex"]:
            return "SSH_KEX_LIST_PRESENT"
    elif scanner in SCANNERS and isinstance(data, (dict, list)) and data:
        return "PQC_JSON_UNVALIDATED"
    raise ValueError("unexpected scanner report")


def identity(scanner: str, entity: str, segment: str) -> str:
    key = hashlib.sha256(f"{scanner}|{entity}|{segment}".encode()).hexdigest()
    return f"{scanner}-{key}.json"


def stage(scanner: str, raw: Path, directory: Path, *, entity: str,
          revision: str, segment: str, version: str, exit_code: int,
          observed_at: str) -> dict:
    private_dir(directory)
    if (scanner not in SCANNERS or segment not in SEGMENTS[scanner]
            or any(not TOKEN.fullmatch(x) for x in (entity, revision, version))
            or not entity.startswith(("component:", "resource:", "system:"))):
        raise ValueError("invalid scope metadata")
    stamp = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if stamp.tzinfo is None or not timedelta(0) <= now - stamp <= timedelta(days=8):
        raise ValueError("invalid observation time")
    if type(exit_code) is not int or not 0 <= exit_code <= 255:
        raise ValueError("invalid exit code")
    # A failed run supersedes earlier evidence even without a raw report.
    try:
        data = read_private(raw, allow_empty=exit_code != 0)
    except FileNotFoundError:
        if exit_code == 0:
            raise
        data = None
    if not data:
        envelope = "NO_REPORT"
    else:
        try:
            envelope = shape(scanner, json.loads(data))
        except (ValueError, UnicodeError):
            envelope = "INVALID_JSON_OR_ENVELOPE"
    status = ("STAGED_NOT_VALIDATED" if exit_code == 0
              and envelope not in {"INVALID_JSON_OR_ENVELOPE", "NO_REPORT"} else "INCOMPLETE")
    receipt = {"schema": "nabla.crypto-evidence.v1", "scanner": scanner,
               "entityRef": entity, "catalogRevision": revision, "segment": segment,
               "version": version, "observed_at": stamp.isoformat(),
               "sha256": hashlib.sha256(data).hexdigest() if data is not None else None,
               "exit_code": exit_code,
               "status": status, "format_check": envelope,
               "findings": None, "scan_validated": False}
    write_private(directory / identity(scanner, entity, segment), receipt)
    return receipt


def summarize(directory: Path, now: datetime) -> dict:
    rows = {name: {"staged": 0, "incomplete": 0, "stale": 0} for name in SCANNERS}
    invalid = 0
    if directory.exists() or directory.is_symlink():
        private_dir(directory)
        paths = sorted(directory.glob("*.json"))
        if len(paths) > 1024:
            raise ValueError("too many receipts")
        for path in paths:
            try:
                item = json.loads(read_private(path, 8192))
                scanner = item["scanner"]
                if (item["schema"] != "nabla.crypto-evidence.v1"
                        or scanner not in rows
                        or not (isinstance(item["sha256"], str) and HEX.fullmatch(item["sha256"])
                                or item["sha256"] is None and item["status"] == "INCOMPLETE"
                                and item["format_check"] == "NO_REPORT" and item["exit_code"] != 0)
                        or item["segment"] not in SEGMENTS[scanner]
                        or not all(TOKEN.fullmatch(item[k]) for k in ("entityRef", "catalogRevision", "version"))
                        or item["scan_validated"] is not False or item["findings"] is not None
                        or item["status"] not in {"STAGED_NOT_VALIDATED", "INCOMPLETE"}
                        or type(item["exit_code"]) is not int
                        or not 0 <= item["exit_code"] <= 255
                        or path.name != identity(scanner, item["entityRef"], item["segment"])):
                    raise ValueError("invalid receipt")
                stamp = datetime.fromisoformat(item["observed_at"])
                if stamp.tzinfo is None or not timedelta(0) <= now - stamp <= timedelta(days=8):
                    rows[scanner]["stale"] += 1
                elif item["status"] == "INCOMPLETE" or item["exit_code"] != 0:
                    rows[scanner]["incomplete"] += 1
                else:
                    rows[scanner]["staged"] += 1
            except (OSError, ValueError, TypeError, KeyError):
                invalid += 1
    return {"schema": "nabla.crypto-status.v1", "generated_at": now.isoformat(),
            "scope": "operator-staged receipts only; no runtime or policy attestation",
            "findings": None, "scan_validated": False, "invalid_receipts": invalid,
            "controls": [{"id": name, **counts,
                          "coverage": ("INVALID_EVIDENCE" if invalid else
                                       "INCOMPLETE" if counts["incomplete"] else
                                       "STALE_OR_MISSING_REPORT" if counts["stale"] else
                                       "STAGED_NOT_VALIDATED" if counts["staged"] else "NOT_RUN")}
                         for name, counts in rows.items()]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stage", choices=SCANNERS)
    mode.add_argument("--report", action="store_true")
    parser.add_argument("--evidence-dir", required=True, type=Path)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--entity-ref")
    parser.add_argument("--catalog-revision")
    parser.add_argument("--segment")
    parser.add_argument("--version")
    parser.add_argument("--exit-code", type=int)
    parser.add_argument("--observed-at")
    args = parser.parse_args()
    if args.report:
        print(json.dumps(summarize(args.evidence_dir, datetime.now(timezone.utc))))
        return 0
    required = (args.raw, args.entity_ref, args.catalog_revision, args.segment,
                args.version, args.exit_code, args.observed_at)
    if any(value is None for value in required):
        parser.error("--stage requires report and observation metadata")
    receipt = stage(args.stage, args.raw, args.evidence_dir, entity=args.entity_ref,
                    revision=args.catalog_revision, segment=args.segment, version=args.version,
                    exit_code=args.exit_code, observed_at=args.observed_at)
    print(receipt["status"])
    return 3 if receipt["status"] == "INCOMPLETE" else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("CRYPTO_EVIDENCE_REJECTED") from None
