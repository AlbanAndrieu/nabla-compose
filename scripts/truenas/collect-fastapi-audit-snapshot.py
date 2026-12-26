#!/usr/bin/env python3
"""Écrit l'instantané expurgé que l'audit quotidien FastAPI lit sur le LAN.

L'audit externe ne voit TrueNAS qu'à travers un navigateur, et chaque lecture
de 172.17.0.24:8091 demande une approbation. Ce script tourne en root sur
TrueNAS (cron 09:20, avant l'audit de 09:57), lit en lecture seule
l'observateur FastAPI, Gatus et Prometheus, puis écrit un agrégat fermé
(contrat `nabla-fastapi-audit-snapshot/v1`) que fastapi-sample sert sur
`GET /api/audit/snapshot` aux seules lectures LAN directes.

L'agrégat ne contient que des verdicts, des compteurs et des identifiants :
jamais d'URL, de corps de réponse ni de secret. La clé de diagnostic n'est lue
que par `read-sample-observer.sh`, qui la passe à curl par un descripteur.

Sans option : affiche l'agrégat. `--write` : l'écrit de façon atomique.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any
from urllib.request import urlopen

SCHEMA = "nabla-fastapi-audit-snapshot/v1"
CHECKOUT = Path(__file__).resolve().parents[2]
if str(CHECKOUT) not in sys.path:
    sys.path.insert(0, str(CHECKOUT))
from scripts.lib.gatus_observations import interpret_monitor_result, probe_verdict  # noqa: E402

DEFAULT_OUTPUT = Path("/mnt/cpool/nabla-ops/reports/fastapi-audit/fastapi-audit-snapshot.json")
SAMPLE_URL = os.environ.get("SAMPLE_URL", "http://172.17.0.24:8091")
GATUS_URL = os.environ.get("GATUS_URL", "http://172.17.0.24:8085")
PROMETHEUS_URL = os.environ.get("PROMETHEUS_URL", "http://172.17.0.24:9090")
IDENTIFIER = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
SHA = re.compile(r"^[0-9a-f]{40}$")
MAX_IDS = 40
INVENTORY = CHECKOUT / "catalog/generated/operator-inventory.json"
# H05 (20/12) : une cible d'un composant que le catalogue V2 déclare `planned` ou `disabled`
# (décisions du propriétaire déjà versionnées) est arrêtée volontairement, pas en panne.
EXPECTED_DOWN = frozenset({"planned", "disabled"})

Fetch = Callable[[str], Any]


def http_json(url: str) -> Any:
    """GET sans authentification ; seules des URL LAN figées arrivent ici."""
    with urlopen(url, timeout=20) as response:  # nosec B310  # noqa: S310 - URL interne constante
        return json.load(response)


def keyed_json(path: str) -> Any:
    """GET authentifié via le lecteur existant : la clé ne passe jamais par ce processus."""
    script = CHECKOUT / "scripts/truenas/read-sample-observer.sh"
    output = subprocess.run(  # noqa: S603 - argv fixe, chemin du dépôt
        ["bash", str(script), path], capture_output=True, text=True, timeout=60, check=True
    ).stdout
    return json.loads(output)


def ids(values: list[object]) -> list[str]:
    return sorted({v for v in values if isinstance(v, str) and IDENTIFIER.fullmatch(v)})[:MAX_IDS]


def ident(value: object) -> str | None:
    return value if isinstance(value, str) and IDENTIFIER.fullmatch(value) else None


def timed(check_id: str, probe: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Une sonde en échec de transport devient NOT_RUN, jamais un FAIL du service."""
    started = time.monotonic()
    try:
        check = {"id": check_id, **probe()}
    except Exception as exc:  # noqa: BLE001 - toute panne de lecture est une preuve absente
        check = {"id": check_id, "verdict": "NOT_RUN", "reason": type(exc).__name__}
    check["duration_s"] = round(time.monotonic() - started, 3)
    return check


def check_livez(fetch: Fetch) -> dict[str, Any]:
    body = fetch(f"{SAMPLE_URL}/livez")
    details = {"state": ident(body.get("status")), "version": ident(body.get("version"))}
    verdict = "PASS" if body.get("status") == "alive" else "FAIL"
    return {"verdict": verdict, "details": {k: v for k, v in details.items() if v}}


def check_version(fetch: Fetch) -> dict[str, Any]:
    body = fetch(f"{SAMPLE_URL}/v2/version")
    revision = body.get("build_revision")
    details = {"state": ident(body.get("release_version"))}
    if isinstance(revision, str) and SHA.fullmatch(revision):
        details["build_revision"] = revision
    # Sans révision immuable, la version seule ne prouve pas le SHA déployé.
    verdict = "PASS" if "build_revision" in details else "UNVERIFIED"
    return {"verdict": verdict, "details": {k: v for k, v in details.items() if v}}


def check_health_board(fetch_keyed: Fetch) -> dict[str, Any]:
    board = fetch_keyed("/api/health-board")
    services = (board.get("homelab") or {}).get("services") or []
    states = [row.get("state") for row in services if isinstance(row, dict)]
    failing = ids([row.get("id") for row in services if isinstance(row, dict) and row.get("state") == "fail"])
    details = {
        "state": ident(board.get("state")),
        "up": states.count("ok"),
        "down": states.count("fail"),
        "unverified": sum(1 for s in states if s not in ("ok", "fail", "scheduled")),
        "failing_components": failing,
    }
    if board.get("state") != "fresh":
        verdict = "UNVERIFIED"
        details.update(up=0, down=0, unverified=len(states), failing_components=[])
    else:
        verdict = "FAIL" if details["down"] else "UNVERIFIED" if not states or details["unverified"] else "PASS"
    return {"verdict": verdict, "details": details}


def check_gatus(fetch: Fetch, now: datetime | None = None) -> dict[str, Any]:
    endpoints = fetch(f"{GATUS_URL}/api/v1/endpoints/statuses?page=1&pageSize=500")
    observed_at = now or datetime.now(UTC)
    # Réutiliser la fraîcheur (180 s) et les refus du contrat Gatus existant.
    last = [(e.get("key"), probe_verdict(*interpret_monitor_result(e.get("results"), observed_at))) for e in endpoints]
    details = {
        "up": sum(1 for _, verdict in last if verdict == "PASS"),
        "down": sum(1 for _, verdict in last if verdict == "FAIL"),
        "unverified": sum(1 for _, verdict in last if verdict not in ("PASS", "FAIL")),
        "failing_components": ids([key for key, verdict in last if verdict == "FAIL"]),
    }
    verdict = "FAIL" if details["down"] else "UNVERIFIED" if not last or details["unverified"] else "PASS"
    return {"verdict": verdict, "details": details}


def catalog_status() -> dict[str, str]:
    """Statut déclaré de chaque composant (`active` par défaut) ; vide si l'inventaire est illisible."""
    try:
        services = json.loads(INVENTORY.read_text(encoding="utf-8"))["services"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return {r["id"]: str(r.get("status") or "active") for r in services if isinstance(r, dict) and isinstance(r.get("id"), str)}


def component_of(job: object, catalog: dict[str, str]) -> str | None:
    """Composant du catalogue d'un job Prometheus : `exportarr_sonarr` → `sonarr-exporter`, etc."""
    if not isinstance(job, str):
        return None
    name = job.replace("_", "-")
    # La cible exportarr est l'exporteur de l'App, pas l'App elle-même.
    order = (f"{name[10:]}-exporter", name[10:]) if name.startswith("exportarr-") else (name, f"{name}-exporter")
    return next((c for c in order if c in catalog), None)


def check_prometheus(fetch: Fetch, catalog: dict[str, str] | None = None) -> dict[str, Any]:
    catalog = catalog_status() if catalog is None else catalog
    body = fetch(f"{PROMETHEUS_URL}/api/v1/query?query=up")
    series = body["data"]["result"]
    down = [s["metric"].get("job") for s in series if s["value"][1] != "1"]
    expected = [job for job in down if catalog.get(component_of(job, catalog) or "") in EXPECTED_DOWN]
    failing = [job for job in down if job not in expected]
    details = {
        "up": sum(1 for s in series if s["value"][1] == "1"),
        "down": len(failing),
        "expected_down": len(expected),
        "failing_components": ids(failing),
        "expected_components": ids(expected),
    }
    return {"verdict": "FAIL" if failing else "PASS" if series else "UNVERIFIED", "details": details}


def checkout_sha() -> str | None:
    try:
        sha = subprocess.run(  # noqa: S603, S607 - git du dépôt, lecture seule
            ["git", "-C", str(CHECKOUT), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return sha if SHA.fullmatch(sha) else None


def build_snapshot(fetch: Fetch = http_json, fetch_keyed: Fetch = keyed_json,
                   now: datetime | None = None, sha: str | None = None,
                   catalog: dict[str, str] | None = None) -> dict[str, Any]:
    checks = [
        timed("fastapi_livez", lambda: check_livez(fetch)),
        timed("fastapi_version", lambda: check_version(fetch)),
        timed("health_board", lambda: check_health_board(fetch_keyed)),
        timed("gatus", lambda: check_gatus(fetch, now=now)),
        timed("prometheus_targets", lambda: check_prometheus(fetch, catalog)),
    ]
    counts: dict[str, int] = {}
    for check in checks:
        counts[check["verdict"]] = counts.get(check["verdict"], 0) + 1
    if counts.get("FAIL"):
        overall = "FAIL"
    elif set(counts) == {"PASS"}:
        overall = "PASS"
    else:
        overall = "INCOMPLETE"
    return {
        "schema": SCHEMA,
        "read_only": True,
        "generated_at": (now or datetime.now(UTC)).isoformat().replace("+00:00", "Z"),
        "checkout_sha": sha,
        "overall": overall,
        "verdict_counts": counts,
        "checks": checks,
    }


def write_atomic(path: Path, snapshot: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.chmod(0o644)  # lu par le conteneur fastapi-sample en montage ro
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="écrire l'agrégat au lieu de l'afficher")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    snapshot = build_snapshot(sha=checkout_sha())
    if args.write:
        write_atomic(args.output, snapshot)
        print(f"audit snapshot: overall={snapshot['overall']} counts={snapshot['verdict_counts']} -> {args.output}")
    else:
        json.dump(snapshot, sys.stdout, indent=2, sort_keys=True)
        print()
    # Un service en panne est une donnée de l'agrégat, pas un échec du cron.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
