"""Contrat d'architecture : pfSense est retiré, la Freebox est le routeur principal.

Décision propriétaire du 19/12/2026 (pfSense parti le 18/11/2026) : aucune
entité pfSense active et aucune relation active ne doit encore le viser dans le
catalogue V2 public ni dans l'inventaire opérateur généré.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
STATE = "albandrieu.com/operational-state"
INACTIVE = {"retired", "disabled", "planned"}


def _entities() -> dict[str, dict]:
    catalog = json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))
    return {item["entityRef"]: item for item in catalog["entities"]}


def _state(entity: dict) -> str:
    return (entity["metadata"].get("labels") or {}).get(STATE, "active")


def _is_pfsense(ref: str) -> bool:
    return ref.split("/")[-1].startswith("pfsense")


def test_every_pfsense_entity_is_retired() -> None:
    entities = _entities()
    pfsense = {ref: _state(item) for ref, item in entities.items() if _is_pfsense(ref)}
    assert {
        "resource:default/pfsense",
        "resource:default/pfsense-haproxy",
        "resource:default/pfsense-unbound",
        "component:default/pfsense-exporter",
    } <= set(pfsense)
    assert set(pfsense.values()) == {"retired"}, pfsense
    # L'exporteur HAProxy pfSense suit le même retrait.
    assert _state(entities["component:default/haproxy-exporter"]) == "retired"


def test_no_active_entity_depends_on_or_is_exposed_by_pfsense() -> None:
    offenders = []
    for ref, item in _entities().items():
        if _state(item) in INACTIVE:
            continue
        spec = item.get("spec") or {}
        targets = [*(spec.get("dependsOn") or []), spec.get("subcomponentOf") or ""]
        targets += [
            route.get("gatewayRef") or ""
            for route in (item.get("x-nabla") or {}).get("exposure") or []
        ]
        offenders += [(ref, target) for target in targets if target and _is_pfsense(target)]
    assert offenders == []


def test_no_active_inventory_relation_targets_pfsense() -> None:
    inventory = json.loads(
        (ROOT / "catalog/generated/operator-inventory.json").read_text(encoding="utf-8")
    )
    status = {node["id"]: node.get("status") or "active" for node in inventory["nodes"]}
    active = [
        (rel["source"], rel["type"], rel["target"])
        for rel in inventory["relations"]
        if _is_pfsense(rel["target"]) and status.get(rel["source"], "active") == "active"
    ]
    assert active == []


def test_no_generated_monitor_probes_pfsense() -> None:
    gatus = yaml.safe_load((ROOT / "apps/gatus/config/config.yml").read_text(encoding="utf-8"))
    services = {
        (endpoint.get("extra-labels") or {}).get("nabla_service_id", "")
        for endpoint in gatus["endpoints"]
    }
    assert not {service for service in services if _is_pfsense(service)}


def test_freebox_is_the_active_primary_router() -> None:
    entities = _entities()
    freebox = entities["resource:default/freebox"]
    assert freebox["spec"]["type"] == "firewall-router"
    assert _state(freebox) == "active"
    assert "primary router" in freebox["metadata"]["description"].lower()
    assert not freebox["spec"].get("dependsOn")
    routers = {
        ref for ref, item in entities.items()
        if item["spec"].get("type") == "firewall-router" and _state(item) == "active"
    }
    assert routers == {"resource:default/freebox", "resource:default/r7000"}
    # Le R7000 route le LAN derrière la Freebox (décision du 20/12/2026).
    assert entities["resource:default/r7000"]["spec"]["dependsOn"] == ["resource:default/freebox"]


def test_public_catalog_projects_pfsense_as_retired() -> None:
    pfsense = _entities()["resource:default/pfsense"]
    labels = pfsense["metadata"]["labels"]
    assert labels[STATE] == "retired"
    assert pfsense["metadata"]["description"].startswith("Retired")
    assert not pfsense["spec"].get("lifecycle")  # aucun lifecycle « production » exposé
