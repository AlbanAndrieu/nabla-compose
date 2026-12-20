"""Keycloak exposure and realm-as-code contracts (owner decision 2026-11-06)."""

from __future__ import annotations

from pathlib import Path
import re
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parents[1]
TUNNEL = ROOT / "terraform" / "cloudflare" / "tunnel.tofu"
CONFIG_CLI = ROOT / "kubernetes" / "keycloak" / "config-cli"
REALM = CONFIG_CLI / "realms" / "nabla.yaml"
SCRIPT = ROOT / "scripts" / "truenas" / "apply-keycloak-config.sh"
TALOS_SCRIPT = ROOT / "scripts" / "talos" / "apply-keycloak-config.sh"


def _keycloak_rules() -> list[tuple[str | None, str]]:
    text = TUNNEL.read_text(encoding="utf-8")
    rules = []
    # Route objects of local.tunnel_ingress (one item per four-space block).
    for block in re.findall(r"(?ms)^    \{\n(.*?)^    \},\n", text):
        host = re.search(r'hostname\s*=\s*"([^"]+)"', block)
        if not host or host.group(1) != "keycloak.albandrieu.com":
            continue
        path = re.search(r'path\s*=\s*"([^"]+)"', block)
        service = re.search(r'service\s*=\s*"([^"]+)"', block)
        assert service is not None
        rules.append((path.group(1) if path else None, service.group(1)))
    return rules


def test_master_realm_is_refused_before_production_paths() -> None:
    rules = _keycloak_rules()

    assert rules == [
        ("^/realms/master(/|$)", "http_status:404"),
        ("^/(realms/nabla|resources)/", "http://172.17.0.50:30238"),
        (None, "http_status:404"),
    ]


def test_nabla_realm_is_hardened_and_secret_free() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))

    assert realm["realm"] == "nabla"
    assert realm["enabled"] is True
    assert realm["sslRequired"] == "external"
    assert realm["registrationAllowed"] is False
    assert realm["bruteForceProtected"] is True
    assert realm["accessTokenLifespan"] <= 300
    serialized = REALM.read_text(encoding="utf-8").lower()
    # Secrets only as config-cli references, never literal values.
    for line in serialized.splitlines():
        if "secret:" in line or "password:" in line:
            assert "$(env:" in line, line
    # 05/12: keycloak-config-cli substitutes variables in comments too; an
    # undefined one aborts the whole import.
    assert not [line for line in serialized.splitlines() if line.lstrip().startswith("#") and "$(env:" in line]


def test_apply_script_is_read_only_by_default_and_keeps_secret_out_of_argv() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    assert 'MODE="${1:---check}"' in script
    assert 'NABLA_RUNTIME_CHANGE_APPROVED:-}" == "yes"' in script
    assert "--env-file" in script and "chmod 0600" in script
    assert "KEYCLOAK_PASSWORD=${" not in script.replace('printf \'KEYCLOAK_PASSWORD=%s\\n\'', "")
    assert re.search(r"keycloak-config-cli:[0-9.]+-[0-9.]+@sha256:[0-9a-f]{64}", script)
    assert "realm: master" in script  # the script refuses to manage master


def test_cli_client_is_public_device_flow_only() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    (client,) = [c for c in realm["clients"] if c["clientId"] == "fastapi-sample-cli"]

    assert client["publicClient"] is True
    assert client["attributes"]["oauth2.device.authorization.grant.enabled"] == "true"
    # No browser redirect, no implicit flow, no password grant (ROPC).
    for flow in ("standardFlowEnabled", "implicitFlowEnabled", "directAccessGrantsEnabled"):
        assert client[flow] is False, flow
    assert client["redirectUris"] == [] and client["webOrigins"] == []


def test_owner_browser_client_is_pkce_only_with_exact_https_redirects() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    (client,) = [c for c in realm["clients"] if c["clientId"] == "fastapi-sample"]

    assert client["publicClient"] is True and client["standardFlowEnabled"] is True
    assert client["attributes"]["pkce.code.challenge.method"] == "S256"
    for flow in ("implicitFlowEnabled", "directAccessGrantsEnabled", "serviceAccountsEnabled"):
        assert client[flow] is False, flow
    # Exact HTTPS callbacks only: a wildcard would let any path receive the code.
    assert client["redirectUris"]
    for uri in client["redirectUris"]:
        assert uri.startswith("https://") and "*" not in uri
        assert uri.endswith("/api/ui/session/keycloak/callback")
    assert client["webOrigins"] == []


SITE_CLIENTS = {
    # clientId -> (origine canonique, page de compte après déconnexion)
    "nabla-site-alban": (
        "https://www.albanandrieu.com",
        ["https://www.albanandrieu.com/account", "https://www.albanandrieu.com/fr/account"],
    ),
    "nabla-site-bababou": (
        "https://www.bababou.com",
        ["https://www.bababou.com/account", "https://www.bababou.com/en/account"],
    ),
}


def test_site_clients_are_pkce_only_with_exact_https_redirects() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    ids = [c["clientId"] for c in realm["clients"]]
    # Le client historique « nabla-site » n'existe plus : un client par Site.
    assert "nabla-site" not in ids
    for client_id, (origin, post_logout) in SITE_CLIENTS.items():
        (client,) = [c for c in realm["clients"] if c["clientId"] == client_id]

        # Client public : aucun secret ne peut fuiter, le code est lié au verifier PKCE.
        assert client["publicClient"] is True and client["standardFlowEnabled"] is True
        assert client["attributes"]["pkce.code.challenge.method"] == "S256"
        for flow in ("implicitFlowEnabled", "directAccessGrantsEnabled", "serviceAccountsEnabled"):
            assert client[flow] is False, (client_id, flow)
        # Rappel : uniquement l'hôte canonique de ce Site, sans joker.
        assert client["redirectUris"] == [f"{origin}/api/auth/callback"], client_id
        assert client["webOrigins"] == []
        # Déconnexion : uniquement la page de compte de ce Site, sans joker.
        assert client["attributes"]["post.logout.redirect.uris"].split("##") == post_logout, client_id


def test_talos_job_reads_the_admin_secret_from_the_cluster_and_is_locked_down() -> None:
    docs = [
        d
        for f in ("job.yaml", "networkpolicy.yaml")
        for d in yaml.safe_load_all((CONFIG_CLI / f).read_text(encoding="utf-8"))
    ]
    job = next(d for d in docs if d["kind"] == "Job")
    pod = job["spec"]["template"]["spec"]
    (container,) = pod["containers"]
    env = {e["name"]: e for e in container["env"]}

    # Checkov CKV_K8S_35: the admin password is a mounted file (Spring configtree),
    # never an environment variable.
    assert "KEYCLOAK_PASSWORD" not in env
    # Only the optional IdP keys of keycloak-idp are env variables (config-cli substitution).
    refs = [e["valueFrom"]["secretKeyRef"] for e in container["env"] if "valueFrom" in e]
    assert refs and all(r["name"] == "keycloak-idp" and r["optional"] is True for r in refs)
    assert env["SPRING_CONFIG_IMPORT"]["value"] == "configtree:/run/secrets/keycloak/"
    (secret,) = [v["secret"] for v in pod["volumes"] if "secret" in v]
    assert secret["secretName"] == "keycloak-runtime"
    assert secret["items"] == [{"key": "KC_BOOTSTRAP_ADMIN_PASSWORD", "path": "keycloak.password"}]
    assert job["metadata"]["namespace"] == "keycloak"
    assert pod["securityContext"]["runAsUser"] >= 10000
    assert container["resources"]["limits"]["cpu"]
    assert pod["automountServiceAccountToken"] is False
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]
    # Same pinned image as the TrueNAS script.
    pin = re.search(r"keycloak-config-cli:[^\s\"]+", SCRIPT.read_text(encoding="utf-8"))
    assert pin and container["image"].endswith(pin.group(0))
    # The default-deny namespace only opens Job -> Keycloak :8080.
    policies = {d["metadata"]["name"]: d for d in docs if d["kind"] == "NetworkPolicy"}
    ingress = policies["keycloak-ingress-config-cli"]["spec"]["ingress"]
    assert ingress == [
        {
            "from": [{"podSelector": {"matchLabels": {"app.kubernetes.io/name": "keycloak-config-cli"}}}],
            "ports": [{"protocol": "TCP", "port": 8080}],
        },
    ]


def test_talos_apply_script_is_read_only_by_default() -> None:
    script = TALOS_SCRIPT.read_text(encoding="utf-8")

    assert 'MODE="${1:---check}"' in script
    assert 'NABLA_RUNTIME_CHANGE_APPROVED:-}" == "yes"' in script
    assert "--dry-run=server" in script
    assert "realm: master" in script


def test_idps_are_off_by_default_and_never_create_users() -> None:
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    idps = {i["alias"]: i for i in realm["identityProviders"]}

    assert set(idps) == {"entra", "github"}
    flow = "nabla link existing user only"
    for alias, idp in idps.items():
        # The default after substitution with no Secret key is disabled.
        assert idp["enabled"] == f"$(env:KEYCLOAK_{alias.upper()}_ENABLED:-false)", alias
        assert idp["firstBrokerLoginFlowAlias"] == flow, alias
        assert idp["trustEmail"] is False and idp["storeToken"] is False, alias
    assert "login.microsoftonline.com/$(env:KEYCLOAK_ENTRA_TENANT_ID" in idps["entra"]["config"]["issuer"]
    (link_only,) = [f for f in realm["authenticationFlows"] if f["alias"] == flow]
    steps = [(e["authenticator"], e["requirement"]) for e in link_only["authenticationExecutions"]]
    # No idp-create-user-if-unique / review-profile: an unknown account is refused.
    assert steps == [("idp-detect-existing-broker-user", "REQUIRED"), ("idp-auto-link", "REQUIRED")]
    assert all("credentials" not in u for u in realm["users"])
    # Every IdP reaches the owner only through an explicit link, never by e-mail
    # detection (05/12: detection failed for both), and no personal e-mail in git.
    (owner,) = [u for u in realm["users"] if u["username"] == "albanandrieu"]
    links = {f["identityProvider"]: f for f in owner["federatedIdentities"]}
    assert set(links) == set(idps)
    assert all(f["userId"] and "@" not in f["userName"] for f in links.values())


def test_keycloak_may_reach_exactly_its_identity_providers() -> None:
    policy = yaml.safe_load(
        (ROOT / "kubernetes" / "keycloak" / "cilium-egress-identity-providers.yaml").read_text(encoding="utf-8"),
    )
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    rule = next(r for r in policy["spec"]["egress"] if "toFQDNs" in r)
    names = {f["matchName"] for f in rule["toFQDNs"]}

    # 05/12: without this egress the GitHub broker hung until its timeout.
    assert "matchPattern" not in str(rule["toFQDNs"])  # exact hosts only, no wildcard
    assert rule["toPorts"] == [{"ports": [{"port": "443", "protocol": "TCP"}]}]
    providers = {i["providerId"] for i in realm["identityProviders"]}
    if "github" in providers:
        assert {"github.com", "api.github.com"} <= names
    # Every OIDC IdP host (exact hostname, not a substring) must be reachable.
    oidc_hosts = {
        urlparse(i["config"]["issuer"]).hostname
        for i in realm["identityProviders"]
        if i["providerId"] == "oidc"
    }
    assert oidc_hosts <= names, oidc_hosts - names


def test_strix_pentest_users_are_plain_local_accounts() -> None:
    """Les comptes Strix n'ont ni secret, ni rôle, ni lien fédéré vers le propriétaire."""
    realm = yaml.safe_load(REALM.read_text(encoding="utf-8"))
    strix = [u for u in realm["users"] if u["username"].startswith("strix-")]
    assert {u["username"] for u in strix} == {"strix-pentest-a", "strix-pentest-b"}
    for user in strix:
        assert not set(user) & {"credentials", "federatedIdentities", "realmRoles", "clientRoles", "groups"}
        assert user["email"].endswith("@nabla.invalid")
