"""LAN clients reach Loki, Mimir, Tempo and Alloy through an allowlist: no administration route is served."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps/grafana"
SERVICES = yaml.safe_load((APP / "compose.yml").read_text(encoding="utf-8"))["services"]
CONF = (APP / "config/observability-gateway.conf").read_text(encoding="utf-8")
SERVERS = {re.search(r"listen (\d+);", s)[1]: s for s in re.split(r"\n  server \{", CONF)[1:]}
ALLOWED = {
    "3100": {
        "/ready": "GET",
        "/metrics": "GET",
        "/loki/api/v1/push": "POST",
        "/loki/api/v1/query_range": "GET POST",
        "/loki/api/v1/rules": "GET",
    },
    "9009": {"/ready": "GET", "/metrics": "GET", "/api/v1/push": "POST", "/prometheus/api/v1/query": "GET POST"},
    "12345": {"/metrics": "GET", "/-/ready": "GET", "/-/healthy": "GET"},
    "3200": {"/ready": "GET", "/metrics": "GET", "/api/traces/0af7651916cd43dd8448eb211c80319c": "GET"},
}
DENIED = (
    "/ingester/shutdown",
    "/ingester/prepare_shutdown",
    "/flush",
    "/config",
    "/",
    "/-/reload",
    "/-/support",
    "/graph",
    "/api/v0/web/components",
    "/ring",
    "/services",
    "/shutdown",
    "/log_level",
    "/debug/pprof/",
    "/loki/api/v1/delete",
    "/otlp/v1/metrics",
    "/api/v1/alerts",
    "/ready/x",
)


def methods(port: str, path: str) -> str | None:
    """Methods served for a path; None when only the final 403 matches."""
    for kind, pattern, body in re.findall(r"location (=|~) (\S+) \{\n(.*?)\n    \}", SERVERS[port], re.S):
        if path == pattern if kind == "=" else re.search(pattern, path):
            return re.search(r"limit_except ([A-Z ]+) \{ deny all; \}", body)[1]
    return None


def test_backends_are_published_by_the_gateway_only() -> None:
    for name in ("loki", "mimir", "tempo"):
        assert "ports" not in SERVICES[name]
    gateway = SERVICES["observability-gateway"]
    assert {p.rsplit(":", 1)[1] for p in gateway["ports"]} == set(SERVERS) == set(ALLOWED)
    assert gateway["read_only"] is True and gateway["cap_drop"] == ["ALL"] and gateway["user"] == "101:101"
    assert "environment" not in gateway and len(gateway["volumes"]) == 1


def test_alloy_publishes_only_syslog_to_the_lan() -> None:
    ports = SERVICES["alloy"]["ports"]
    otlp = [p for p in ports if p.endswith((":4319", ":4320"))]
    assert len(otlp) == 2 and all(p.startswith("${ALLOY_OTLP_BIND_ADDRESS:-127.0.0.1}:") for p in otlp)
    assert [p.rsplit(":", 1)[1] for p in ports if p not in otlp] == ["1514/udp"]


@pytest.mark.parametrize("port", ALLOWED)
def test_only_the_used_routes_are_served(port: str) -> None:
    for path, expected in ALLOWED[port].items():
        assert methods(port, path) == expected, path
    for path in DENIED:
        assert methods(port, path) is None, path
    assert re.search(r"location / \{\n      return 403;\n    \}", SERVERS[port])


def test_the_normalised_path_is_forwarded() -> None:
    targets = re.findall(r"proxy_pass (\S+);", CONF)
    assert targets and all(t.startswith("http://$backend$uri") for t in targets)
    assert "$request_uri" not in CONF


def test_internal_clients_do_not_depend_on_the_gateway() -> None:
    config = APP / "config"
    for name in ("alloy.alloy", "loki.yml", "grafana-datasources.yml"):
        assert "observability-gateway" not in (config / name).read_text(encoding="utf-8")
    assert "http://loki:3100/loki/api/v1/push" in (config / "alloy.alloy").read_text(encoding="utf-8")
