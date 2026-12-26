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


def test_reverse_wan_relay_requires_reviewed_activation_and_private_secrets() -> None:
    doc = yaml.safe_load((ROOT / "apps/sample/compose.yml").read_text(encoding="utf-8"))
    sample = doc["services"]["fastapi-sample"]
    env = sample["environment"]
    assert env["CLOUD_EXTERNAL_STATUS_RELAY_CONSUMER_ENABLED"] == "false"
    assert "CLOUD_EXTERNAL_RELAY_READ_TOKEN" not in env
    assert "CLOUD_EXTERNAL_RELAY_SIGNING_KEY" not in env
    assert "/mnt/cpool/secrets/runtime/fastapisample/.env.secrets" in sample["env_file"]
