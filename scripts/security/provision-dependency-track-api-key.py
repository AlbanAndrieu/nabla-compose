#!/usr/bin/env python3
"""Clé API Dependency-Track limitée au homelab (H13), rangée dans Vaultwarden.

Crée l'équipe ``nabla-homelab-ctem`` aux seules permissions d'import SBOM et de
lecture, génère sa clé et l'enregistre dans le champ masqué ``DT_API_KEY`` de
l'élément ``nabla/prod/dependency-track``. Aucune valeur n'est affichée.

- ``--check`` (défaut) : hors ligne, valide le contrat et affiche le plan.
- ``--apply`` : mutation (équipe, permissions, clé, champ du coffre).
- ``--verify`` : relit la clé du coffre ; ``/team/self`` doit répondre 200 avec la
  bonne équipe et ``/project`` anonyme doit être refusé.

Refuse de régénérer une clé existante : la rotation reste une décision du
propriétaire. L'API visée est l'adresse LAN, jamais une URL publique.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/secrets"))

ITEM = "nabla/prod/dependency-track"
ADMIN_FIELD = "DT_ADMIN_PASSWORD"
KEY_FIELD = "DT_API_KEY"
TEAM = "nabla-homelab-ctem"
# Import SBOM vers un projet de laboratoire et lecture des résultats ; aucun droit
# d'administration, d'accès aux politiques ni de gestion des utilisateurs.
PERMISSIONS = (
    "BOM_UPLOAD",
    "PROJECT_CREATION_UPLOAD",
    "VIEW_PORTFOLIO",
    "VIEW_VULNERABILITY",
)
DEFAULT_API = "http://172.17.0.24:31083"
TIMEOUT = 20


class ProvisionError(RuntimeError):
    """Échec assaini : ne jamais y inclure de secret."""


def lan_api(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as exc:
        raise ProvisionError("l'API doit être une adresse IP LAN") from exc
    if parsed.scheme != "http" or not address.is_private or parsed.path not in ("", "/"):
        raise ProvisionError("l'API doit être http://<IP privée>:<port>")
    return url.rstrip("/")


def request(api: str, method: str, path: str, *, token: str | None = None,
            api_key: str | None = None, form: dict | None = None,
            body: object | None = None,
            accept: str = "application/json") -> tuple[int, bytes]:
    headers = {"Accept": accept}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if api_key:
        headers["X-Api-Key"] = api_key
    req = urllib.request.Request(f"{api}/api{path}", data=data, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310 (LAN validé)
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ProvisionError(f"API injoignable : {type(exc).__name__}") from exc


def vault():
    from import_env_to_bitwarden import exact_items
    from render_from_bitwarden import BitwardenClient, load_manifest

    if os.geteuid() == 0:
        raise ProvisionError("le coffre exige un opérateur non root déverrouillé")
    manifest = load_manifest(ROOT / "config/secrets/manifest.json")
    client = BitwardenClient(session=os.environ.get("BW_SESSION", ""),
                             server=manifest["server"])
    client.verify()
    folder = manifest["folder"]
    client.verify_folder(folder["id"], folder["name"])
    found = exact_items(client, name=ITEM, folder_id=folder["id"])
    if len(found) != 1:
        raise ProvisionError("élément Dependency-Track absent ou en double")
    return client, found[0]


def field(item: dict, name: str) -> str | None:
    values = [f.get("value") for f in item.get("fields") or [] if f.get("name") == name]
    if len(values) > 1:
        raise ProvisionError(f"champ {name} en double")
    return values[0] if values else None


def admin_token(api: str, item: dict) -> str:
    username = (item.get("login") or {}).get("username")
    password = field(item, ADMIN_FIELD)
    if not username or not password:
        raise ProvisionError("identifiant administrateur absent du coffre")
    status, raw = request(api, "POST", "/v1/user/login",
                          form={"username": username, "password": password},
                          accept="text/plain")  # le login renvoie le JWT en texte brut
    if status != 200 or not raw:
        raise ProvisionError(f"connexion administrateur refusée (HTTP {status})")
    return raw.decode().strip()


def ensure_team(api: str, token: str) -> dict:
    status, raw = request(api, "GET", "/v1/team", token=token)
    if status != 200:
        raise ProvisionError(f"lecture des équipes refusée (HTTP {status})")
    teams = [t for t in json.loads(raw) if t.get("name") == TEAM]
    if len(teams) > 1:
        raise ProvisionError("équipe CTEM en double")
    if teams:
        return teams[0]
    status, raw = request(api, "PUT", "/v1/team", token=token, body={"name": TEAM})
    if status not in (200, 201):
        raise ProvisionError(f"création de l'équipe refusée (HTTP {status})")
    return json.loads(raw)


def apply(api: str) -> None:
    from import_env_to_bitwarden import edit_item, sync_after_write

    client, item = vault()
    if field(item, KEY_FIELD):
        print(f"EXISTS: {KEY_FIELD} déjà dans le coffre ; aucune rotation silencieuse")
        return
    token = admin_token(api, item)
    team = ensure_team(api, token)
    granted = {p.get("name") for p in team.get("permissions") or []}
    for permission in PERMISSIONS:
        if permission not in granted:
            status, _ = request(api, "POST",
                                f"/v1/permission/{permission}/team/{team['uuid']}",
                                token=token)
            if status not in (200, 304):
                raise ProvisionError(f"permission {permission} refusée (HTTP {status})")
    extra = granted - set(PERMISSIONS)
    if extra:
        raise ProvisionError(f"équipe {TEAM} porte des droits en trop : {sorted(extra)}")
    status, raw = request(api, "PUT", f"/v1/team/{team['uuid']}/key", token=token)
    if status not in (200, 201):
        raise ProvisionError(f"génération de clé refusée (HTTP {status})")
    key = json.loads(raw).get("key")
    if not isinstance(key, str) or len(key) < 20:
        raise ProvisionError("réponse de clé inattendue")
    item = dict(item)
    item["fields"] = list(item.get("fields") or []) + [
        {"name": KEY_FIELD, "value": key, "type": 1}  # type 1 = champ masqué
    ]
    edit_item(client, item_id=item["id"], payload=item)
    if not sync_after_write(client, [ITEM]):
        raise ProvisionError("clé écrite mais synchronisation du coffre non vérifiée")
    print(f"PASS: équipe {TEAM} ({len(PERMISSIONS)} permissions), clé rangée dans "
          f"{ITEM}/{KEY_FIELD} ; valeur masquée")


def verify(api: str) -> None:
    _, item = vault()
    key = field(item, KEY_FIELD)
    if not key:
        raise ProvisionError(f"{KEY_FIELD} absent du coffre")
    status, raw = request(api, "GET", "/v1/team/self", api_key=key)
    name = json.loads(raw).get("name") if status == 200 and raw else None
    anonymous, _ = request(api, "GET", "/v1/project")
    if status != 200 or name != TEAM or anonymous not in (401, 403):
        raise ProvisionError(
            f"vérification KO : clé HTTP {status}, équipe {name!r}, anonyme HTTP {anonymous}")
    print(f"PASS: clé du coffre acceptée (équipe {TEAM}), anonyme HTTP {anonymous}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--api", default=DEFAULT_API)
    args = parser.parse_args()
    try:
        api = lan_api(args.api)
        if args.apply:
            apply(api)
        elif args.verify:
            verify(api)
        else:
            print(f"PLAN: équipe {TEAM}, permissions {', '.join(PERMISSIONS)}, "
                  f"clé -> {ITEM}/{KEY_FIELD} via {api} (aucune mutation)")
    except ProvisionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
