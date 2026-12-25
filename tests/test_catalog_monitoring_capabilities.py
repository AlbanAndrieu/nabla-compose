"""Canonical telemetry intent is derived from native configuration, not health."""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_catalogue_contains_native_monitor_and_scrape_bindings() -> None:
    entities = json.loads((ROOT / "catalog/generated/entities.json").read_text())["entities"]
    capabilities = {entity["metadata"]["name"]: entity["x-nabla"]["telemetry"] for entity in entities if "telemetry" in entity.get("x-nabla", {})}
    assert capabilities["keycloak"]["prometheusJobs"] == ["keycloak"]
    assert capabilities["keycloak"]["gatusMonitorIds"]
    actual = {}
    paths = [ROOT / "apps/prometheus/prometheus.yml", *sorted((ROOT / "apps/prometheus/scrape").glob("*.scrape.yml"))]
    for path in paths:
        for scrape in yaml.safe_load(path.read_text())["scrape_configs"]:
            for target in scrape["static_configs"]:
                for service_id in target["labels"]["__tmp_nabla_service_ids"].split(","):
                    actual.setdefault(service_id.strip(), set()).add(scrape["job_name"])
    assert {name: set(value["prometheusJobs"]) for name, value in capabilities.items() if value["prometheusJobs"]} == actual

    monitors = yaml.safe_load((ROOT / "apps/gatus/config/config.yml").read_text())["endpoints"]
    expected = {}
    for monitor in monitors:
        labels = monitor.get("extra-labels", {})
        if labels.get("nabla_service_id"):
            expected.setdefault(labels["nabla_service_id"], set()).add(labels["nabla_monitor_id"])
    assert {name: set(value["gatusMonitorIds"]) for name, value in capabilities.items() if value["gatusMonitorIds"]} == expected
    assert any(value == {"gatusMonitorIds": [], "prometheusJobs": []} for value in capabilities.values())
