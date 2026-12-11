#!/usr/bin/env python3
"""Check R7000 reservations for Talos and a private LAN inventory (read-only).

The Netgear R7000 serves DHCP on 172.17.0.0/24 with a pool of .2-.254 since pfSense left
(18/11): a node without a reservation can see its static address leased to another client.
Its stock firmware has no API, so reservations are added by hand (ADVANCED > Setup > LAN
Setup > Address Reservation) and this script only checks them: it reads the LAN setup page
with HTTP basic auth and looks for each node MAC next to its address.

Expected nodes come from the repository: MACs from terraform/{truenas,workstation}/variables.tofu,
addresses from config/talos/nodes/<name>.yaml. Other devices are read from a private TSV
(default ~/.config/nabla/r7000-reservations.tsv); --talos-only retains the original check.

  bw-session run python3 scripts/talos/r7000-dhcp-reservations.py check

Exit 0: every expected reservation present; 1: reservation missing; 2: unverified (inventory,
no credential, router
unreachable or refused, unexpected page). The admin password comes from R7000_ADMIN_PASSWORD
or from the Vaultwarden item nabla/prod/r7000 (with BW_SESSION); it is never printed.
"""
from __future__ import annotations

import argparse
import base64
import ipaddress
import json
from collections import Counter
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
ITEM = "nabla/prod/r7000"
# shortcut: plain HTTP, the stock firmware serves its LAN UI without TLS; LAN-only target.
DEFAULT_URL = "http://172.17.0.1/LAN_lan.htm"
MAC = r"([0-9a-f]{2}(?::[0-9a-f]{2}){5})"
# Pages without table rows (JS arrays): how far from the MAC its address may sit.
WINDOW = 120
INVENTORY_LIMIT = 64 * 1024
LAN = ipaddress.ip_network("172.17.0.0/24")
DEFAULT_INVENTORY = Path.home() / ".config/nabla/r7000-reservations.tsv"


class Unverified(Exception):
    pass


def expected_nodes(root: Path = ROOT) -> dict[str, tuple[str, str]]:
    """name -> (address, mac) for every node file that has a MAC in the OpenTofu variables."""
    tofu = "\n".join((root / f"terraform/{d}/variables.tofu").read_text(encoding="utf-8")
                     for d in ("truenas", "workstation"))
    nodes = {}
    for path in sorted((root / "config/talos/nodes").glob("talos*.yaml")):
        name = path.stem
        mac = (re.search(rf"\b{name} = \{{[^}}]*?\bmac\s*=\s*\"{MAC}\"", tofu)
               or re.search(rf"\bname\s*=\s*\"{name}\"[^}}]*?\bmac\s*=\s*\"{MAC}\"", tofu))
        address = re.search(r"-\s*(172\.17\.0\.\d+)/24", path.read_text(encoding="utf-8"))
        if mac and address:  # taloswk01-factory.yaml is a patch, not a node
            nodes[name] = (address.group(1), mac.group(1))
    return nodes


def private_inventory(path: Path) -> dict[str, tuple[str, str]]:
    """Read an owner-only TSV without following a leaf symlink or blocking on a FIFO."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
                # Indique la correction : un umask 002 crée l'inventaire en 0660.
                raise Unverified(f"inventory must be an owner-only regular file (chmod 600 {path})")
            raw = stream.read(INVENTORY_LIMIT + 1)
        if len(raw) > INVENTORY_LIMIT:
            raise Unverified("inventory exceeds size limit")
        lines = raw.decode("utf-8").splitlines()
        if not lines or lines[0] != "name\tip\tmac" or not 1 <= len(lines) - 1 <= 253:
            raise Unverified("inventory must have name/ip/mac TSV header and device rows")
        devices = {}
        for line in lines[1:]:
            name, address, mac = line.split("\t")
            ip = ipaddress.ip_address(address)
            mac = mac.lower().replace("-", ":")
            if (
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}", name)
                or ip not in LAN
                or not LAN.network_address + 2 <= ip < LAN.broadcast_address
                or str(ip) != address
                or re.fullmatch(MAC, mac) is None
                or name.casefold() in {key.casefold() for key in devices}
            ):
                raise Unverified("invalid or duplicate inventory row")
            devices[name] = (address, mac)
        return devices
    except (OSError, UnicodeError, ValueError):
        raise Unverified("private inventory missing, unreadable or invalid") from None


def expected_reservations(path: Path | None, root: Path = ROOT, *, allow_ip_conflicts: bool = False) -> dict[str, tuple[str, str]]:
    nodes = expected_nodes(root)
    if not {"taloscp01", "taloswk01", "taloswk02", "taloswkws"} <= nodes.keys():
        raise Unverified("incomplete Talos configuration")
    if path is not None:
        extra = private_inventory(path)
        if {name.casefold() for name in nodes} & {name.casefold() for name in extra}:
            raise Unverified("private inventory duplicates a Talos node")
        nodes.update(extra)
    addresses = [address for address, _ in nodes.values()]
    macs = [mac.lower() for _, mac in nodes.values()]
    if (not allow_ip_conflicts and len(set(addresses)) != len(nodes)) or len(set(macs)) != len(nodes):
        raise Unverified("duplicate expected IP or MAC")
    return nodes


def ip_conflicts(nodes: dict[str, tuple[str, str]]) -> set[str]:
    counts = Counter(address for address, _ in nodes.values())
    return {name for name, (address, _) in nodes.items() if counts[address] > 1}


def reconcile(nodes: dict[str, tuple[str, str]], observations: dict[str, dict[str, tuple[str, str]]]) -> dict:
    """Compare private, operator-normalized exports; no API writes or identity assertions."""
    conflicts = ip_conflicts(nodes)
    rows = []
    for name, (address, mac) in nodes.items():
        statuses = {}
        for source in ("netbox", "scanopy", "ntopng"):
            if name in conflicts:
                status = "REVIEW_REQUIRED"
            elif source not in observations:
                status = "NOT_RUN"
            else:
                pairs = set(observations[source].values())
                competing = any((ip == address and observed_mac != mac) or
                                (observed_mac == mac and ip != address) for ip, observed_mac in pairs)
                if competing:
                    status = "REVIEW_REQUIRED"
                elif (address, mac) in pairs:
                    status = "PAIR_MATCH"
                else:
                    status = "NOT_OBSERVED"
            statuses[source] = status
        rows.append({"name": name, "ip": address, "mac": mac, "reservation_conflict": name in conflicts,
                     "sources": statuses})
    return {"schema_version": 1, "source": "operator-declared-r7000-reservations",
            "identity_verified": False, "runtime_verified": False, "write_authorized": False,
            "rows": rows}


def missing(page: str, nodes: dict[str, tuple[str, str]]) -> list[str]:
    text = page.lower().replace("-", ":")
    if "reserv" not in text:
        raise Unverified("unexpected page (no address reservation table: other admin session or firmware change)")
    # One table row per reservation, so an address reserved for another MAC never counts.
    rows = re.split(r"<tr\b", text) if "<tr" in text else None
    absent = []
    for name, (address, mac) in nodes.items():
        ip = re.compile(rf"(?<![\d.]){re.escape(address)}(?!\d)")
        if rows is not None:
            found = any(mac in row and ip.search(row) for row in rows)
        else:
            found = any(ip.search(text, max(0, m.start() - WINDOW), m.end() + WINDOW)
                        for m in re.finditer(re.escape(mac), text))
        if not found:
            absent.append(name)
    return absent


def password() -> str:
    value = os.environ.get("R7000_ADMIN_PASSWORD", "")
    if not value and os.environ.get("BW_SESSION"):
        result = subprocess.run(["bw", "get", "password", ITEM], capture_output=True, text=True, timeout=60)
        value = result.stdout.strip() if result.returncode == 0 else ""
    if not value:
        raise Unverified(f"no R7000 admin password: set R7000_ADMIN_PASSWORD or create the Vaultwarden item {ITEM}")
    return value


def fetch(url: str, user: str, secret: str, timeout: float) -> str:
    token = base64.b64encode(f"{user}:{secret}".encode()).decode()
    request = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise Unverified(f"router answered HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise Unverified(f"router unreachable: {getattr(exc, 'reason', exc)}") from None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["check", "reconcile"])
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--user", default=os.environ.get("R7000_ADMIN_USER", "admin"))
    parser.add_argument("--timeout", type=float, default=10.0)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--inventory", type=Path, help="Private TSV (default under ~/.config/nabla)")
    scope.add_argument("--talos-only", action="store_true", help="Check only IaC-derived Talos VMs")
    for source in ("netbox", "scanopy", "ntopng"):
        parser.add_argument("--" + source, type=Path, help="Private normalized observation TSV")
    parser.add_argument("--output", type=Path, help="New owner-only reconciliation JSON")
    args = parser.parse_args(argv)
    exports = {source: getattr(args, source) for source in ("netbox", "scanopy", "ntopng") if getattr(args, source)}
    if args.command == "check" and (exports or args.output):
        parser.error("observation exports and output require reconcile")
    try:
        nodes = expected_reservations(None if args.talos_only else args.inventory or DEFAULT_INVENTORY,
                                      allow_ip_conflicts=True)
        conflicts = ip_conflicts(nodes)
        if args.command == "reconcile":
            report = reconcile(nodes, {source: private_inventory(path) for source, path in exports.items()})
            if args.output:
                fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(report, stream, indent=2)
                    stream.write("\n")
            print(f"reconcile: {len(nodes)} rows, {len(conflicts)} conflicting rows; no runtime or write authorization")
            return 1 if conflicts or any("REVIEW_REQUIRED" in row["sources"].values() for row in report["rows"]) else 0
        eligible = {name: pair for name, pair in nodes.items() if name not in conflicts}
        absent = missing(fetch(args.url, args.user, password(), args.timeout), eligible)
    except Unverified as exc:
        print(f"UNVERIFIED: {exc}")
        return 2
    except OSError:
        print("UNVERIFIED: private inventory or report unavailable")
        return 2
    for name, (address, mac) in nodes.items():
        status = "CONFLICT" if name in conflicts else "MISSING" if name in absent else "OK"
        print(f"{status}: {name} {address} {mac}")
    print(f"summary: {len(nodes) - len(absent) - len(conflicts)}/{len(nodes)} reserved; {len(conflicts)} conflicting rows")
    return 1 if absent or conflicts else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
