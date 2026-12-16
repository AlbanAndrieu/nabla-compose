#!/usr/bin/env python3
"""Audite les routes Traefik LAN (*.int.albandrieu.com) sans créer de DNS public.

Hors ligne et en lecture seule : stdlib uniquement, pour tourner sur TrueNAS
comme sur la workstation. Lit les labels Host() des apps/*/compose.yml et les
expositions du catalogue V2 généré (catalog/generated/entities.json).
Une exposition LAN sans route est une candidate à revoir, jamais une
autorisation automatique.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "catalog/generated/entities.json"
APPS = ROOT / "apps"
INTERNAL_SUFFIX = ".int.albandrieu.com"
# Services LAN HTTP(S) sans interface web : une route *.int n'a pas de sens.
NON_UI_ENTITIES = {
    "squid": "proxy HTTP direct, pas une interface web",
    "opensearch": "API REST, l'interface passe par Graylog/OpenSearch Dashboards",
}
HOST_PATTERN = re.compile(r"Host\(`([a-z0-9.-]+\.int\.albandrieu\.com)`\)")


def declared_routes() -> dict[str, list[str]]:
    routes: dict[str, list[str]] = {}
    for file in sorted(APPS.glob("*/compose.yml")):
        for host in HOST_PATTERN.findall(file.read_text(encoding="utf-8")):
            routes.setdefault(host, []).append(str(file.relative_to(ROOT)))
    return routes


def lan_exposures() -> list[dict]:
    entities = json.loads(CATALOG.read_text(encoding="utf-8"))["entities"]
    exposures = []
    for entity in entities:
        state = (entity["metadata"].get("labels") or {}).get("albandrieu.com/operational-state")
        # Un service retiré (ex. pfSense, remplacé par la Freebox) n'appelle aucune route.
        if state == "retired":
            continue
        for exposure in (entity.get("x-nabla") or {}).get("exposure", []):
            exposures.append({"entity": entity["metadata"]["name"], **exposure})
    return exposures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="échoue sur un hostname dupliqué ou un hostname interne du catalogue sans route",
    )
    args = parser.parse_args()
    routes = declared_routes()
    routed_files = {file for files in routes.values() for file in files}
    exposures = lan_exposures()
    collisions = {host: files for host, files in routes.items() if len(files) > 1}
    # Un hostname interne promis par le catalogue doit avoir son routeur Traefik.
    unrouted = sorted(
        {
            host
            for exposure in exposures
            for host in exposure.get("hostnames", [])
            if host.endswith(INTERNAL_SUFFIX) and host not in routes
        }
    )
    candidates = []
    seen: set[tuple[str, str]] = set()
    for exposure in exposures:
        backend = exposure.get("backend", {})
        if exposure.get("visibility") != "lan" or exposure.get("protocol") not in {"HTTP", "HTTPS"}:
            continue
        if exposure["entity"] in NON_UI_ENTITIES:
            continue
        # shortcut: correspondance au niveau du fichier compose, pas du service ; affiner si un compose porte plusieurs services LAN web.
        if exposure["source"].split("#", 1)[0] in routed_files:
            continue
        origin = f"{backend.get('appProtocol', 'http')}://{backend.get('host')}:{backend.get('port')}"
        # Plusieurs expositions (alias DNS) d'une même origine : une seule revue.
        if (exposure["entity"], origin) in seen:
            continue
        seen.add((exposure["entity"], origin))
        candidates.append(
            {
                "entity": exposure["entity"],
                "origin": origin,
                "source": exposure["source"],
                "lan_route_status": "review_required",
            }
        )
    print(
        json.dumps(
            {
                "declared_internal_routes": routes,
                "duplicate_hostnames": collisions,
                "catalog_internal_hostnames_without_route": unrouted,
                "catalog_lan_web_candidates_for_manual_review": candidates,
                "public_dns_mutations": False,
                "note": "Pour chaque hostname manquant : accord du propriétaire du service et vérification du blocage WAN.",
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 1 if args.strict and (collisions or unrouted) else 0


if __name__ == "__main__":
    raise SystemExit(main())
