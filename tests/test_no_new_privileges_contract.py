"""Ratchet: every App service sets no-new-privileges, or is listed until proven.

The option makes setuid binaries and file capabilities inert. It is a no-op for an
image that has neither; any other image must be started with and without it first.
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
# May only shrink. Remove a service once its pinned image is proven, never add one
# without the setuid binary or file capability that it needs.
UNPROVEN: dict[str, set[str]] = {
    "2fauth": {"2fauth"},
    "akvorado": {"akvorado-console", "akvorado-inlet", "akvorado-orchestrator", "akvorado-outlet"},
    "cartography": {"cartography"},
    "clickhouse": {"clickhouse"},
    "code": {"code-server"},
    "defectdojo": {"defectdojo-celerybeat", "defectdojo-celeryworker", "defectdojo-initializer", "defectdojo-uwsgi"},
    "docling": {"docling"},
    "drawio": {"drawio"},
    "grafana": {"grafana"},
    "graylog": {"graylog"},
    "haproxy-exporter": {"haproxy-exporter"},
    "joplin": {"joplin"},
    "kafka": {"kafka"},
    "keycloak": {"keycloak"},
    "langflow": {"langflow"},
    "langfuse": {"langfuse-web", "langfuse-worker"},
    "languagetool": {"languagetool"},
    "litellm": {"litellm"},
    "mongo": {"mongo"},
    "n8n": {"n8n"},
    "neo4j": {"neo4j-security"},
    "netbox": {"netbox", "netbox-worker"},
    "nexus": {"nexus"},
    "nginx-proxy-manager": {"app"},
    "obsidian": {"obsidian"},
    "ollama": {"ollama"},
    "opconnect": {"op-connect-api", "op-connect-sync"},
    "openrag": {"openrag-backend", "openrag-frontend"},
    "opensearch": {"dashboards", "opensearch", "opensearch-security"},
    "openwebui": {"openwebui"},
    "pihole": {"pihole"},
    "portracker": {"portracker"},
    "scorecard": {"scorecard"},
    "sentry": {"memcached", "nginx", "relay", "sentry-attachments-consumer", "sentry-events-consumer", "sentry-migrate", "sentry-post-process-forwarder-errors", "sentry-taskscheduler", "sentry-taskworker", "sentry-web", "snuba-api", "snuba-errors-consumer", "snuba-group-attributes-consumer", "snuba-migrate", "snuba-outcomes-billing-consumer", "snuba-outcomes-consumer", "snuba-replacer", "snuba-subscription-consumer-events", "taskbroker"},
    "sonarqube": {"sonarqube"},
    "squid": {"squid"},
    "suricata": {"suricata"},
    "sybase-exporter": {"sybase-exporter"},
    "traefik": {"dnsupdater"},
    "vaultwarden": {"bitwarden-api", "vaultwarden"},
    "wazuh": {"wazuh-forwarder", "wazuh.dashboard", "wazuh.indexer", "wazuh.manager"},
}


def unprotected() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for path in sorted((ROOT / "apps").glob("*/compose.yml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for name, service in (document.get("services") or {}).items():
            options = {str(option).replace("=", ":") for option in service.get("security_opt") or []}
            if not options & {"no-new-privileges", "no-new-privileges:true"}:
                found.setdefault(path.parent.name, set()).add(name)
    return found


def test_services_without_no_new_privileges_only_decrease() -> None:
    assert unprotected() == UNPROVEN
