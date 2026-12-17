"""Hermetic acceptance contract for a private, opt-in Apprise API."""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from tests._catalog_state import operational_state


ROOT = Path(__file__).resolve().parents[1]


def test_apprise_is_declared_running_and_active() -> None:
    config = yaml.safe_load(
        (ROOT / "config/truenas/custom-apps.yml").read_text(encoding="utf-8")
    )
    entries = [item for item in config["apps"] if item["name"] == "apprise"]
    assert len(entries) == 1
    assert entries[0]["include"] == ["apps/apprise/compose.yml"]
    # Owner accepted the LAN :38080 endpoint on 2026-11-29; running keeps the
    # reconciler re-starting it so the state survives a boot-environment rollback.
    assert entries[0]["state"] == "running"
    descriptor = yaml.safe_load(
        (ROOT / "apps/apprise/catalog-info.yaml").read_text(encoding="utf-8")
    )
    assert descriptor["metadata"]["labels"]["albandrieu.com/operational-state"] == "active"


def test_apprise_exposes_only_the_true_nas_lan_and_no_secrets() -> None:
    content = (ROOT / "apps/apprise/compose.yml").read_text(encoding="utf-8")
    doc = yaml.safe_load(content)
    service = doc["services"]["apprise"]
    assert service["image"].startswith("caronc/apprise:1.5.4@sha256:")
    assert service["read_only"] is True
    assert service["security_opt"] == ["no-new-privileges:true"]
    assert "ALL" in service["cap_drop"]
    assert operational_state("apprise") == "active"
    assert service["environment"]["APPRISE_STATEFUL_MODE"] == "disabled"
    assert service["environment"]["APPRISE_STATELESS_MODE"] == "enabled"
    assert service["ports"] == [{
        "name": "notify",
        "target": 8000,
        "published": "38080",
        "host_ip": "172.17.0.24",
        "protocol": "tcp",
        "app_protocol": "http",
    }]
    assert "traefik" not in str(service["labels"]).lower()
    assert "hooks.slack.com" not in content
    assert "slack://" not in content
    # #466 sources the Slack destination from the host runtime secrets only, never
    # a repo .env or a literal webhook; the file is optional so /status still works.
    assert service.get("env_file") == [
        {"path": "/mnt/cpool/secrets/runtime/apprise/.env.secrets", "required": False}
    ]
    assert not service.get("volumes")


def test_retired_netbootxyz_has_no_active_runtime_or_night_cron() -> None:
    generated = json.loads(
        (ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8")
    )["entities"]
    netboot = next(e for e in generated if e["entityRef"] == "component:default/netbootxyz")
    labels = netboot["metadata"]["labels"]
    assert labels["albandrieu.com/operational-state"] == "retired"
    assert labels.get("albandrieu.com/operational-schedule") != "night"
