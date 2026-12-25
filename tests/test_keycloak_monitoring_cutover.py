"""Keep Keycloak readiness, scrape and canonical route aligned after Talos migration."""

import json
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_keycloak_monitoring_targets_the_talos_nodeports():
    entities = json.loads((ROOT / "catalog/generated/entities.json").read_text())["entities"]
    entity = next(item for item in entities if item["entityRef"] == "component:default/keycloak")
    assert entity["metadata"]["labels"]["albandrieu.com/operational-state"] == "active"
    extension = entity["x-nabla"]
    assert extension["runtime"]["provider"] == "kubernetes"
    assert extension["runtime"]["namespace"] == "keycloak"
    [route] = extension["exposure"]
    assert route["backend"] == {"appProtocol": "http", "host": "172.17.0.50", "port": 30238}
    assert route["probePath"] == "/realms/nabla/.well-known/openid-configuration"
    assert route["visibility"] == "public"
    service = yaml.safe_load((ROOT / "kubernetes/keycloak/service.yaml").read_text())
    ports = {port["name"]: port["nodePort"] for port in service["spec"]["ports"]}
    assert ports == {"http": 30238, "management": 30239}
    monitors = yaml.safe_load((ROOT / "apps/gatus/config/config.yml").read_text())["endpoints"]
    [monitor] = [row for row in monitors if row.get("extra-labels", {}).get("nabla_service_id") == "keycloak"]
    target = urlsplit(monitor["url"])
    assert (target.scheme, target.hostname, target.port, target.path) == ("http", "172.17.0.50", ports["management"], "/health/ready")
    assert monitor["conditions"] == ["[STATUS] == 200", "[BODY].status == UP"]
    scrape = yaml.safe_load((ROOT / "apps/prometheus/scrape/keycloak.scrape.yml").read_text())["scrape_configs"][0]
    assert scrape["static_configs"][0]["targets"] == [f"172.17.0.50:{ports['management']}"]
    assert scrape["metrics_path"] == "/metrics"
    assert scrape["static_configs"][0]["labels"]["platform"] == "talos"
    assert "operational_state" not in scrape["static_configs"][0]["labels"]
