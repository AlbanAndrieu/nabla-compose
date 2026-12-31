"""Every Gatus probe leads to an alert, once (H05)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "apps/prometheus/rules"
CRITICALITY = "albandrieu.com/operational-criticality"

# The workstation is switched off at night: its probe is observed, never urgent.
NOT_URGENT = {"gpu-openai-compatible-inference"}
# Services whose failure is already reported by their own rule.
OWN_RULE = {
    "alloy": "NablaObservabilityTargetDown",
    "clickhouse": "ClickHouseDown",
    "crowdsec": "CrowdSecMetricsTargetDown",
    "dependency-track-api": "NablaExporterTargetDown",
    "gatus": "NablaAlertSourceDown",
    "grafana": "NablaObservabilityTargetDown",
    "loki": "NablaObservabilityTargetDown",
    "mimir": "NablaObservabilityTargetDown",
    "minio": "MinioStorageUnavailable",
    "netbox": "NablaExporterTargetDown",
    "opensearch-exporter": "NablaExporterTargetDown",
    "opensearch-security-exporter": "NablaExporterTargetDown",
    "pihole": "PiHoleDown",
    "pihole-exporter": "NablaExporterTargetDown",
    "postgres-exporter": "NablaExporterTargetDown",
    "postgresql": "PostgresDown",
    "prometheus": "NablaObservabilityTargetDown",
    "prometheus-alertmanager": "NablaObservabilityTargetDown",
    "prometheus-node-exporter": "TrueNASNodeExporterDown",
    "redis": "RedisDown",
    "redis-redis-exporter": "NablaExporterTargetDown",
    "tempo": "NablaObservabilityTargetDown",
    "traefik": "TraefikMetricsTargetDown",
}


def alerts() -> dict[str, dict]:
    return {rule["alert"]: rule for path in RULES.glob("*.rules.yml")
            for group in yaml.safe_load(path.read_text(encoding="utf-8"))["groups"]
            for rule in group["rules"] if "alert" in rule}


def matched(alert: str, operator: str) -> set[str]:
    [names] = re.findall(rf'nabla_service_id{operator}"([^"]+)"', alerts()[alert]["expr"])
    return set(names.split("|"))


def probed_services() -> dict[str, str]:
    """Map each probed service to its operational criticality in the catalogue."""
    entities = json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))
    entities = entities if isinstance(entities, list) else entities["entities"]
    levels = {entity["entityRef"]: (entity["metadata"].get("labels") or {}).get(CRITICALITY) for entity in entities}
    endpoints = yaml.safe_load((ROOT / "apps/gatus/config/config.yml").read_text(encoding="utf-8"))["endpoints"]
    return {labels["nabla_service_id"]: levels[labels["nabla_entity_ref"]]
            for labels in (endpoint["extra-labels"] for endpoint in endpoints)}


def test_urgent_services_come_from_the_catalogue() -> None:
    urgent = {name for name, level in probed_services().items() if level in {"critical", "high"}}
    assert matched("NablaCoreServiceDown", "=~") == urgent - NOT_URGENT - set(OWN_RULE)


def test_excluded_services_have_their_own_active_rule() -> None:
    assert matched("NablaServiceProbeFailing", "!~") == matched("NablaCoreServiceDown", "=~") | set(OWN_RULE)
    assert set(OWN_RULE) <= set(probed_services())
    assert set(OWN_RULE.values()) <= set(alerts())
    assert not [name for name in OWN_RULE.values() if alerts()[name]["labels"].get("notify") == "observation"]


def test_messages_name_the_service_and_only_the_wide_rule_is_muted() -> None:
    muted = {"NablaServiceProbeFailing"}
    for name in ("NablaCoreServiceDown", "NablaServiceProbeFailing", "NablaManyProbesFailing", "MinioStorageUnavailable"):
        labels = alerts()[name]["labels"]
        assert labels["asset"], "without it the message names Gatus, not the service"
        assert (labels.get("notify") == "observation") == (name in muted)
