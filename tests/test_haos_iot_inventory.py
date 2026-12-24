"""Offline contract for private HA device inventory projection."""

import json
import os
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/homeassistant/export-haos-iot-inventory.sh"
ZHA_ID = "a" * 32
OVERKIZ_ID = "b" * 32
ENOCEAN_ID = "c" * 32
MQTT_ID = "d" * 32
SERVICE_ID = "e" * 32
UNRELATED_ID = "f" * 32


@pytest.fixture
def registry(tmp_path: Path) -> Path:
    storage = tmp_path / ".storage"
    storage.mkdir()
    entries = [
        {"entry_id": "entry-zha", "domain": "zha", "data": {"token": "PRIVATE-SECRET"}},
        {"entry_id": "entry-overkiz", "domain": "overkiz", "data": {"pin": "PRIVATE-PIN"}},
        {"entry_id": "entry-enocean", "domain": "enocean"},
        {"entry_id": "entry-mqtt", "domain": "mqtt"},
        {"entry_id": "entry-weather", "domain": "weather"},
    ]
    devices = [
        {"id": ZHA_ID, "config_entries": ["entry-zha"], "manufacturer": "SONOFF", "model": "Test radio"},
        {
            "id": OVERKIZ_ID,
            "config_entries": ["entry-overkiz"],
            "manufacturer": "Somfy",
            "model": "Test cover",
            "via_device_id": ZHA_ID,
            "name": "PRIVATE-ROOM",
            "name_by_user": "PRIVATE-USER-NAME",
            "serial_number": "PRIVATE-SERIAL",
            "identifiers": [["overkiz", "PRIVATE-RADIO-ID"]],
            "connections": [["mac", "PRIVATE-MAC"]],
            "configuration_url": "https://private.invalid",
            "area_id": "PRIVATE-AREA",
        },
        {"id": ENOCEAN_ID, "config_entries": ["entry-enocean"], "disabled_by": "user"},
        {"id": MQTT_ID, "config_entries": ["entry-mqtt", "entry-zha"]},
        {"id": SERVICE_ID, "config_entries": ["entry-mqtt"], "entry_type": "service"},
        {"id": UNRELATED_ID, "config_entries": ["entry-weather"]},
    ]
    for filename, key, records in (("core.device_registry", "devices", devices), ("core.config_entries", "entries", entries)):
        (storage / filename).write_text(json.dumps({"data": {key: records}}), encoding="utf-8")
    return tmp_path


def run_export(registry: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), "--scope", "haos-test", *args],  # noqa: S607
        env={**os.environ, "NABLA_HAOS_CONFIG_DIR": str(registry)},
        check=False,
        text=True,
        capture_output=True,
        timeout=10,
    )


def test_dry_run_counts_only(registry: Path) -> None:
    result = run_export(registry, "--check")
    assert result.returncode == 0, result.stderr
    assert "inventory=CHECK_ONLY" in result.stdout
    assert "candidate_devices=4" in result.stdout
    assert "protocol_hint=unknown candidates=2" in result.stdout
    assert ZHA_ID not in result.stdout
    assert len(list(registry.iterdir())) == 1


def test_private_export_and_radio_uncertainty(registry: Path) -> None:
    output = registry / "inventory.json"
    result = run_export(registry, "--output", str(output))
    assert result.returncode == 0, result.stderr
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    raw = output.read_text(encoding="utf-8")
    data = json.loads(raw)
    assert data["schema_version"] == 1 and data["source_scope"] == "haos-test"
    records = {record["source_ref"]: record for record in data["devices"]}
    assert len(records) == 4
    assert records[f"ha:haos-test:{ZHA_ID}"]["protocol_hint"] == "zigbee"
    assert records[f"ha:haos-test:{OVERKIZ_ID}"]["protocol_hint"] == "unknown"
    assert records[f"ha:haos-test:{OVERKIZ_ID}"]["parent_source_ref"] == f"ha:haos-test:{ZHA_ID}"
    assert records[f"ha:haos-test:{ENOCEAN_ID}"]["protocol_hint"] == "enocean"
    assert not records[f"ha:haos-test:{ENOCEAN_ID}"]["registry_enabled"]
    assert records[f"ha:haos-test:{MQTT_ID}"]["protocol_hint"] == "unknown"
    for record in records.values():
        assert record["registration"] == "REVIEW_REQUIRED"
        assert "ip_address" not in record
    assert "PRIVATE-" not in raw + result.stdout + result.stderr and "private.invalid" not in raw
    assert ZHA_ID not in result.stdout
    # Stable namespace + HA ID is independent of the run timestamp.
    second = registry / "second.json"
    assert run_export(registry, "--output", str(second)).returncode == 0
    assert json.loads(second.read_text(encoding="utf-8"))["devices"] == data["devices"]
    assert run_export(registry, "--output", str(output)).returncode == 2
    assert output.read_text(encoding="utf-8") == raw


def test_check_output_conflict_and_symlink_refused(registry: Path) -> None:
    path = registry / "not-created.json"
    assert run_export(registry, "--check", "--output", str(path)).returncode == 2
    assert not path.exists()
    link = registry / "link.json"
    link.symlink_to(path)
    assert run_export(registry, "--output", str(link)).returncode == 2
    assert not path.exists()


@pytest.mark.parametrize("kind", ["bad-json", "bad-shape", "duplicate-id"])
def test_schema_drift_refused(registry: Path, kind: str) -> None:
    path = registry / ".storage/core.device_registry"
    if kind == "bad-json":
        path.write_text("PRIVATE-UNPARSABLE", encoding="utf-8")
    elif kind == "bad-shape":
        path.write_text('{"data":{"devices":{}}}', encoding="utf-8")
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["data"]["devices"].append(data["data"]["devices"][0])
        path.write_text(json.dumps(data), encoding="utf-8")
    output = registry / "inventory.json"
    result = run_export(registry, "--output", str(output))
    assert result.returncode == 1
    assert "NOT_VERIFIED" in result.stderr
    assert "PRIVATE-UNPARSABLE" not in result.stderr
    assert not output.exists()


def test_other_home_devices_and_explicit_scale_domain(registry: Path) -> None:
    storage = registry / ".storage"
    devices_path = storage / "core.device_registry"
    entries_path = storage / "core.config_entries"
    devices = json.loads(devices_path.read_text(encoding="utf-8"))
    entries = json.loads(entries_path.read_text(encoding="utf-8"))
    for index, domain in enumerate(("hue", "roborock", "samsungtv", "confirmed_scale_domain"), start=1):
        entry_id = f"entry-{domain}"
        entries["data"]["entries"].append({"entry_id": entry_id, "domain": domain, "data": {"private": "PRIVATE-WEIGHT"}})
        devices["data"]["devices"].append({
            "id": f"{index:032x}",
            "config_entries": [entry_id],
            "name": "PRIVATE-NAME",
            "model": "Representative model",
        })
    devices_path.write_text(json.dumps(devices), encoding="utf-8")
    entries_path.write_text(json.dumps(entries), encoding="utf-8")
    default = registry / "default.json"
    assert run_export(registry, "--output", str(default)).returncode == 0
    projection = json.loads(default.read_text(encoding="utf-8"))
    assert len(projection["devices"]) == 7
    explicit = registry / "explicit.json"
    assert run_export(registry, "--domain", "confirmed_scale_domain", "--output", str(explicit)).returncode == 0
    records = json.loads(explicit.read_text(encoding="utf-8"))["devices"]
    assert len(records) == 8
    for domain in ("hue", "roborock", "samsungtv", "confirmed_scale_domain"):
        record = next(item for item in records if item["integration_domains"] == [domain])
        assert record["protocol_hint"] == "unknown"
    assert "PRIVATE-" not in explicit.read_text(encoding="utf-8")
    assert run_export(registry, "--domain", "bad/domain", "--check").returncode == 2


@pytest.mark.parametrize("kind", ["missing-entry", "empty-entry", "missing-parent", "self-parent"])
def test_inconsistent_identity_is_not_exported(registry: Path, kind: str) -> None:
    """Une identité incohérente exige une revue, jamais un export silencieux."""
    path = registry / ".storage/core.device_registry"
    data = json.loads(path.read_text(encoding="utf-8"))
    device = data["data"]["devices"][0]
    if kind == "missing-entry":
        device["config_entries"].append("PRIVATE-MISSING")
    elif kind == "empty-entry":
        device["config_entries"].append("")
    elif kind == "missing-parent":
        device["via_device_id"] = "0" * 32
    else:
        device["via_device_id"] = device["id"]
    path.write_text(json.dumps(data), encoding="utf-8")
    output = registry / "inventory.json"
    result = run_export(registry, "--output", str(output))
    assert result.returncode == 1
    assert "NOT_VERIFIED" in result.stderr
    assert "PRIVATE-MISSING" not in result.stdout + result.stderr
    assert not output.exists()
