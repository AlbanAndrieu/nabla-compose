"""Lecture, pour les tests de contrat, de l'état opérationnel déclaré au catalogue."""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from nabla_ops.compose_paths import operational_states  # noqa: E402


@lru_cache(maxsize=1)
def _states() -> dict[str, str]:
    return operational_states(ROOT)


def operational_state(entity: str) -> str:
    """Label albandrieu.com/operational-state de l'entité (active par défaut)."""
    return _states().get(entity, "active")


def depends_on(entity: str) -> set[str]:
    """Noms des cibles spec.dependsOn Backstage de l'entité (autorité des dépendances)."""
    from nabla_ops.compose_paths import backstage_dependencies

    return {target for source, target, _ in backstage_dependencies(ROOT) if source == entity}


@lru_cache(maxsize=1)
def _entities() -> dict[str, dict]:
    import json

    payload = json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))
    return {item["metadata"]["name"]: item for item in payload["entities"]}


def entity(name: str) -> dict:
    """Entité Backstage générée (entities.json) par metadata.name."""
    return _entities()[name]


def routes(name: str) -> list[dict]:
    """Routes x-nabla.exposure de l'entité (autorité de l'intention d'exposition)."""
    return (entity(name).get("x-nabla") or {}).get("exposure") or []


def route(name: str, hostname: str | None = None) -> dict:
    """Route unique de l'entité, filtrée par hostname si fourni."""
    found = [r for r in routes(name) if hostname is None or hostname in (r.get("hostnames") or [])]
    assert len(found) == 1, (name, hostname, found)
    return found[0]
