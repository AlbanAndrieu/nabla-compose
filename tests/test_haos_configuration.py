"""Offline check of the configuration acceptance script inside HAOS."""

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/homeassistant/check-haos-configuration.sh"


@pytest.mark.parametrize("enabled", [True, False])
def test_haos_configuration_private_registry(tmp_path: Path, enabled: bool) -> None:
    storage = tmp_path / ".storage"
    storage.mkdir()
    (storage / "core.config_entries").write_text(
        json.dumps({"data": {"entries": [
            {"entry_id": "PRIVATE-ID", "domain": "overkiz", "disabled_by": None, "data": {"token": "TOKEN-CANARY"}},
            {"entry_id": "DISABLED", "domain": "overkiz", "disabled_by": "user"},
        ]}}),
        encoding="utf-8",
    )
    (storage / "core.entity_registry").write_text(
        json.dumps({"data": {"entities": [
            {"config_entry_id": "PRIVATE-ID", "entity_id": "cover.PRIVATE-NAME", "disabled_by": None if enabled else "user"},
            {"config_entry_id": "DISABLED", "entity_id": "sensor.disabled", "disabled_by": None},
        ]}}),
        encoding="utf-8",
    )
    stub = tmp_path / "ha.sh"
    stub.write_text(
        """
ha() { return 1; }
timeout() {
  shift
  [[ "$1" == ha ]] || return 1
  shift
  case "$*" in
    'core check'*) return 0 ;;
    *' info '*) printf '{"result":"ok","data":{"version":"18.4","healthy":true,"supported":true,"token":"CLI-CANARY"}}' ;;
    *) return 1 ;;
  esac
}
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.update({"BASH_ENV": str(stub), "NABLA_HAOS_CONFIG_DIR": str(tmp_path)})
    result = subprocess.run(
        ["bash", str(SCRIPT), "--check", "--expect-overkiz", "--validate-config"],  # noqa: S607
        env=env, capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == (0 if enabled else 1), result.stdout + result.stderr
    assert "os_version=18.4" in result.stdout
    assert "supervisor_health=HEALTHY_SUPPORTED" in result.stdout
    assert "core_config=VALID" in result.stdout
    assert f"domain=overkiz enabled_entries=1 enabled_entities={int(enabled)}" in result.stdout
    assert "radio_readback=NOT_VERIFIED" in result.stdout
    assert "backup_restore=NOT_VERIFIED" in result.stdout
    for canary in ("PRIVATE-ID", "PRIVATE-NAME", "TOKEN-CANARY", "CLI-CANARY"):
        assert canary not in result.stdout + result.stderr


@pytest.mark.parametrize("invalid", ["duplicate_entry", "empty_entry", "duplicate_entity", "multiple_documents", "scalar_entry", "orphan_entity"])
def test_haos_configuration_rejects_ambiguous_registry(tmp_path: Path, invalid: str) -> None:
    """Un registre ambigu ne prouve jamais une intégration reçue."""
    storage = tmp_path / ".storage"
    storage.mkdir()
    entries = [{"entry_id": "PRIVATE-ID", "domain": "overkiz", "disabled_by": None}]
    entities = [{"config_entry_id": "PRIVATE-ID", "entity_id": "cover.PRIVATE-NAME", "disabled_by": None}]
    if invalid == "duplicate_entry":
        entries *= 2
    elif invalid == "empty_entry":
        entries[0]["entry_id"] = entities[0]["config_entry_id"] = ""
    elif invalid == "duplicate_entity":
        entities *= 2
    elif invalid == "orphan_entity":
        entities.append({"config_entry_id": "MISSING-CANARY", "entity_id": "sensor.orphan"})
    elif invalid == "scalar_entry":
        entries.append("REGISTRY-CANARY")
    document = json.dumps({"data": {"entries": entries}})
    if invalid == "multiple_documents":
        document += '\n' + document
    (storage / "core.config_entries").write_text(document, encoding="utf-8")
    (storage / "core.entity_registry").write_text(json.dumps({"data": {"entities": entities}}), encoding="utf-8")
    stub = tmp_path / "ha.sh"
    stub.write_text('''
ha() { return 1; }
timeout() { printf '{"result":"ok","data":{"version":"18.4","healthy":true,"supported":true}}'; }
''', encoding="utf-8")
    env = os.environ.copy()
    env.update({"BASH_ENV": str(stub), "NABLA_HAOS_CONFIG_DIR": str(tmp_path)})
    result = subprocess.run(
        ["bash", str(SCRIPT), "--check", "--expect-overkiz"],  # noqa: S607
        env=env, capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "integration_registration=NOT_VERIFIED" in result.stdout
    assert "overkiz_registration=PRESENT" not in result.stdout
    for canary in ("PRIVATE-ID", "PRIVATE-NAME", "REGISTRY-CANARY"):
        assert canary not in result.stdout + result.stderr


@pytest.mark.parametrize("response", [
    '{"result":"ok","data":{"version":"18.4","healthy":true,"supported":true}}\n'
    '{"result":"error","message":"CLI-CANARY"}',
    '{"result":"ok","data":{"version":"18.4","healthy":true,"supported":true}}\n'
    '{"result":"ok","data":{"version":"18.4","healthy":false,"supported":false}}',
])
def test_haos_configuration_rejects_multiple_cli_documents(tmp_path: Path, response: str) -> None:
    """Une réponse CLI ambiguë ne doit pas certifier la santé Supervisor."""
    storage = tmp_path / ".storage"
    storage.mkdir()
    (storage / "core.config_entries").write_text('{"data":{"entries":[]}}', encoding="utf-8")
    (storage / "core.entity_registry").write_text('{"data":{"entities":[]}}', encoding="utf-8")
    stub = tmp_path / "ha.sh"
    stub.write_text('ha() { return 1; }\ntimeout() { printf "%s" "$HA_RESPONSE"; }\n', encoding="utf-8")
    env = os.environ.copy()
    env.update({"BASH_ENV": str(stub), "NABLA_HAOS_CONFIG_DIR": str(tmp_path), "HA_RESPONSE": response})
    result = subprocess.run(
        ["bash", str(SCRIPT), "--check"],  # noqa: S607
        env=env, capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "supervisor_version=NOT_VERIFIED" in result.stdout
    assert "supervisor_health=HEALTHY_SUPPORTED" not in result.stdout
    assert "CLI-CANARY" not in result.stdout + result.stderr
