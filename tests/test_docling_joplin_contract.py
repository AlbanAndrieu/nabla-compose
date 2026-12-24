"""Contracts for repository-managed Docling and Joplin services."""

from pathlib import Path

import yaml
from tests._catalog_state import depends_on


ROOT = Path(__file__).resolve().parents[1]


def load_compose(relative: str) -> dict:
    return yaml.safe_load((ROOT / relative).read_text(encoding="utf-8"))


def test_docling_is_private_versioned_and_openrag_addressable() -> None:
    compose = load_compose("apps/docling/compose.yml")
    service = compose["services"]["docling"]
    metadata = service["x-nabla"]

    assert service["image"].startswith("quay.io/docling-project/docling-serve-cpu:${DOCLING_VERSION:-v1.43.0@sha256:")
    assert service["ports"] == [
        {
            "name": "web",
            "target": 5001,
            "published": "5001",
            "host_ip": "172.17.0.24",
            "protocol": "tcp",
            "app_protocol": "http",
        }
    ]
    assert set(service["networks"]) == {"intranet", "traefik_network"}
    assert metadata["internalUrl"] == "http://docling:5001"
    assert metadata["url"] == "https://docling.int.albandrieu.com"
    assert metadata["monitoring"]["target"].endswith(":5001/ready")

    # Une limite de 2 Gio ne couvre pas un PDF de 110 pages (apps/docling/README.md).
    assert service["mem_limit"] == "4g"
    assert service["environment"]["DOCLING_SERVE_ENG_LOC_NUM_WORKERS"] == "1"

    relation = compose["x-nabla"]["relations"][0]
    assert relation == {
        "source": "openrag-backend",
        "target": "docling",
        "type": "consumesApi",
        "strength": "required",
        "description": "OpenRAG sends document conversion requests to the repository-managed Docling Serve API.",
        "evidence": ["apps/openrag/compose.yml:DOCLING_SERVE_URL"],
    }


def test_joplin_uses_shared_postgres_and_private_ingress() -> None:
    compose = load_compose("apps/joplin/compose.yml")
    service = compose["services"]["joplin"]
    metadata = service["x-nabla"]

    assert service["image"].startswith("joplin/server:3.7.3@sha256:")
    # A name of the server certificate, mapped to the shared PostgreSQL address.
    assert service["environment"]["POSTGRES_HOST"] == "postgres.int.albandrieu.com"
    assert "postgres.int.albandrieu.com:172.17.0.24" in service["extra_hosts"]
    assert service["environment"]["POSTGRES_PORT"] == "5432"
    assert service["environment"]["POSTGRES_DATABASE"] == "joplin"
    assert service["environment"]["POSTGRES_USER"] == "joplin"
    assert "/mnt/cpool/secrets/runtime/joplin/.env.secrets" in service["env_file"]
    assert "POSTGRES_PASSWORD" not in service["environment"]
    assert metadata["url"] == "https://joplin.albandrieu.com"
    assert metadata["monitoring"]["target"].endswith(":22300/api/ping")

    relations = {(item["target"], item["type"]) for item in metadata["relations"]}
    assert "postgresql" in depends_on("joplin")
    assert ("traefik", "exposedBy") in relations
    assert ("cloudflare-tunnel", "exposedBy") in relations
    assert service["environment"]["APP_BASE_URL"] == "https://joplin.albandrieu.com"
