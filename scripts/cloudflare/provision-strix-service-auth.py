#!/usr/bin/env python3
"""Crée l'identité Cloudflare Access dédiée au pentest Strix (Service Token + policy).

Lecture seule par défaut (``--check``) : indique si le Service Token et la
policy réutilisable « Service Auth » existent déjà. ``--apply`` crée ce qui
manque. Le secret du Service Token n'est renvoyé par Cloudflare qu'à la
création : il est écrit dans un fichier 0600 sous ``$XDG_RUNTIME_DIR`` (tmpfs
propre à l'utilisateur), jamais sur la sortie. Le propriétaire le saisit
ensuite comme en-têtes de scan dans Strix et dans Vaultwarden, puis supprime
le fichier. Identité distincte de l'observateur et de ZAP : la révoquer
n'affecte qu'elle.

La policy s'attache ensuite aux applications Access avec le script versionné
``attach-observer-service-auth.py --policy-id <id> --host ... --apply``.

Usage (workstation) :
    bw-session run env CLOUDFLARE_ACCOUNT_ID=... python3 scripts/cloudflare/provision-strix-service-auth.py
    ... --apply
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from typing import Any

TOKEN_NAME = "strix-pentest"
POLICY_NAME = "Strix pentest Service Auth"
# Durée courte : l'accès d'un prestataire de pentest doit expirer de lui-même.
TOKEN_DURATION = "720h"

_spec = importlib.util.spec_from_file_location(
    "attach_service_auth", Path(__file__).with_name("attach-observer-service-auth.py")
)
assert _spec and _spec.loader
_attach = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_attach)


def policy_body(token_id: str) -> dict[str, Any]:
    """Policy réutilisable qui n'accepte que le Service Token Strix."""
    return {
        "name": POLICY_NAME,
        "decision": "non_identity",
        "include": [{"service_token": {"token_id": token_id}}],
        "exclude": [],
        "require": [],
        "session_duration": "24h",
    }


def policy_matches(policy: dict[str, Any], token_id: str) -> bool:
    """Vrai si la policy existante n'autorise que ce jeton, en Service Auth."""
    return (
        policy.get("decision") == "non_identity"
        and policy.get("include") == [{"service_token": {"token_id": token_id}}]
        and not policy.get("exclude")
        and not policy.get("require")
    )


def secret_path() -> Path:
    """Fichier du secret, dans le tmpfs utilisateur (dérivé de l'environnement seul)."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise SystemExit("❌ XDG_RUNTIME_DIR absent : pas de tmpfs privé pour le secret")
    return Path(runtime) / "strix-access" / "cloudflare-service-token.env"


def write_secret(token: dict[str, Any]) -> None:
    """Écrit client_id/secret dans un fichier 0600 ; ne renvoie rien de dérivé du secret."""
    path = secret_path()
    path.parent.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(f"CF-Access-Client-Id={token['client_id']}\n")
        handle.write(f"CF-Access-Client-Secret={token['client_secret']}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="crée le jeton et la policy manquants")
    parser.add_argument(
        "--rotate-secret", action="store_true", help="avec --apply : régénère le secret du jeton existant (perdu ou exposé)"
    )
    args = parser.parse_args()

    api_token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if not api_token or not account_id:
        print("❌ CLOUDFLARE_API_TOKEN et CLOUDFLARE_ACCOUNT_ID requis (valeurs jamais affichées)")
        return 2
    base = f"/accounts/{account_id}/access"

    tokens = [t for t in _attach._list(f"{base}/service_tokens", api_token) if t.get("name") == TOKEN_NAME]
    if len(tokens) > 1:
        print(f"❌ {len(tokens)} Service Tokens nommés {TOKEN_NAME!r} : à dédoublonner dans le tableau de bord")
        return 1
    token = tokens[0] if tokens else None
    if token and args.apply and args.rotate_secret:
        status, payload = _attach._api("POST", f"{base}/service_tokens/{token['id']}/rotate", api_token, {})
        if status not in (200, 201) or not payload.get("success"):
            print(f"❌ rotation du secret : HTTP {status} · {_attach._errors(payload)}")
            return 1
        write_secret(payload["result"])
        print(f"✅ secret du Service Token régénéré ; identifiants dans {secret_path()} (0600)")
    elif token:
        print(f"✅ Service Token {TOKEN_NAME!r} présent (id {token['id']}, expire {token.get('expires_at')})")
    elif not args.apply:
        print(f"📝 Service Token {TOKEN_NAME!r} absent : --apply le crée ({TOKEN_DURATION})")
    else:
        status, payload = _attach._api(
            "POST", f"{base}/service_tokens", api_token, {"name": TOKEN_NAME, "duration": TOKEN_DURATION}
        )
        if status not in (200, 201) or not payload.get("success"):
            print(f"❌ création du Service Token : HTTP {status} · {_attach._errors(payload)}")
            return 1
        token = payload["result"]
        write_secret(token)
        print(f"✅ Service Token créé (id {token['id']}) ; identifiants dans {secret_path()} (0600)")

    policies = [p for p in _attach._list(f"{base}/policies", api_token) if p.get("name") == POLICY_NAME]
    if len(policies) > 1:
        print(f"❌ {len(policies)} policies nommées {POLICY_NAME!r} : à dédoublonner")
        return 1
    policy = policies[0] if policies else None
    if policy:
        if token and not policy_matches(policy, token["id"]):
            print(f"❌ policy {policy['id']} existe mais n'autorise pas uniquement le jeton Strix")
            return 1
        print(f"✅ policy {POLICY_NAME!r} présente (id {policy['id']})")
    elif not token:
        print(f"📝 policy {POLICY_NAME!r} absente : créée après le jeton")
    elif not args.apply:
        print(f"📝 policy {POLICY_NAME!r} absente : --apply la crée")
    else:
        status, payload = _attach._api("POST", f"{base}/policies", api_token, policy_body(token["id"]))
        if status not in (200, 201) or not payload.get("success"):
            print(f"❌ création de la policy : HTTP {status} · {_attach._errors(payload)}")
            return 1
        policy = payload["result"]
        print(f"✅ policy créée (id {policy['id']})")
    if policy:
        print(f"➡️  attachement : attach-observer-service-auth.py --policy-id {policy['id']} --host ... --apply")
    print(json.dumps({"mode": "apply" if args.apply else "check", "token": bool(token), "policy": bool(policy)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
