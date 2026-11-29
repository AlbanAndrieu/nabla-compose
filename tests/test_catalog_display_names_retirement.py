"""Display names and intentional retirement are independent of runtime health."""

from __future__ import annotations

import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def _entities() -> dict[str, dict]:
    docs = yaml.safe_load_all((ROOT / "catalog/catalog-info.yaml").read_text(encoding="utf-8"))
    return {
        entity["metadata"]["name"]: entity
        for entity in docs
        if isinstance(entity, dict) and (entity.get("metadata") or {}).get("name")
    }


def test_canonical_service_names_and_uninstalled_netboot_status() -> None:
    entities = _entities()
    assert entities["immich"]["metadata"]["title"] == "Immich"
    assert entities["reactive-resume"]["metadata"]["title"] == "Reactive Resume"
    assert entities["netbootxyz"]["metadata"]["title"] == "Netboot.xyz"
    assert entities["netbootxyz"]["metadata"]["labels"]["albandrieu.com/operational-state"] == "planned"
    assert "not currently installed" in entities["netbootxyz"]["metadata"]["description"]
    assert entities["open-speed-test"]["metadata"]["title"] == "OpenSpeedTest"
    assert entities["speedtest"]["metadata"]["title"] == "Speedtest Tracker"
    assert entities["speedtest"]["x-nabla"]["runtime"]["appId"] == "speedtest-tracker"
    open_speed_test = entities["open-speed-test"]["metadata"]
    assert open_speed_test["labels"]["albandrieu.com/operational-state"] == "retired"
    assert "albandrieu.com/operational-schedule" not in open_speed_test["labels"]


def test_openarchiver_is_retired_not_a_failed_or_planned_app() -> None:
    entity = _entities()["openarchiver"]
    assert entity["metadata"]["labels"]["albandrieu.com/operational-state"] == "retired"
    assert "Retired" in entity["metadata"]["description"]
    manifest = yaml.safe_load((ROOT / "config/truenas/custom-apps.yml").read_text(encoding="utf-8"))
    assert "openarchiver" not in set(manifest["catalog_native"])
    assert "openarchiver" not in {app["name"] for app in manifest["apps"]}


def test_legacy_v1_names_stay_stable_for_exposure_override_join() -> None:
    services = json.loads((ROOT / "catalog/homelab-services.json").read_text(encoding="utf-8"))["services"]
    by_id = {entry["id"]: entry for entry in services}
    assert by_id["netbootxyz"]["name"] == "Netbootxyz"
    assert by_id["open-speed-test"]["name"] == "Open SpeedTest"
    assert by_id["reactive-resume"]["name"] == "Reactive Resume"
    assert by_id["immich"]["name"] == "Immich"


def test_public_login_trap_label_not_interpreted_as_login_service() -> None:
    doc = yaml.safe_load((ROOT / "apps/honeypot/catalog-info.yaml").read_text(encoding="utf-8"))
    assert doc["metadata"]["name"] == "honeypot"
    assert doc["metadata"]["title"] == "Login Honeypot (Project Honey Pot)"
    assert "not an authentication service" in doc["metadata"]["description"]
