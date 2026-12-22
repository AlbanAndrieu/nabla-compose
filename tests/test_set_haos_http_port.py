"""Garde de l'édition ciblée de .storage/http : port et proxy inverse (H19)."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/truenas/set-haos-http-port.py"
spec = importlib.util.spec_from_file_location("set_haos_http_port", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def fake_vm(tmp_path, monkeypatch, stable, pending=None, supervisor=80):
    f = tmp_path / "http"
    f.write_text(json.dumps({"version": 3, "key": "http",
                             "data": {"stable": stable, "pending": pending}}))
    calls = []

    def fake_guest(domain, *argv, timeout=180, stdin=None):
        calls.append(argv)
        if argv[0] == "cat":
            return f.read_text()
        if argv[0] == "sh":
            f.write_text(stdin)
        if argv[-1] == "--raw-json":
            return json.dumps({"data": {"port": supervisor}})
        return ""

    monkeypatch.setattr(mod, "guest", fake_guest)
    return f, calls


def test_apply_changes_only_http_keys_core_stopped(tmp_path, monkeypatch):
    f, calls = fake_vm(tmp_path, monkeypatch,
                       {"server_port": 80, "ssl_profile": "modern", "cors_allowed_origins": ["x"]})
    mod.apply("5", 8123, ["172.17.0.24/32"])
    data = json.loads(f.read_text())
    assert data["data"]["stable"] == {
        "server_port": 8123, "ssl_profile": "modern", "cors_allowed_origins": ["x"],
        "use_x_forwarded_for": True, "trusted_proxies": ["172.17.0.24/32"]}
    assert data["key"] == "http" and data["data"]["pending"] is None
    order = [c[5] if c[0] == "docker" else c[0] for c in calls]
    assert order.index("stop") < order.index("cp") < order.index("sh") < order.index("start")


def test_apply_is_noop_when_converged(tmp_path, monkeypatch):
    _, calls = fake_vm(tmp_path, monkeypatch, mod.wanted(8123, ["172.17.0.24/32"]), supervisor=8123)
    mod.apply("5", 8123, ["172.17.0.24/32"])
    assert not any("stop" in c for c in calls)


def test_pending_ui_change_is_refused(tmp_path, monkeypatch):
    _, calls = fake_vm(tmp_path, monkeypatch, {"server_port": 8123}, pending={"server_port": 80})
    with pytest.raises(mod.HaosError, match="pending"):
        mod.apply("5", 8123, ["172.17.0.24/32"])
    assert not any("stop" in c for c in calls)
