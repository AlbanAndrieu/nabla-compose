"""Ordre de sonde fastapi-sample : x-nabla.probePolicy (rank, position) du catalogue V2."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTITIES = ROOT / "catalog" / "generated" / "entities.json"

# Ordre de démarrage fastapi-sample (PR #342) ; les rangs restent stables même
# quand un service manque, pour ne pas renuméroter les suivants.
EXPECTED_ORDER = [
    "garage", "garage-admin", "garage-webui", "postgresql", "redis",
    "vaultwarden", "sentry", "prometheus", "grafana", "n8n", "pyroscope",
]
EXPECTED_RANKS = {
    "garage": 0, "garage-admin": 0, "garage-webui": 0, "postgresql": 3, "redis": 4,
    "vaultwarden": 6, "sentry": 7, "prometheus": 8, "grafana": 9, "n8n": 10, "pyroscope": 11,
}


def _policies() -> dict[str, dict]:
    entities = json.loads(ENTITIES.read_text(encoding="utf-8"))["entities"]
    return {
        item["metadata"]["name"]: item["x-nabla"]["probePolicy"]
        for item in entities
        if (item.get("x-nabla") or {}).get("probePolicy")
    }


def test_probe_rank_is_a_strict_bounded_integer() -> None:
    for name, policy in _policies().items():
        for key in ("rank", "position"):
            value = policy[key]
            # bool est un int en Python ; fastapi-sample valide strictement.
            assert type(value) is int, f"{name}: {key} must be an integer, got {value!r}"
            assert 0 <= value <= 1000, f"{name}: {key} out of range: {value}"


def test_probe_order_matches_fastapi_bootstrap_order() -> None:
    policies = _policies()
    assert {name: p["rank"] for name, p in policies.items()} == EXPECTED_RANKS
    order = [name for _, _, name in sorted((p["rank"], p["position"], n) for n, p in policies.items())]
    assert order == EXPECTED_ORDER


def test_rank_and_position_pairs_are_unique() -> None:
    pairs = [(p["rank"], p["position"]) for p in _policies().values()]
    assert len(pairs) == len(set(pairs)), "duplicate probe rank/position"


def test_garage_unit_keeps_its_internal_probe_order() -> None:
    policies = _policies()
    assert policies["garage"]["position"] < policies["garage-admin"]["position"] < policies["garage-webui"]["position"]
