"""Published ports are bound to one address, not to every one of the host (H04).

Without an address Docker listens on 0.0.0.0 and [::], so a port meant for the
LAN is also served on any other IPv4 or IPv6 address TrueNAS holds.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {"172.17.0.24", "127.0.0.1"}

# Reviewed exceptions: receive-wan-controls-h04, task 2.4.
LOOPBACK_CLIENT = "a host script or a documented command uses the loopback address"
EXCEPTIONS = {
    ("gatus", "8085"): LOOPBACK_CLIENT,
    ("langflow", "7860"): LOOPBACK_CLIENT,
    ("n8n", "30109"): LOOPBACK_CLIENT,
    ("openrag", "31060"): LOOPBACK_CLIENT,
    ("opensearch", "9200"): LOOPBACK_CLIENT,
    ("openwebui", "31028"): LOOPBACK_CLIENT,
    ("prometheus", "9090"): LOOPBACK_CLIENT,
    ("sample", "8091"): LOOPBACK_CLIENT,
    ("vaultwarden", "30032"): LOOPBACK_CLIENT,
    ("grafana", "30037"): "changed by the open observability ingress batch",
    ("grafana", "3100"): "changed by the open observability ingress batch",
    ("grafana", "3200"): "changed by the open observability ingress batch",
    ("grafana", "9009"): "changed by the open observability ingress batch",
    ("grafana", "4319"): "changed by the open observability ingress batch",
    ("grafana", "4320"): "changed by the open observability ingress batch",
    ("grafana", "12345"): "changed by the open observability ingress batch",
    ("pihole", "53"): "DNS also answers the host and its containers",
    ("traefik", "80"): "shared ingress",
    ("traefik", "443"): "shared ingress",
}


def default(value: object) -> str:
    return re.sub(r"\$\{\w+(?::?-([^}]*))?\}", lambda match: match.group(1) or "", str(value))


def bindings(port: object) -> tuple[str, str]:
    """Return (address, published port) of one Compose port entry."""
    if isinstance(port, dict):
        return default(port.get("host_ip", "")), default(port.get("published", ""))
    parts = default(port).split("/")[0].rsplit(":", 2)
    return (parts[0] if len(parts) == 3 else ""), (parts[-2] if len(parts) > 1 else "")


def unbound() -> set[tuple[str, str]]:
    found = set()
    for path in sorted((ROOT / "apps").glob("*/compose.yml")):
        services = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("services") or {}
        for service in services.values():
            for port in service.get("ports") or []:
                address, published = bindings(port)
                if address not in ALLOWED:
                    found.add((path.parent.name, published))
    return found


def test_binding_parser() -> None:
    assert bindings("172.17.0.24:${A_PORT:-9114}:9114") == ("172.17.0.24", "9114")
    assert bindings("9114:9114/udp") == ("", "9114")
    assert bindings({"target": 80, "published": "${B_PORT-31028}"}) == ("", "31028")


def test_ports_are_bound_to_the_lan_address_or_reviewed() -> None:
    open_ports = unbound()

    assert not open_ports - set(EXCEPTIONS), "bind these ports to 172.17.0.24"


def test_opensearch_performance_port_is_not_published() -> None:
    assert ":9600" not in (ROOT / "apps/opensearch/compose.yml").read_text(encoding="utf-8")
