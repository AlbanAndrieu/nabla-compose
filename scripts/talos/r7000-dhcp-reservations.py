#!/usr/bin/env python3
"""Check that the R7000 reserves each Talos node address for its MAC (read-only).

The Netgear R7000 serves DHCP on 172.17.0.0/24 with a pool of .2-.254 since pfSense left
(18/11): a node without a reservation can see its static address leased to another client.
Its stock firmware has no API, so reservations are added by hand (ADVANCED > Setup > LAN
Setup > Address Reservation) and this script only checks them: it reads the LAN setup page
with HTTP basic auth and looks for each node MAC next to its address.

Expected nodes come from the repository: MACs from terraform/{truenas,workstation}/variables.tofu,
addresses from config/talos/nodes/<name>.yaml.

  bw-session run python3 scripts/talos/r7000-dhcp-reservations.py check

Exit 0: every node reserved; 1: reservation missing; 2: unverified (no credential, router
unreachable or refused, unexpected page). The admin password comes from R7000_ADMIN_PASSWORD
or from the Vaultwarden item nabla/prod/r7000 (with BW_SESSION); it is never printed.
"""
from __future__ import annotations

import argparse
import base64
import os
from pathlib import Path
import re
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
    parser.add_argument("command", choices=["check"])
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--user", default=os.environ.get("R7000_ADMIN_USER", "admin"))
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)
    nodes = expected_nodes()
    try:
        absent = missing(fetch(args.url, args.user, password(), args.timeout), nodes)
    except Unverified as exc:
        print(f"UNVERIFIED: {exc}")
        return 2
    for name, (address, mac) in nodes.items():
        print(f"{'MISSING' if name in absent else 'OK'}: {name} {address} {mac}")
    print(f"summary: {len(nodes) - len(absent)}/{len(nodes)} reserved")
    return 1 if absent else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
