#!/usr/bin/env python3
"""Active la source de vulnérabilités OSV de Dependency-Track 5 (H13).

Avec la seule source NVD, l'analyseur interne n'apparie que par CPE : un SBOM
CycloneDX qui ne porte que des purl (cas de nos SBOM Python/npm) donne 0 finding.
OSV fournit des données indexées par purl pour les écosystèmes déjà configurés.

  --check (défaut) : affiche l'état actuel et le plan, sans rien modifier.
  --apply          : active OSV en conservant le reste de sa configuration.

Lancer via `bw-session run` (compte admin du coffre). N'affiche que des booléens
et des listes d'écosystèmes, jamais une valeur de type chaîne.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "secrets"))
_spec = importlib.util.spec_from_file_location(
    "dt_provision", HERE / "provision-dependency-track-api-key.py")
prov = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prov)

# Sources voulues : OSV en plus de NVD. GitHub exigerait un jeton : hors périmètre.
DESIRED = {"osv": True, "nvd": True}


def plan(current: dict[str, dict]) -> dict[str, dict]:
    """Renvoie, par source à modifier, la configuration complète à envoyer."""
    changes = {}
    for name, enabled in DESIRED.items():
        cfg = current.get(name)
        if cfg is None:
            raise prov.ProvisionError(f"source {name} absente de Dependency-Track")
        if cfg.get("enabled") is not enabled:
            changes[name] = {**cfg, "enabled": enabled}
    return changes


def describe(cfg: dict) -> dict:
    return {k: v for k, v in cfg.items() if isinstance(v, (bool, list))}


def v2(api: str, token: str, method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(  # noqa: S310 (URL LAN validée par lan_api)
        f"{api}/api/v2{path}", data=data, method=method,
        # Les erreurs v2 sont en application/problem+json : sans lui dans Accept,
        # le serveur répond 406 et masque la vraie erreur de validation.
        headers={"Accept": "application/json, application/problem+json", "Content-Type": "application/json",
                 "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=prov.TIMEOUT) as resp:  # noqa: S310 (LAN validé)
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read() or b"null")
        except ValueError:
            detail = None
        return exc.code, detail


def config_path(name: str) -> str:
    return f"/extension-points/vuln-data-source/extensions/{name}/config"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--api", default=prov.DEFAULT_API)
    args = parser.parse_args()
    try:
        api = prov.lan_api(args.api)
        _, item = prov.vault()
        token = prov.admin_token(api, item)
        current = {}
        for name in DESIRED:
            status, body = v2(api, token, "GET", config_path(name))
            if status != 200 or not isinstance(body, dict):
                raise prov.ProvisionError(f"lecture de la source {name} : HTTP {status}")
            current[name] = body["config"]
            print(f"{name}: {describe(current[name])}")
        changes = plan(current)
        if not changes:
            print("PASS: sources déjà conformes")
            return 0
        for name, cfg in changes.items():
            print(f"PLAN: {name}.enabled -> {cfg['enabled']}")
        if not args.apply:
            print("check seulement ; relancer avec --apply")
            return 0
        for name, cfg in changes.items():
            status, detail = v2(api, token, "PUT", config_path(name), {"config": cfg})
            if status not in (204, 304):
                # Seuls title/detail du problem+json, jamais le corps brut.
                why = {k: detail[k] for k in ("title", "detail", "errors") if isinstance(detail, dict) and k in detail}
                raise prov.ProvisionError(f"mise à jour de {name} refusée (HTTP {status}) {why or ''}".rstrip())
            print(f"APPLIED: {name}.enabled = {cfg['enabled']}")
        return 0
    except prov.ProvisionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
