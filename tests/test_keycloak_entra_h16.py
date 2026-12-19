"""H16 (19/12/2026, AADSTS50020) : tenant explicite, refus avant écriture, sélecteur de compte."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
REALM = ROOT / "kubernetes" / "keycloak" / "config-cli" / "realms" / "nabla.yaml"
TENANT = "441414ec-960f-4d6a-a00c-d0d14955a7f1"
OTHER = "b3671f18-88f2-4a6d-8713-d1f8333a6d03"
CLIENT = "61aa33b4-811d-45b4-854f-ff34e80f68a3"


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def mint(monkeypatch):
    module = _load("scripts/entra/mint-keycloak-broker-secret.py", "mint_broker")
    calls: list[tuple[str, ...]] = []

    def fake_run(*args: str, stdin: str | None = None) -> str:
        calls.append(args)
        if args[:3] == ("az", "account", "show"):
            return module.ACTIVE_TENANT
        if args[:4] == ("az", "ad", "app", "list"):
            return CLIENT
        raise AssertionError(f"écriture inattendue : {args[:4]}")

    module.ACTIVE_TENANT = TENANT
    monkeypatch.setattr(module, "run", fake_run)
    module.calls = calls
    return module


def _item(tenant: str, client: str) -> dict:
    return {"fields": [{"name": "KEYCLOAK_ENTRA_TENANT_ID", "value": tenant},
                       {"name": "KEYCLOAK_ENTRA_CLIENT_ID", "value": client}]}


def test_bootstrap_accepts_the_matching_tenant(mint) -> None:
    assert mint.check_target(TENANT, _item(TENANT, CLIENT)) == (TENANT, CLIENT)


@pytest.mark.parametrize("expected", ["", "organizations", "common"])
def test_bootstrap_refuses_an_implicit_tenant_before_any_az_call(mint, expected: str) -> None:
    with pytest.raises(SystemExit, match="GUID du tenant"):
        mint.check_target(expected, None)
    assert mint.calls == []


def test_bootstrap_refuses_the_other_logged_in_tenant(mint) -> None:
    mint.ACTIVE_TENANT = OTHER
    with pytest.raises(SystemExit, match="az login --tenant"):
        mint.check_target(TENANT, None)
    assert all(call[:4] != ("az", "ad", "app", "credential") for call in mint.calls)


@pytest.mark.parametrize("item", [_item(OTHER, CLIENT), _item(TENANT, "00000000-0000-0000-0000-000000000000")])
def test_bootstrap_refuses_an_item_of_another_tenant_or_app(mint, item: dict) -> None:
    with pytest.raises(SystemExit, match="corriger l'item"):
        mint.check_target(TENANT, item)


def test_materialize_refuses_a_multitenant_or_foreign_entra_item(monkeypatch) -> None:
    module = _load("scripts/talos/materialize-keycloak-idp-secret.py", "materialize_idp")
    good = {"KEYCLOAK_ENTRA_TENANT_ID": TENANT, "KEYCLOAK_ENTRA_CLIENT_ID": CLIENT}
    monkeypatch.delenv("ENTRA_NABLA_TENANT_ID", raising=False)
    module.check_entra(good)
    with pytest.raises(SystemExit, match="GUID"):
        module.check_entra({**good, "KEYCLOAK_ENTRA_TENANT_ID": "organizations"})
    monkeypatch.setenv("ENTRA_NABLA_TENANT_ID", OTHER)
    with pytest.raises(SystemExit, match="attendu"):
        module.check_entra(good)


def test_entra_idp_has_no_multitenant_fallback_and_always_offers_account_choice() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    (entra,) = [i for i in realm["identityProviders"] if i["alias"] == "entra"]
    config = entra["config"]
    urls = [config[k] for k in ("issuer", "authorizationUrl", "tokenUrl", "jwksUrl")]
    assert all("$(env:KEYCLOAK_ENTRA_TENANT_ID:-unset)" in u for u in urls)
    assert not any(word in u for u in urls for word in ("organizations", "common", "consumers"))
    assert config["prompt"] == "select_account"
    # Récupération : GitHub reste un IdP lié du propriétaire.
    (owner,) = [u for u in realm["users"] if u["username"] == "albanandrieu"]
    assert {f["identityProvider"] for f in owner["federatedIdentities"]} == {"entra", "github"}


def test_owner_client_logout_returns_only_to_exact_owner_pages() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    (client,) = [c for c in realm["clients"] if c["clientId"] == "fastapi-sample"]
    uris = client["attributes"]["post.logout.redirect.uris"].split("##")
    callbacks = {u.removesuffix("/ui/session/keycloak/callback") for u in client["redirectUris"]}
    assert set(uris) == callbacks
    assert all(u.startswith("https://") and "*" not in u for u in uris)
