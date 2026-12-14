"""Contrat H05 : le relais d'état TrueNAS -> Cloud émet l'état `inactive`."""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _env() -> dict:
    doc = yaml.safe_load((ROOT / "apps/sample/compose.yml").read_text(encoding="utf-8"))
    return doc["services"]["fastapi-sample"]["environment"]


def test_relay_sends_inactive_as_reviewed_compose_value() -> None:
    # Valeur figée dans Compose : un env_file ne peut pas la remplacer en silence.
    assert _env()["TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE"] == "true"


def test_relay_flag_is_a_literal_not_an_interpolation() -> None:
    # Une interpolation ${...} laisserait l'hôte réactiver l'ancien comportement.
    assert "${" not in str(_env()["TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE"])
