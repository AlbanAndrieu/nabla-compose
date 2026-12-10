#!/usr/bin/env python3
"""Prepare OASM capacity evidence from offline Prometheus range exports."""

import argparse
import datetime as dt
import json
import math
from pathlib import Path
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
STEP = 60
HOURS = 24
POINTS = HOURS * 3600 // STEP + 1
MAX_BYTES = 256 * 1024
SELECTOR = 'job="truenas_node",instance="172.17.0.24:9100"'
LABELS = {"job": "truenas_node", "instance": "172.17.0.24:9100"}


def require(condition, message="invalid capacity evidence"):
    if not condition:
        raise ValueError(message)


def bounds(end, now):
    stamp = dt.datetime.strptime(end, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    require(stamp.strftime("%Y-%m-%dT%H:%M:%SZ") == end)
    require(stamp.second == 0 and dt.timedelta(0) <= now - stamp <= dt.timedelta(hours=48))
    finish = int(stamp.timestamp())
    return finish - HOURS * 3600, finish


def queries(mountpoint):
    require(re.fullmatch(r"/mnt/cpool(?:/[A-Za-z0-9_-]+)+", mountpoint) is not None)
    memory = "node_memory_MemAvailable_bytes{" + SELECTOR + "}"
    disk = 'node_filesystem_avail_bytes{' + SELECTOR + ',mountpoint="' + mountpoint + '"}'
    cpu = 'node_cpu_seconds_total{' + SELECTOR + ',mode="idle"}'
    up = "up{" + SELECTOR + "}"

    def sampled(metric):
        return f"min_over_time({metric}[1m]) and (count_over_time({metric}[1m]) >= 3)"

    return {
        "memory": sampled(memory),
        "cpu": f"sum by (job, instance) (rate({cpu}[1m]) and (count_over_time({cpu}[1m]) >= 3))",
        "disk": sampled(disk),
        "up": sampled(up),
    }


def read_series(path, start, end, extra_labels):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES)
    body = json.loads(raw)
    require(isinstance(body, dict) and body.get("status") == "success")
    require(not body.get("warnings") and not body.get("infos"))
    data = body["data"]
    require(data["resultType"] == "matrix" and len(data["result"]) == 1)
    series = data["result"][0]
    labels = series["metric"]
    require(all(labels.get(key) == value for key, value in (LABELS | extra_labels).items()))
    values = series["values"]
    require(len(values) == POINTS)
    minimum = math.inf
    for expected, pair in zip(range(start, end + 1, STEP), values):
        require(isinstance(pair, list) and len(pair) == 2)
        timestamp, value = pair
        require(type(timestamp) in (int, float) and timestamp == expected)
        require(isinstance(value, str) and len(value) <= 64)
        number = float(value)
        require(math.isfinite(number) and 0 <= number <= 2**53)
        if path.name == "up.json":
            require(number == 1)
        minimum = min(minimum, number)
    return minimum


def evidence(folder, mountpoint, end, now):
    queries(mountpoint)
    start, finish = bounds(end, now)
    read_series(folder / "up.json", start, finish, {})
    memory = read_series(folder / "memory.json", start, finish, {})
    cpu = read_series(folder / "cpu.json", start, finish, {})
    disk = read_series(folder / "disk.json", start, finish, {"mountpoint": mountpoint})
    # Start from the blank canonical template; never refresh old attestations.
    preflight = runpy.run_path(str(ROOT / "scripts/security/prepare-ctem-oasm.py"))
    result = preflight["read_evidence"](preflight["TEMPLATE"])
    preflight["validate"](result)
    require(result["observed_at"] is None and all(
        value is None for section in preflight["SECTIONS"] for value in result[section].values()
    ))
    result["observed_at"] = end
    result["truenas"].update(observation_hours=HOURS, min_available_mib=math.floor(memory / 2**20),
                             min_idle_millicores=math.floor(cpu * 1000), free_data_mib=math.floor(disk / 2**20))
    preflight["validate"](result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--queries", action="store_true")
    mode.add_argument("--from-export", type=Path)
    parser.add_argument("--mountpoint", required=True)
    parser.add_argument("--end", required=True, help="UTC minute, YYYY-MM-DDTHH:MM:00Z")
    args = parser.parse_args()
    try:
        now = dt.datetime.now(dt.timezone.utc)
        start, end = bounds(args.end, now)
        if args.queries:
            result = {key: {"query": query, "start": start, "end": end, "step": STEP}
                      for key, query in queries(args.mountpoint).items()}
        else:
            result = evidence(args.from_export, args.mountpoint, args.end, now)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        print("OASM capacity: missing or invalid export; no evidence generated", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
