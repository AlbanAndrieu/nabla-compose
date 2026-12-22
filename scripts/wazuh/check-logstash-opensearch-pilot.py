#!/usr/bin/env python3
"""Read-only Wazuh -> Logstash -> shared OpenSearch pilot check.

The operator activates the forwarding profile separately; opensearch-security
starts by default since the owner decision of 2026-12-22 (loopback port only). This tool
never creates resources, sends alerts, installs images or changes TrueNAS.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
OPENSEARCH = "http://127.0.0.1:9201"


def check() -> None:
    wazuh = (ROOT / "apps/wazuh/compose.yml").read_text(encoding="utf-8")
    pipeline = (ROOT / "apps/wazuh/config/logstash/wazuh-opensearch.conf").read_text(encoding="utf-8")
    search = (ROOT / "apps/opensearch/compose.yml").read_text(encoding="utf-8")
    required = (
        ('- forwarding', wazuh),
        ('wazuh_logs:/var/ossec/logs:ro', wazuh),
        ('wazuh.indexer:', wazuh),
        ('wazuh.dashboard:', wazuh),
        ('/var/ossec/logs/alerts/alerts.json', pipeline),
        ('opensearch-security:9200', pipeline),
        ('wazuh-alerts-4.x-', pipeline),
        ('DISABLE_SECURITY_PLUGIN: "true"', search),
        ('127.0.0.1:${OPENSEARCH_SECURITY_PORT:-9201}:9200', search),
    )
    missing = [needle for needle, content in required if needle not in content]
    if missing:
        raise ValueError(f"Wazuh pilot contract missing: {', '.join(missing)}")
    if "profiles:\n      - forwarding" not in wazuh:
        raise ValueError("forwarding must be opt-in")
    print("CODED: Logstash/OpenSearch pilot isolated; runtime NOT_RUN; TLS/RBAC NO_GO")


def read_json(path: str) -> dict:
    req = urllib.request.Request(OPENSEARCH + path, method="GET")
    with urllib.request.urlopen(req, timeout=5) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise ValueError("Unexpected OpenSearch JSON")
    return payload


def runtime() -> None:
    if os.environ.get("NABLA_WAZUH_PILOT_RUNTIME_APPROVED") != "YES":
        raise ValueError("Runtime read-only probe requires NABLA_WAZUH_PILOT_RUNTIME_APPROVED=YES")
    check()
    try:
        health = read_json("/_cluster/health")
        count = read_json("/wazuh-alerts-4.x-*/_count")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ValueError(f"OpenSearch loopback probe unverified: {type(exc).__name__}") from exc
    n = count.get("count")
    if not isinstance(n, int) or n < 1:
        raise ValueError("No Wazuh alerts indexed; pilot NOT_ACCEPTED")
    print(json.dumps({"clusterStatus": health.get("status", "unknown"), "indexedAlerts": n,
                      "parity": "NOT_VERIFIED", "security": "NO_GO_HTTP_NO_RBAC",
                      "ram": "NOT_MEASURED"}, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    try:
        runtime() if args.runtime else check()
        return 0
    except ValueError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
