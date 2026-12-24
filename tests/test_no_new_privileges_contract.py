"""Ratchet: every App service sets no-new-privileges, or is listed until proven.

The option makes setuid binaries and file capabilities inert. It is a no-op for an
image that has neither; any other image must be started with and without it first.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from tests.compose_files import tracked_compose_files

ROOT = Path(__file__).resolve().parents[1]
# May only shrink. Remove a service once its pinned image is proven, never add one
# without the setuid binary or file capability that it needs.
UNPROVEN: dict[str, set[str]] = {
    # sudo in the workspace terminal
    "code": {"code-server"},
    # java binary with file capabilities
    "graylog": {"graylog"},
    # image ships sudo; desktop session not proven
    "obsidian": {"obsidian"},
    # sets file capabilities at start
    "pihole": {"pihole"},
    # ping capability, host inspection
    "portracker": {"portracker"},
    # pinger capability
    "squid": {"squid"},
    # capture capabilities, needs a real interface
    "suricata": {"suricata"},
    # dashboard: node binary with file capabilities; forwarder: image not built here
    "wazuh": {"wazuh-forwarder", "wazuh.dashboard"},
}


def unprotected() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for path in tracked_compose_files():
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for name, service in (document.get("services") or {}).items():
            options = {str(option).replace("=", ":") for option in service.get("security_opt") or []}
            if not options & {"no-new-privileges", "no-new-privileges:true"}:
                found.setdefault(path.parent.name, set()).add(name)
    return found


def test_services_without_no_new_privileges_only_decrease() -> None:
    assert unprotected() == UNPROVEN
