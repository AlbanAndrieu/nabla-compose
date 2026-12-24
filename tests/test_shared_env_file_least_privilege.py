"""A service that shares an env_file must not receive the secrets it never reads (H03)."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SENTRY = {"SENTRY_SECRET_KEY", "SENTRY_SYSTEM_SECRET_KEY", "SENTRY_DB_PASSWORD"}
CLICKHOUSE = {"CLICKHOUSE_PASSWORD", "CLICKHOUSE_READONLY_PASSWORD", "CLICKHOUSE_TRACE_PASSWORD"}
RELAY = {"RELAY_SECRET_KEY", "RELAY_REDIS_URL"}
CLOUDFLARE = {"CF_API_KEY", "CF_DNS_API_TOKEN", "CF_TOKEN", "CLOUDFLARE_API_TOKEN"}

WITHHELD = {
    ("crowdsec", "crowdsec"): {"CLOUDFLARE_CROWDSEC_BOUNCER_TOKEN"},
    ("crowdsec", "cloudflare-worker-bouncer"): {"BOUNCER_KEY_PFSENSE_FIREWALL"},
    ("homarr", "homarr-sync"): {"SECRET_ENCRYPTION_KEY"},
    ("pihole", "pihole-dns-sync"): CLOUDFLARE | {"TRAEFIK_DASHBOARD_BASIC_AUTH"},
    ("plumber", "plumber"): {"JOBS_DB_PASSWORD", "JOBS_REDIS_PASSWORD"},
    ("sentry", "relay"): SENTRY | CLICKHOUSE,
}


def services(app: str) -> dict:
    return yaml.safe_load((ROOT / "apps" / app / "compose.yml").read_text(encoding="utf-8"))["services"]


@pytest.mark.parametrize(("app", "name"), sorted(WITHHELD))
def test_unused_secrets_are_withheld(app: str, name: str) -> None:
    environment = services(app)[name]["environment"]

    # An empty value in `environment` wins over the env_file.
    assert {key for key in WITHHELD[app, name] if environment.get(key) != ""} == set()


def test_sentry_services_only_see_their_own_secrets() -> None:
    for name, service in services("sentry").items():
        environment = service.get("environment") or {}
        if name.startswith("snuba-"):
            withheld, needed = SENTRY | RELAY, CLICKHOUSE
        elif name.startswith("sentry-"):
            withheld, needed = CLICKHOUSE | RELAY, SENTRY
        else:
            continue
        assert all(environment.get(key) == "" for key in withheld), name
        assert not needed & set(environment), name


def test_dns_sync_cannot_read_traefik_secret_files() -> None:
    service = services("pihole")["pihole-dns-sync"]

    assert "/dev/null:/etc/traefik/.env:ro" in service["volumes"]
    assert "/dev/null:/etc/traefik/.env.secrets:ro" in service["volumes"]
    assert "/etc/traefik/certs" in service["tmpfs"]
