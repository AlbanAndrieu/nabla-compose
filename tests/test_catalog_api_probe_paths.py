"""API paths are independent of public readiness and validated at projection."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from nabla_ops.catalog_exports import _projected_route  # noqa: E402


def test_catalog_paths_are_projected_on_the_correct_backend():
    payload = json.loads((ROOT / "catalog/generated/entities.json").read_text())
    routes = {
        (entity["metadata"]["name"], route["name"]): route
        for entity in payload["entities"]
        for route in entity.get("x-nabla", {}).get("exposure", [])
    }
    assert sum("apiProbePath" in route for route in routes.values()) >= 27
    prometheus = routes["prometheus", "public"]
    assert prometheus["probePath"] == "/-/ready"
    assert prometheus["apiProbePath"] == "/api/v1/status/buildinfo"
    api = routes["dependency-track-api", "lan"]
    assert api["backend"]["port"] == 31083
    assert api["apiProbePath"] == "/api/version"
    assert "apiProbePath" not in routes["dependency-track", "lan"]
    for name in ("lidarr", "prowlarr", "radarr", "sonarr", "pihole", "akvorado-console"):
        assert routes[name, "lan"]["apiProbePath"].startswith("/api/")
    for service, port in (("garage-admin", 3903), ("litellm", 4000), ("litellm-albandrieu", 4000)):
        route = routes[service, "lan"]
        assert route["visibility"] == "lan"
        assert route["backend"]["port"] == port
        assert "apiProbePath" in route
    assert routes["litellm-albandrieu", "lan"]["apiProbePath"] == "/health/liveliness"
    for service in ("garage", "redis"):
        assert "apiProbePath" not in routes[service, "lan"]


@pytest.mark.parametrize("path", ["https://other.example/api", "//other/api", "/api?token=secret", "/api#foo", "/a/../b", "/a/%2e%2e/b", "/", 23])
def test_bad_path_is_rejected(path):
    with pytest.raises(ValueError, match="apiProbePath"):
        _projected_route({"apiProbePath": path}, {"appProtocol": "http"}, "test")


def test_native_protocol_is_rejected():
    with pytest.raises(ValueError, match="apiProbePath"):
        _projected_route({"apiProbePath": "/api"}, {"appProtocol": "tcp"}, "test")
