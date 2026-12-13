"""Intention d'exposition publique : x-nabla.exposure du catalogue V2."""

import json
from pathlib import Path

from tests._catalog_state import route

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_EXTERNAL = {
    "prometheus", "grafana", "gatus", "uptimekuma", "affine", "freshrss", "clickhouse", "joplin",
}


def test_selected_homelab_services_are_public_behind_the_tunnel() -> None:
    for name in sorted(EXPECTED_EXTERNAL):
        exposure = route(name)
        assert exposure["visibility"] == "public", name
        assert exposure["gatewayRef"] == "resource:default/cloudflare-tunnel", name

    joplin = route("joplin", "joplin.albandrieu.com")
    assert joplin["backend"] == {"appProtocol": "http", "host": "172.17.0.24", "port": 22300}


def test_operational_catalog_uses_canonical_probe_targets() -> None:
    prometheus = route("prometheus")
    assert prometheus["backend"]["host"] == "172.17.0.24"
    assert prometheus["backend"]["port"] == 9090
    assert prometheus["probePath"] == "/-/ready"

    assert route("reactive-resume")["probePath"] == "/api/health"

    traefik = route("traefik")
    assert traefik["visibility"] == "lan"
    assert traefik["backend"]["port"] == 443
    assert "TCP/443" in traefik["note"]


def test_active_operator_truenas_services_have_a_v2_identity() -> None:
    generated = json.loads(
        (ROOT / "catalog" / "generated" / "operator-inventory.json").read_text(encoding="utf-8")
    )
    required_ids = {
        item["id"]
        for item in generated["services"]
        if item.get("runtime", {}).get("provider") == "truenas-app"
        and item.get("status", "active") not in {"planned", "disabled"}
        and item.get("presentationRole") in {"service", "core"}
    }
    bindings = generated["identityBindings"]
    missing = sorted(i for i in required_ids if not bindings.get(i))
    assert not missing, f"active TrueNAS services without a Backstage identity: {missing}"
