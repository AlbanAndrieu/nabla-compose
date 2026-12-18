"""Contrat hors ligne de l'activation des sources Dependency-Track (H13)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/security/configure-dependency-track-sources.py"
spec = importlib.util.spec_from_file_location("configure_dt_sources", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_plan_enables_osv_and_keeps_the_rest_of_its_config():
    current = {
        "osv": {"enabled": False, "ecosystems": ["PyPI", "npm"], "dataUrl": "https://x"},
        "nvd": {"enabled": True, "cveFeedsUrl": "https://y"},
    }
    assert mod.plan(current) == {
        "osv": {"enabled": True, "ecosystems": ["PyPI", "npm"], "dataUrl": "https://x"}}


def test_plan_is_empty_when_already_compliant():
    assert mod.plan({"osv": {"enabled": True}, "nvd": {"enabled": True}}) == {}


def test_plan_refuses_a_missing_source():
    with pytest.raises(mod.prov.ProvisionError):
        mod.plan({"nvd": {"enabled": True}})


def test_describe_never_shows_string_values():
    assert mod.describe({"enabled": True, "dataUrl": "https://x", "ecosystems": ["Go"]}) == {
        "enabled": True, "ecosystems": ["Go"]}


def test_v2_accepts_problem_json_and_returns_error_detail(monkeypatch):
    import io
    import urllib.error

    seen = {}

    def fake_urlopen(req, timeout):
        seen["accept"] = req.get_header("Accept")
        body = io.BytesIO(b'{"title": "Bad Request", "detail": "invalid config"}')
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, body)

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    status, detail = mod.v2("http://lan", "t", "PUT", "/x", {"config": {}})
    # Sans problem+json dans Accept, Dependency-Track répond 406 et masque l'erreur.
    assert "application/problem+json" in seen["accept"]
    assert (status, detail["detail"]) == (400, "invalid config")
