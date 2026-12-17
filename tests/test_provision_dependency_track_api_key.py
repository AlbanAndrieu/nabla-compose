"""Contrat hors ligne du provisionnement de la clé Dependency-Track (H13)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/security/provision-dependency-track-api-key.py"
spec = importlib.util.spec_from_file_location("provision_dt_key", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_lan_api_accepts_private_ip_only():
    assert mod.lan_api("http://172.17.0.24:31083/") == "http://172.17.0.24:31083"
    for url in ("https://dt.albandrieu.com", "http://8.8.8.8:31083",
                "https://172.17.0.24:31083", "http://172.17.0.24:31083/api"):
        with pytest.raises(mod.ProvisionError):
            mod.lan_api(url)


def test_permissions_exclude_admin_rights():
    assert set(mod.PERMISSIONS) == {
        "BOM_UPLOAD", "PROJECT_CREATION_UPLOAD", "VIEW_PORTFOLIO", "VIEW_VULNERABILITY"}
    assert not any("ACCESS_MANAGEMENT" in p or "SYSTEM" in p for p in mod.PERMISSIONS)


def test_field_rejects_duplicates_and_returns_none_when_absent():
    item = {"fields": [{"name": "DT_API_KEY", "value": "a"}, {"name": "DT_API_KEY", "value": "b"}]}
    with pytest.raises(mod.ProvisionError):
        mod.field(item, "DT_API_KEY")
    assert mod.field({"fields": []}, "DT_API_KEY") is None


def test_errors_never_embed_secret(monkeypatch, capsys):
    # Sentinelle construite à l'exécution : aucun motif de secret dans le source.
    sentinel = "-".join(["sentinel", "not", "a", "key"])
    monkeypatch.setattr(mod, "vault", lambda: (None, {"fields": [{"name": "DT_API_KEY", "value": sentinel}]}))
    monkeypatch.setattr(mod, "request", lambda *a, **k: (401, b""))
    with pytest.raises(mod.ProvisionError) as exc:
        mod.verify("http://172.17.0.24:31083")
    assert sentinel not in str(exc.value)
