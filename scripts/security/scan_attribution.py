#!/usr/bin/env python3
"""Non-authenticating attribution for authorized HTTP security scans.

Headers identify the GitHub run in access logs; they are not credentials,
cannot authorize targets and must never be used alone as a WAF bypass.
SSH and raw TLS handshakes have no HTTP headers.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
import runpy

REPOSITORY = "nabla-compose"
IDENTITY = runpy.run_path(str(Path(__file__).with_name("scan_identity_contract.py")))
HTTP_TOOLS = IDENTITY["HTTP_HELPERS"]
NON_HTTP_TOOLS = IDENTITY["NON_HTTP_SCANNERS"]
RUN_ID = IDENTITY["RUN_ID"]


def scan_run_ref(tool: str, environ: Mapping[str, str] | None = None) -> str:
    if tool not in HTTP_TOOLS | NON_HTTP_TOOLS:
        raise ValueError("unapproved scanner identifier")
    env = os.environ if environ is None else environ
    run = env.get("GITHUB_RUN_ID") or env.get("NABLA_SCAN_RUN_ID")
    if not isinstance(run, str) or not RUN_ID.fullmatch(run):
        raise ValueError("valid GITHUB_RUN_ID or manual NABLA_SCAN_RUN_ID required")
    return IDENTITY["marker"](REPOSITORY, tool, run)


def http_scan_headers(tool: str, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    if tool not in HTTP_TOOLS:
        raise ValueError("HTTP attribution cannot be sent by this scanner")
    return {
        "User-Agent": IDENTITY["user_agent"](REPOSITORY, tool),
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
