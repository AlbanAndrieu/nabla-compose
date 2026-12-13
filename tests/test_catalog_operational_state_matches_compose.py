"""Le label Backstage operational-state suit le status x-nabla de Compose.

Régression du 13/12/2026 : Code Server, Home Assistant et MongoDB étaient
`status: disabled` dans Compose mais `active` dans catalog-info.yaml, donc le
board fastapi-sample les comptait en échec alors que l'owner les avait arrêtées.
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LABEL = "albandrieu.com/operational-state"


def _compose_status() -> dict[str, str]:
    status: dict[str, str] = {}
    for path in ROOT.glob("apps/*/compose*.yml"):
        services = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("services") or {}
        for body in services.values():
            nabla = (body or {}).get("x-nabla") or {}
            if nabla.get("id") and nabla.get("status"):
                status[nabla["id"]] = nabla["status"]
    return status


def _catalog_labels() -> dict[str, str]:
    labels: dict[str, str] = {}
    for path in (*ROOT.glob("apps/*/catalog-info.yaml"), ROOT / "catalog/catalog-info.yaml"):
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            metadata = (doc or {}).get("metadata") or {}
            state = (metadata.get("labels") or {}).get(LABEL)
            if metadata.get("name") and state:
                labels[metadata["name"]] = state
    return labels


def test_disabled_compose_services_are_disabled_in_the_catalog() -> None:
    labels = _catalog_labels()
    drift = sorted(
        f"{ref}: compose={state} catalog={labels[ref]}"
        for ref, state in _compose_status().items()
        # retired est plus strict que disabled : accepté.
        if state == "disabled" and labels.get(ref, "disabled") not in {"disabled", "retired"}
    )
    assert not drift, drift
