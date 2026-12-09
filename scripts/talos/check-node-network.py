#!/usr/bin/env python3
"""Read-only check: each Talos node runs the static address, route and hostname of config/talos/nodes.

It reads only the network section and hostname of the running machine config and prints no diff,
so the cluster CA and join token never reach the terminal. `patch --dry-run` cannot be this check:
Talos appends list items, so a converged node still shows "+" lines, and applying the patch again
would duplicate them (seen on all four nodes, 09/12).

Exit 0: every node converged (duplicates are only warned); 1: drift; 2: a node did not answer.
Needs TALOSCONFIG (operator client, scripts/talos/configure-operator-client.sh).
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]
NODES = ("taloscp01", "taloswk01", "taloswk02", "taloswkws")


def expected(name: str) -> tuple[dict, str]:
    machine, hostname = yaml.safe_load_all((ROOT / f"config/talos/nodes/{name}.yaml").read_text(encoding="utf-8"))
    [interface] = machine["machine"]["network"]["interfaces"]
    return interface, hostname["hostname"]


def running(address: str) -> tuple[list[dict], str | None]:
    # v1alpha1 is the active config; "persistent" is the on-disk copy.
    result = subprocess.run(["talosctl", "-n", address, "get", "machineconfig", "v1alpha1", "-o", "yaml"],
                            capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError((result.stderr.strip().splitlines() or ["talosctl failed"])[-1])
    docs = [config for resource in yaml.safe_load_all(result.stdout)
            if isinstance((resource or {}).get("spec"), str)
            for config in yaml.safe_load_all(resource["spec"]) if config]
    network = next(d for d in docs if "machine" in d)["machine"].get("network") or {}
    hostnames = [d.get("hostname") for d in docs if d.get("kind") == "HostnameConfig"]
    return network.get("interfaces") or [], hostnames[-1] if hostnames else network.get("hostname")


def problems(want: dict, want_host: str, interfaces: list[dict], host: str | None) -> tuple[list[str], list[str]]:
    """(drift, warnings) of one node."""
    mac = want["deviceSelector"]["hardwareAddr"]
    mine = [i for i in interfaces if (i.get("deviceSelector") or {}).get("hardwareAddr") == mac]
    if not mine:
        return [f"no interface for {mac}"], []
    drift = []
    for interface in mine:
        for key in ("dhcp", "addresses", "routes"):
            if interface.get(key) != want[key] and f"{key} {interface.get(key)}" not in drift:
                drift.append(f"{key} {interface.get(key)}")
    if host != want_host:
        drift.append(f"hostname {host!r}")
    warnings = [f"{len(mine)} identical entries for {mac}"] if len(mine) > 1 and not drift else []
    return drift, warnings


def main() -> int:
    status = 0
    for name in NODES:
        want, want_host = expected(name)
        address = want["addresses"][0].split("/")[0]
        try:
            drift, warnings = problems(want, want_host, *running(address))
        except (RuntimeError, StopIteration, subprocess.TimeoutExpired, yaml.YAMLError) as exc:
            print(f"UNVERIFIED: {name} {address}: {exc}")
            status = max(status, 2)
            continue
        print(f"{'DRIFT' if drift else 'OK'}: {name} {address}" + "".join(f"; {p}" for p in drift + warnings))
        status = max(status, 1 if drift else 0)
    return status


if __name__ == "__main__":
    sys.exit(main())
