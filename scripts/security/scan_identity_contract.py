#!/usr/bin/env python3
"""Shared strict, NON-authenticating scanner identity contract (no network).

The marker and User-Agent are controlled by the requester. They help correlate
logs but NEVER prove legitimate origin, bypass a WAF, or grant access.
"""
from __future__ import annotations

import re

REPOSITORIES = frozenset({
    "nabla-compose", "nabla-site-alban", "nabla-site-bababou",
})
HTTP_SCANNERS = frozenset({"nuclei", "httpx", "testssl", "head", "zap"})
# Compose uses an explicitly scoped HTTP probe for retirement checks; do not
# silently expand the WAF correlator's public HTTP scanner allowlist.
HTTP_HELPERS = HTTP_SCANNERS | {"retire"}
NON_HTTP_SCANNERS = frozenset({
    "ssh-audit", "pqcscan-ssh", "pqcscan-tls", "nmap", "amass",
    "checkdmarc", "nuclei-dns", "prowler", "opengrep", "trivy",
})
RUN_ID = re.compile(r"^(?:[0-9]{1,20}|manual-[A-Za-z0-9-]{1,32})$")
MARKER_PREFIXES = tuple(sorted(repo + "/" for repo in REPOSITORIES))
USER_AGENT_PREFIX = "Nabla-Security-Scan/1.0 ("


def validate_run(repository: str, tool: str, run_id: str) -> None:
    if (repository not in REPOSITORIES or
            tool not in HTTP_HELPERS | NON_HTTP_SCANNERS or
            not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id)):
        raise ValueError("unapproved scanner run identity")


def marker(repository: str, tool: str, run_id: str) -> str:
    validate_run(repository, tool, run_id)
    return f"{repository}/{tool}/{run_id}"


def user_agent(repository: str, tool: str) -> str:
    if repository not in REPOSITORIES or tool not in HTTP_HELPERS:
        raise ValueError("unapproved HTTP scanner identity")
    return f"{USER_AGENT_PREFIX}{repository}; {tool})"
