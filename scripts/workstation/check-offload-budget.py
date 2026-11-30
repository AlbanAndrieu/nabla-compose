#!/usr/bin/env python3
"""Read-only CPU/RAM admission preflight for an additional workstation workload."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import time
from typing import NamedTuple

MIB_PER_GIB = 1024
ADDITIONAL_CAP_MIB = 8 * MIB_PER_GIB
MIN_RESERVE_MIB = 16 * MIB_PER_GIB
MAX_SOME_AVG10 = 1.0
MAX_FULL_AVG10 = 0.1
MAX_LOAD_PER_CPU = 0.75


class Sample(NamedTuple):
    total_mib: int
    available_mib: int
    some_avg10: float
    full_avg10: float
    load1: float


def parse_sample(meminfo: str, pressure: str, loadavg: str) -> Sample:
    mem = {}
    for line in meminfo.splitlines():
        key, _, value = line.partition(":")
        if key in {"MemTotal", "MemAvailable"}:
            number, unit = value.split()
            if key in mem or unit != "kB" or not number.isdigit():
                raise ValueError("invalid meminfo")
            mem[key] = int(number) // 1024
    psi = {}
    for line in pressure.splitlines():
        kind, *fields = line.split()
        if kind in {"some", "full"}:
            matches = [v.removeprefix("avg10=") for v in fields if v.startswith("avg10=")]
            if len(matches) != 1 or kind in psi:
                raise ValueError("invalid PSI")
            psi[kind] = float(matches[0])
    total, available = mem["MemTotal"], mem["MemAvailable"]
    some, full = psi["some"], psi["full"]
    load = float(loadavg.split()[0])
    if not (0 <= available <= total and total > 0):
        raise ValueError("invalid memory capacity")
    if not (0 <= some <= 100 and 0 <= full <= 100 and math.isfinite(load) and load >= 0):
        raise ValueError("invalid pressure or load")
    return Sample(total, available, some, full, load)


def collect_sample() -> Sample:
    return parse_sample(
        Path("/proc/meminfo").read_text(encoding="utf-8"),
        Path("/proc/pressure/memory").read_text(encoding="utf-8"),
        Path("/proc/loadavg").read_text(encoding="utf-8"),
    )


def evaluate(samples: list[Sample], cpus: int, requested_mib: int, reserved_mib: int) -> dict:
    """Reserve existing extra caps again, conservatively covering their possible growth."""
    if not samples or cpus <= 0 or requested_mib <= 0 or reserved_mib < 0:
        raise ValueError("invalid budget input")
    total = samples[0].total_mib
    if any(sample.total_mib != total for sample in samples):
        raise ValueError("memory capacity changed while sampling")
    available = min(sample.available_mib for sample in samples)
    reserve = max(MIN_RESERVE_MIB, (total + 3) // 4)
    some = max(sample.some_avg10 for sample in samples)
    full = max(sample.full_avg10 for sample in samples)
    load_per_cpu = max(sample.load1 for sample in samples) / cpus
    available_budget = max(
        0, min(ADDITIONAL_CAP_MIB - reserved_mib, available - reserve - reserved_mib)
    )
    reasons = []
    if requested_mib > available_budget:
        reasons.append("insufficient_memory_budget")
    if some >= MAX_SOME_AVG10 or full >= MAX_FULL_AVG10:
        reasons.append("memory_pressure")
    if load_per_cpu >= MAX_LOAD_PER_CPU:
        reasons.append("cpu_load")
    pressure_blocked = "memory_pressure" in reasons or "cpu_load" in reasons
    return {
        "status": "BLOCKED" if reasons else "CANDIDATE",
        "reasons": reasons,
        "sample_count": len(samples),
        "total_mib": total,
        "min_available_mib": available,
        "desktop_reserve_mib": reserve,
        "additional_cap_mib": ADDITIONAL_CAP_MIB,
        "existing_offload_caps_mib": reserved_mib,
        "requested_mib": requested_mib,
        "max_additional_mib": 0 if pressure_blocked else available_budget,
        "max_psi_some_avg10": some,
        "max_psi_full_avg10": full,
        "max_load1_per_cpu": round(load_per_cpu, 3),
        "gpu": "NOT_VERIFIED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True, help="read-only preflight")
    parser.add_argument(
        "--requested-mib", type=int, required=True, help="full proposed cgroup cap"
    )
    parser.add_argument(
        "--reserved-mib", type=int, required=True,
        help="sum of existing additional offload caps (0 if none)",
    )
    args = parser.parse_args()
    if args.requested_mib <= 0 or args.reserved_mib < 0:
        parser.error("requested-mib must be positive and reserved-mib nonnegative")
    # Never mistake this execution sandbox for the actual workstation.
    if os.environ.get("AGENT_EXECUTION_MODE") != "workstation":
        print(json.dumps({"status": "UNVERIFIED", "reason": "workstation_mode_required"}))
        return 2
    try:
        cpus = len(os.sched_getaffinity(0))
        samples = []
        for index in range(6):
            if index:
                time.sleep(3)
            samples.append(collect_sample())
        result = evaluate(samples, cpus, args.requested_mib, args.reserved_mib)
    except (OSError, ValueError, KeyError, IndexError):
        print(json.dumps({"status": "UNVERIFIED", "reason": "host_evidence_unavailable"}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "CANDIDATE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
