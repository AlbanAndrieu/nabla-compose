#!/usr/bin/env python3
"""Export a bounded smartctl snapshot to node_exporter textfile format.

--check is read-only and does not probe devices. --once requires root on TrueNAS;
no Docker socket, system package installation, network request, or dataset erase.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

DEST = Path("/mnt/cpool/prometheus/textfile")
DEVICE_RE = re.compile(r"^/dev/[a-zA-Z0-9._/-]+$")
DEVICE_TYPE_RE = re.compile(r"^[a-zA-Z0-9,._+-]+$")
TIMEOUT = 25


def parse_scan(text: str) -> list[tuple[str, str | None]]:
    found: dict[str, str | None] = {}
    for raw in text.splitlines():
        bits = raw.partition("#")[0].strip().split()
        if not bits or not DEVICE_RE.fullmatch(bits[0]):
            continue
        dev_type = None
        if len(bits) >= 3 and bits[1] == "-d" and DEVICE_TYPE_RE.fullmatch(bits[2]):
            dev_type = bits[2]
        elif len(bits) != 1:
            continue
        found[bits[0]] = dev_type
    return sorted(found.items())


def render_device(device: str, data: dict, usable: bool) -> list[str]:
    label = json.dumps(device, ensure_ascii=True)
    lines = [f'nabla_smart_device_probe_success{{device={label}}} {int(usable)}']
    if not usable:
        return lines
    health = data.get("smart_status", {}).get("passed")
    if type(health) is bool:
        lines.append(f'nabla_smart_device_health_passed{{device={label}}} {int(health)}')
    temp = data.get("temperature", {}).get("current")
    if isinstance(temp, (int, float)) and not isinstance(temp, bool) and -100 < temp < 500:
        lines.append(f'nabla_smart_device_temperature_celsius{{device={label}}} {temp}')
    hours = data.get("power_on_time", {}).get("hours")
    if isinstance(hours, (int, float)) and not isinstance(hours, bool) and 0 <= hours < 10**9:
        lines.append(f'nabla_smart_device_power_on_hours{{device={label}}} {hours}')
    return lines


def collect() -> str:
    scan = subprocess.run(
        ["smartctl", "--scan-open"], capture_output=True, text=True, timeout=TIMEOUT,
        check=False,
    )
    devices = parse_scan(scan.stdout)
    if not devices:
        raise RuntimeError("no devices found by smartctl --scan-open")
    lines = [
        "# HELP nabla_smart_collector_last_success_timestamp_seconds Last successful host SMART collection time.",
        "# TYPE nabla_smart_collector_last_success_timestamp_seconds gauge",
        "# HELP nabla_smart_device_probe_success 1 if SMART JSON was parsed and device was accessible.",
        "# TYPE nabla_smart_device_probe_success gauge",
        "# HELP nabla_smart_device_health_passed SMART health status if supported.",
        "# TYPE nabla_smart_device_health_passed gauge",
        "# HELP nabla_smart_device_temperature_celsius SMART temperature when available.",
        "# TYPE nabla_smart_device_temperature_celsius gauge",
        "# HELP nabla_smart_device_power_on_hours Device power-on hours when available.",
        "# TYPE nabla_smart_device_power_on_hours gauge",
    ]
    good = 0
    for device, devtype in devices:
        cmd = ["smartctl", "-j", "-a"]
        if devtype:
            cmd.extend(["-d", devtype])
        cmd.append(device)
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=TIMEOUT, check=False,
            )
            data = json.loads(proc.stdout)
            usable = isinstance(data, dict) and (proc.returncode & 3) == 0
        except (json.JSONDecodeError, subprocess.TimeoutExpired, OSError):
            data, usable = {}, False
        lines.extend(render_device(device, data, usable))
        good += int(usable)
    if good == 0:
        raise RuntimeError("no readable SMART devices; preserving last textfile for stale alert")
    lines.append(f"nabla_smart_collector_last_success_timestamp_seconds {int(time.time())}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="read-only preflight")
    mode.add_argument("--once", action="store_true", help="collect host SMART metrics")
    args = parser.parse_args()
    if args.check:
        print("SMART_TEXTFILE_CODED; runtime NOT_RUN; destination=" + str(DEST))
        return 0
    if os.geteuid() != 0:
        print("ERROR: --once requires a TrueNAS root cron", file=sys.stderr)
        return 2
    if shutil.which("smartctl") is None:
        print("ERROR: smartctl not available on the TrueNAS host", file=sys.stderr)
        return 2
    if DEST.is_symlink() or DEST.parent.is_symlink():
        print("ERROR: refusing symlink in output directory", file=sys.stderr)
        return 2
    try:
        # Existing application-owned /mnt/cpool/prometheus dataset only;
        # never create a new ZFS dataset or arbitrary top-level directory.
        if not DEST.parent.is_dir():
            raise RuntimeError("Prometheus dataset missing")
        DEST.mkdir(mode=0o755, exist_ok=True)
        payload = collect()
        fd, name = tempfile.mkstemp(prefix=".smartctl-", dir=DEST, text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                file.write(payload)
                file.flush()
                os.fsync(file.fileno())
            os.chmod(name, 0o644)
            os.replace(name, DEST / "smartctl.prom")
        finally:
            if os.path.exists(name):
                os.unlink(name)
    except (OSError, RuntimeError) as error:
        print(f"ERROR: SMART export not committed: {error}", file=sys.stderr)
        return 2
    print("SMART_TEXTFILE_UPDATED; collector=smartctl, no InfluxDB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
