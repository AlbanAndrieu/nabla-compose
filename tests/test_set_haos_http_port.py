"""Garde de l'édition ciblée de server_port (H19)."""

import importlib.util
import json
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/truenas/set-haos-http-port.py"
spec = importlib.util.spec_from_file_location("set_haos_http_port", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_sed_changes_only_server_port(tmp_path, monkeypatch):
    f = tmp_path / "http"
    f.write_text(json.dumps({"data": {"stable": {"server_port": 80, "ssl_profile": "x", "port80": 80}}}, indent=2))
    calls = []

    def fake_guest(domain, *argv, timeout=180):
        calls.append(argv)
        if argv[0] == "cat":
            return f.read_text()
        if argv[0] == "sed":
            subprocess.run(["sed", *argv[1:-1], str(f)], check=True)
        return ""

    monkeypatch.setattr(mod, "guest", fake_guest)
    mod.apply("5", 8123)
    data = json.loads(f.read_text())["data"]["stable"]
    assert data == {"server_port": 8123, "ssl_profile": "x", "port80": 80}
    order = [c[5] if c[0] == "docker" else c[0] for c in calls]
    assert order.index("stop") < order.index("sed") < order.index("start")
