from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
GENERATOR_PATH = ROOT / "scripts" / "generate-service-topology.py"
SPEC = importlib.util.spec_from_file_location("generate_service_topology_followup", GENERATOR_PATH)
assert SPEC is not None and SPEC.loader is not None
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


def test_sample_staging_declares_cloudflare_tunnel_and_access_path() -> None:
    compose = yaml.safe_load((ROOT / "apps" / "sample" / "compose.yml").read_text(encoding="utf-8"))
    metadata = compose["services"]["fastapi-sample"]["x-nabla"]
    environments = {item["name"]: item for item in metadata["environments"]}

    assert environments["staging"] == {
        "name": "staging",
        "url": "https://fastapi-sample.albandrieu.com/api",
        "external": True,
        "cloudflareTunnel": True,
    }
    cloudflare_relation = next(
        relation
        for relation in metadata["relations"]
        if relation["target"] == "cloudflare-tunnel"
    )
    assert cloudflare_relation["type"] == "exposedBy"


def test_hello_has_private_pihole_and_explicit_public_cloudflare_dns_owners() -> None:
    nginx = (ROOT / "apps" / "nginx" / "compose.yml").read_text(encoding="utf-8")
    pihole = (ROOT / "apps" / "pihole" / "compose.yml").read_text(encoding="utf-8")
    traefik = (ROOT / "apps" / "traefik" / "compose.yml").read_text(encoding="utf-8")
    exceptions = (ROOT / "config" / "public-int-dns-exceptions.txt").read_text(encoding="utf-8")

    assert "Host(`hello.int.albandrieu.com`)" in nginx
    assert "DOMAIN_SUFFIX: int.albandrieu.com" in pihole
    assert "TARGET_IP: 172.17.0.24" in pihole
    exception_hosts = {
        line.strip()
        for line in exceptions.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert exception_hosts.issuperset({"hello.int.albandrieu.com"})
    assert "s3.int.albandrieu.com,hello.int.albandrieu.com" in traefik
    declared_nginx = yaml.safe_load(nginx)
    hello = declared_nginx["services"]["nginx"]["x-nabla"]["exposure"][0]
    assert hello["gatewayRef"] == "component:default/traefik"
    assert hello["visibility"] == "public"
    assert "public WAN reachability is unverified" in hello["riskAcceptance"]["reason"]
    assert "id: pfsense-haproxy" not in traefik
    assert "82.66.4.247:443" not in traefik
    assert "vaultwarden.int.albandrieu.com" not in traefik
    assert "PROXIED=false" in traefik


def test_generated_topology_carries_monitoring_protocol_capabilities() -> None:
    topology, services = GENERATOR.generate_catalog()
    nodes = {node["id"]: node for node in topology["nodes"]}
    declared = {service["id"]: service for service in services["services"]}

    assert nodes["pfsense"]["monitoring"] == {
        "type": "http",
        "target": "https://home.albandrieu.com:10443/api/v2/system/version",
        "conditions": ["[STATUS] == 200"],
    }
    assert nodes["pfsense-unbound"]["monitoring"]["type"] == "port"
    assert nodes["pfsense-unbound"]["monitoring"]["port"] == 53
    # The legacy pfSense HAProxy appliance was retired on 18 November.
    # It must not emit an active WAN endpoint or a live Traefik relation.
    assert "pfsense-haproxy" not in nodes
    backstage = list(yaml.safe_load_all(
        (ROOT / "catalog/catalog-info.yaml").read_text(encoding="utf-8")
    ))
    legacy = [
        entity for entity in backstage
        if entity and entity.get("metadata", {}).get("name") == "pfsense-haproxy"
    ]
    assert len(legacy) == 1
    assert legacy[0]["metadata"]["labels"]["albandrieu.com/operational-state"] == "retired"  # decommissioned 18/11/2026, kept for history
    icons = (ROOT / "catalog/service-icons.json").read_text(encoding="utf-8")
    assert '"pfsense-haproxy"' not in icons
    assert all(
        rel.get("target") != "pfsense-haproxy"
        for rel in topology["relations"]
    )
    assert nodes["pfsense-exporter"]["kind"] == "metrics-exporter"
    assert nodes["pfsense-exporter"]["monitoring"]["type"] == "port"
    assert declared["pfsense-exporter"]["monitoring"]["target"] == "tcp://172.17.0.24:9945"
