#!/usr/bin/env python3
"""Create the Keycloak broker client secret in Entra and store it in Vaultwarden.

The app registration itself is OpenTofu (terraform/entra/keycloak-broker.tofu); its
secret is minted here so it never lands in the HCP state. Run on the workstation:

  export ENTRA_NABLA_TENANT_ID=441414ec-960f-4d6a-a00c-d0d14955a7f1
  bw-session run python3 scripts/entra/mint-keycloak-broker-secret.py            # check only
  bw-session run python3 scripts/entra/mint-keycloak-broker-secret.py --apply    # mint + store
  bw-session run python3 scripts/entra/mint-keycloak-broker-secret.py --apply --rotate

Le tenant est explicite (--tenant ou ENTRA_NABLA_TENANT_ID) et doit être le
tenant actif d'`az` : H16 (19/12) a montré deux tenants personnels côte à côte,
et `az` seul suivrait celui qui est connecté. Tous les contrôles précèdent la
première écriture. The secret goes from `az` to `bw` through pipes: never argv,
stdout or a file.
"""

from __future__ import annotations

import argparse
import base64
from datetime import date, timedelta
import json
import os
import re
import subprocess
import sys

APP_NAME = "nabla-iam-keycloak-broker"
ITEM = "nabla/prod/keycloak-entra-broker"
FOLDER = "44a92b83-2762-4fa5-a238-f84396fd26f9"  # same folder as nabla/prod/keycloak
SECRET_DAYS = 365  # rotate yearly with --rotate
GUID = re.compile(r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")


def run(*args: str, stdin: str | None = None) -> str:
    # Fixed az/bw argv built here, no shell; the secret only travels on stdin/stdout.
    return subprocess.run(args, input=stdin,  # noqa: S603
                          check=True, capture_output=True, text=True).stdout.strip()


def find_item() -> dict | None:
    items = json.loads(run("bw", "list", "items", "--search", ITEM))
    return next((i for i in items if i["name"] == ITEM), None)


def stored(item: dict | None, name: str) -> str:
    return next((f.get("value") or "" for f in (item or {}).get("fields") or [] if f.get("name") == name), "")


def check_target(expected: str, item: dict | None) -> tuple[str, str]:
    """Renvoie (tenant, client id) si tenant, application et item concordent ; sinon arrête."""
    if not GUID.match(expected or ""):
        sys.exit("refusé : donner le GUID du tenant Entra avec --tenant ou ENTRA_NABLA_TENANT_ID")
    tenant = run("az", "account", "show", "--query", "tenantId", "-o", "tsv")
    if tenant.lower() != expected.lower():
        sys.exit(f"refusé : az est connecté au tenant {tenant}, attendu {expected} (az login --tenant {expected})")
    app_ids = run("az", "ad", "app", "list", "--display-name", APP_NAME, "--query", "[].appId", "-o", "tsv").split()
    if len(app_ids) != 1:
        sys.exit(f"expected exactly one app {APP_NAME} (found {len(app_ids)}): apply terraform/entra first")
    client_id = app_ids[0]
    for name, value in (("KEYCLOAK_ENTRA_TENANT_ID", tenant), ("KEYCLOAK_ENTRA_CLIENT_ID", client_id)):
        if stored(item, name) and stored(item, name).lower() != value.lower():
            sys.exit(f"refusé : {ITEM} contient un autre {name} ({stored(item, name)}, actif {value}) ; corriger l'item d'abord")
    return tenant, client_id


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="mint the secret and store it")
    parser.add_argument("--rotate", action="store_true", help="replace the secret of an existing item")
    parser.add_argument("--tenant", default=os.environ.get("ENTRA_NABLA_TENANT_ID", ""),
                        help="GUID du tenant Entra attendu (défaut : ENTRA_NABLA_TENANT_ID)")
    args = parser.parse_args()

    item = find_item()
    tenant, client_id = check_target(args.tenant, item)
    if item and not args.rotate:
        sys.exit(f"{ITEM} already exists: use --rotate to replace its secret")
    print(f"app {APP_NAME} found (client id {client_id}); item {ITEM} {'exists' if item else 'absent'}")
    if not args.apply:
        print("CHECK ONLY: no secret created. Re-run with --apply.")
        return 0

    end = (date.today() + timedelta(days=SECRET_DAYS)).isoformat()
    secret = run("az", "ad", "app", "credential", "reset", "--id", client_id, "--append",
                 "--display-name", "keycloak-realm-nabla", "--end-date", end, "--query", "password", "-o", "tsv")
    if len(secret) < 20:
        sys.exit("refused: az returned no usable secret")
    fields = {
        "KEYCLOAK_ENTRA_TENANT_ID": (tenant, 0),
        "KEYCLOAK_ENTRA_CLIENT_ID": (client_id, 0),
        "KEYCLOAK_ENTRA_CLIENT_SECRET": (secret, 1),
    }
    body = item or {"type": 1, "name": ITEM, "folderId": FOLDER, "login": {"username": APP_NAME, "uris": []}}
    body["notes"] = f"Entra client secret for the Keycloak realm nabla IdP; expires {end}."
    body["fields"] = [{"name": k, "value": v, "type": t} for k, (v, t) in fields.items()]
    payload = base64.b64encode(json.dumps(body).encode()).decode()
    if item:
        run("bw", "edit", "item", item["id"], stdin=payload)
    else:
        run("bw", "create", "item", stdin=payload)
    run("bw", "sync")
    print(f"{'rotated' if item else 'created'} {ITEM} (secret expires {end}; value not shown)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
