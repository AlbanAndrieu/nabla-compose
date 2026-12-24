#!/usr/bin/env python3
"""Prepare taloswk01 for the OpenHands control plane (H11 / SF-05); never starts a VM.

taloswk01: a dedicated 20 GiB zvol attached as a second VIRTIO disk (Talos
UserVolumeConfig `openhands`, config/talos/nodes/taloswk01-factory.yaml) and
4 GiB of fixed memory. Both workers lose their 1 GiB balloon floor: on 30/11
ballooning taloscp01 to its floor starved kube-apiserver.

Changes to taloswk01 are refused while it runs. Start the VMs afterwards with
resume-stopped-talos-vms.py. Rollback: stop the VM, delete the vm.device,
memory 2048 / min_memory 1024; the zvol is kept (data), destroy it by hand.
Run on TrueNAS as root from the canonical checkout: --apply needs the operational
profile guard next to this file. --check also works over stdin.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

WORKER = "taloswk01"
ZVOL = "cpool/k8s/talos-vms/taloswk01-openhands"
ZVOL_BYTES = 20 * 1024**3
MEMORY_MIB = {"taloswk01": 4096, "taloswk02": 2048}


def midclt(*parts: str, timeout: int = 90) -> object:
    out = subprocess.run(["midclt", "call", *parts], check=True,
                         capture_output=True, text=True, timeout=timeout).stdout
    return json.loads(out) if out.strip() else None


def plan(vms: list[dict], devices: list[dict], zvol_exists: bool) -> list[tuple]:
    """Ordered actions to converge; raises when taloswk01 must change while running."""
    by_name = {vm.get("name"): vm for vm in vms}
    if set(MEMORY_MIB) - set(by_name):
        raise ValueError("worker VM missing")
    actions: list[tuple] = []
    worker = by_name[WORKER]
    if not zvol_exists:
        actions.append(("create_zvol", ZVOL))
    path = f"/dev/zvol/{ZVOL}"
    if not any(d.get("vm") == worker["id"] and d.get("attributes", {}).get("path") == path
               for d in devices):
        actions.append(("attach_disk", worker["id"], path))
    for name, memory in MEMORY_MIB.items():
        vm = by_name[name]
        if vm.get("memory") != memory or vm.get("min_memory") is not None:
            actions.append(("update_memory", vm["id"], name, memory))
    running = worker.get("status", {}).get("state") != "STOPPED"
    if running and any(a[0] in ("attach_disk", "create_zvol") or
                       (a[0] == "update_memory" and a[2] == WORKER) for a in actions):
        raise ValueError(f"{WORKER} must be STOPPED to change its disks or memory")
    return actions


def apply(action: tuple) -> None:
    if action[0] == "create_zvol":
        midclt("pool.dataset.create", json.dumps({
            "name": ZVOL, "type": "VOLUME", "volsize": ZVOL_BYTES,
            "volblocksize": "16K", "sparse": False}))
    elif action[0] == "attach_disk":
        midclt("vm.device.create", json.dumps({
            "vm": action[1], "order": 1003,
            "attributes": {"dtype": "DISK", "path": action[2], "type": "VIRTIO"}}))
    elif action[0] == "update_memory":
        midclt("vm.update", str(action[1]),
               json.dumps({"memory": action[3], "min_memory": None}))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if not args.apply:
        return run(args)
    try:
        from operational_profile_state import legacy_mutation
        with legacy_mutation():
            return run(args)
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"REFUSED: VM preparation failed ({type(exc).__name__})", file=sys.stderr)
        return 2


def run(args: argparse.Namespace) -> int:
    vms = midclt("vm.query")
    devices = midclt("vm.device.query")
    zvol_exists = bool(midclt("pool.dataset.query", json.dumps([["id", "=", ZVOL]])))
    try:
        actions = plan(vms, devices, zvol_exists)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    for action in actions:
        print(("APPLY: " if args.apply else "PLAN: ") + " ".join(map(str, action)), flush=True)
        if args.apply:
            apply(action)
    print("OK: already converged" if not actions else
          "NEXT: resume-stopped-talos-vms.py, then just talos-factory-worker-check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
