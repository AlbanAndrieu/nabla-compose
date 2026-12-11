#!/usr/bin/env python3
"""Non-authenticating attribution for authorized HTTP security scans.

Headers identify the GitHub run in access logs; they are not credentials,
cannot authorize targets and must never be used alone as a WAF bypass.
SSH and raw TLS handshakes have no HTTP headers.
"""
from __future__ import annotations

import os
import re
from collections.abc import Mapping

REPOSITORY = "nabla-compose"
HTTP_TOOLS = frozenset({"nuclei", "httpx", "testssl", "head", "zap", "retire"})
NON_HTTP_TOOLS = frozenset({"ssh-audit", "pqcscan-ssh", "pqcscan-tls", "nmap", "amass", "checkdmarc", "nuclei-dns", "prowler", "opengrep", "trivy"})
RUN_ID = re.compile(r"^(?:[0-9]{1,20}|manual-[A-Za-z0-9-]{1,32})$")


def scan_run_ref(tool: str, environ: Mapping[str, str] | None = None) -> str:
    if tool not in HTTP_TOOLS | NON_HTTP_TOOLS:
        raise ValueError("unapproved scanner identifier")
    env = os.environ if environ is None else environ
    run = env.get("GITHUB_RUN_ID") or env.get("NABLA_SCAN_RUN_ID")
    if not isinstance(run, str) or not RUN_ID.fullmatch(run):
        raise ValueError("valid GITHUB_RUN_ID or manual NABLA_SCAN_RUN_ID required")
    return f"{REPOSITORY}/{tool}/{run}"


def http_scan_headers(tool: str, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    if tool not in HTTP_TOOLS:
        raise ValueError("HTTP attribution cannot be sent by this scanner")
    return {
        "User-Agent": f"Nabla-Security-Scan/1.0 ({REPOSITORY}; {tool})",
        "X-Nabla-Scan": scan_run_ref(tool, environ),
    }


def scan_httpx_args(environ: Mapping[str, str] | None = None) -> list[str]:
    """Arguments for a future, explicitly approved ProjectDiscovery httpx job."""
    headers = http_scan_headers("httpx", environ)
    return [arg for key, value in headers.items() for arg in ("-H", f"{key}: {value}")]


def scan_testssl_args(environ: Mapping[str, str] | None = None) -> list[str]:
    """Only HTTP header probes are tagged; TLS ClientHello is not."""
    headers = http_scan_headers("testssl", environ)
    return ["--user-agent", headers["User-Agent"],
            "--reqheader", "X-Nabla-Scan: " + headers["X-Nabla-Scan"]]
