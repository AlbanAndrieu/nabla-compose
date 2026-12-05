"""GitHub OAuth Apps cannot be OpenTofu: their declared state is
config/github-apps/oauth-apps.yaml, checked here against the realm-as-code."""

from __future__ import annotations

from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "config" / "github-apps" / "oauth-apps.yaml"
REALM = ROOT / "kubernetes" / "keycloak" / "config-cli" / "realms" / "nabla.yaml"
KEYCLOAK_HOST = "https://keycloak.albandrieu.com"


def _apps() -> list[dict]:
    return yaml.safe_load(INVENTORY.read_text(encoding="utf-8"))["apps"]


def test_every_app_is_fully_declared_without_secret_values() -> None:
    apps = _apps()
    assert len({a["name"] for a in apps}) == len(apps)
    for app in apps:
        assert {"name", "settings_id", "purpose", "homepage", "callbacks", "device_flow",
                "credentials_in", "consumer", "status"} <= set(app), app["name"]
        assert app["status"] in {"active", "unused"}, app["name"]
        assert all(cb.startswith("https://") for cb in app["callbacks"]), app["name"]
    # GitHub client secrets start with a 40-hex value: none may land here.
    assert not re.search(r"\b[0-9a-f]{40}\b", INVENTORY.read_text(encoding="utf-8"))


def test_every_realm_github_idp_has_its_oauth_app_with_the_broker_callback() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    github_idps = [i for i in realm["identityProviders"] if i["providerId"] == "github"]
    callbacks = {cb for a in _apps() if a["status"] == "active" for cb in a["callbacks"]}

    assert github_idps
    for idp in github_idps:
        expected = f"{KEYCLOAK_HOST}/realms/{realm['realm']}/broker/{idp['alias']}/endpoint"
        assert expected in callbacks, expected


def test_keycloak_app_is_dedicated_and_has_no_device_flow() -> None:
    (app,) = [a for a in _apps() if a["name"] == "Nabla Keycloak"]

    # One app per consumer: its secret rotates without touching another service.
    assert len(app["callbacks"]) == 1
    assert app["device_flow"] is False
    assert app["credentials_in"] == "vaultwarden:nabla/prod/keycloak-github-idp"
