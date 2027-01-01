"""Owner-only, explicit ZFS evidence snapshots; check never contacts a host."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ACK = "I_APPROVE_INCIDENT_SNAPSHOTS"
METHODS = {"25": "pool.snapshot.create", "26": "zfs.resource.snapshot.create"}
DATASET = re.compile(r"cpool/[A-Za-z0-9_.:-]+(?:/[A-Za-z0-9_.:-]+)*")
INCIDENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,40}")


def plan(datasets: list[str], incident: str, api: str) -> list[tuple[str, list[str]]]:
    if not INCIDENT.fullmatch(incident):
        raise ValueError("invalid incident ID")
    if len(set(datasets)) != len(datasets) or not datasets:
        raise ValueError("provide distinct explicit datasets/zvols")
    for dataset in datasets:
        if not DATASET.fullmatch(dataset) or any(part in {".", ".."} for part in dataset.split("/")):
            raise ValueError("only explicit cpool child datasets are accepted")
    label = f"ir-{incident}"
    return [
        (f"{dataset}@{label}", ["midclt", "call", METHODS[api], json.dumps({
            "dataset": dataset, "name": label, "recursive": False
        })]) for dataset in datasets
    ]


def _run(argv: list[str]) -> str:
    return subprocess.run(argv, check=True, capture_output=True, text=True,
                          timeout=90).stdout.strip()


def apply_plan(actions: list[tuple[str, list[str]]]) -> int:
    # Validate all explicit datasets before the first write.
    for snapshot, _ in actions:
        dataset = snapshot.split("@", 1)[0]
        if _run(["zfs", "list", "-H", "-o", "name", dataset]) != dataset:
            raise ValueError("dataset not confirmed")
    status = 0
    for snapshot, argv in actions:
        try:
            # An existing evidence snapshot is reused, never overwritten.
            try:
                present = _run(["zfs", "list", "-H", "-t", "snapshot", "-o", "name", snapshot])
            except subprocess.CalledProcessError:
                present = ""
            if present != snapshot:
                _run(argv)
            if _run(["zfs", "list", "-H", "-t", "snapshot", "-o", "name", snapshot]) != snapshot:
                raise ValueError("snapshot not confirmed")
            print(f"PASS storage snapshot: {snapshot}")
        except (OSError, ValueError, subprocess.SubprocessError):
            print(f"PARTIAL snapshot: {snapshot}", file=sys.stderr)
            status = 2
    return status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", action="append", required=True)
    parser.add_argument("--incident", required=True, help="opaque incident ID, no personal data")
    parser.add_argument("--api", choices=METHODS, required=True, help="confirmed TrueNAS API family")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--acknowledge", default="")
    args = parser.parse_args(argv)
    try:
        actions = plan(args.dataset, args.incident, args.api)
        for snapshot, _ in actions:
            print(f"PLAN nonrecursive: {snapshot}")
        if not args.apply:
            return 0
        if args.acknowledge != ACK or not Path("/etc/version").is_file() or not Path("/mnt/cpool").is_dir():
            print("refused: apply requires explicit acknowledgement on TrueNAS", file=sys.stderr)
            return 2
        return apply_plan(actions)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("refused: snapshot preflight failed; no snapshot confirmed", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
