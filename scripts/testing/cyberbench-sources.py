#!/usr/bin/env python3
"""Projection fermée CB-06 depuis fixtures normalisées, sans client réseau."""

import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import re

FIELDS = {"id", "source", "entityRef", "catalogRevision", "timestamp", "status", "evidenceRef"}
STATUSES = {"OBSERVED", "NOT_RUN", "STALE", "DENIED", "VISIBILITE_PERDUE", "ERROR"}


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        raise ValueError("Horodatage UTC requis")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("Horodatage UTC invalide") from None


def project(rows, entities, revision, now):
    current = utc(now)
    if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", revision):
        raise ValueError("Révision de catalogue requise")
    if not entities or any(not isinstance(e, str) or not re.fullmatch(r"[a-z]+:[a-z0-9_-]+/[a-z0-9_.-]+", e) for e in entities):
        raise ValueError("Allowlist V2 explicite requise")
    if not isinstance(rows, list) or len(rows) > 1000:
        raise ValueError("Lot borné requis")
    seen = {}
    result = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError("Champs hors allowlist : aucun texte libre")
        if row["source"] not in {"H13", "H05", "H17", "H16"} or row["status"] not in STATUSES:
            raise ValueError("Source ou statut non autorisé")
        if row["entityRef"] not in entities or row["catalogRevision"] != revision:
            raise ValueError("Identité V2 non rapprochée")
        if any(not isinstance(row[k], str) or not re.fullmatch(r"[a-f0-9]{64}", row[k]) for k in ("id", "evidenceRef")):
            raise ValueError("Identifiants de preuve opaques requis")
        age = current - utc(row["timestamp"])
        if age < timedelta(0):
            raise ValueError("Preuve future refusée")
        # Déduplication par source, ID et fenêtre UTC de 24 h, sans choisir
        # arbitrairement entre deux états contradictoires du même événement.
        identity = (row["source"], row["id"], row["timestamp"][:10])
        if identity in seen:
            if seen[identity] != row:
                raise ValueError("Preuves contradictoires dans la même fenêtre")
            continue
        seen[identity] = dict(row)
        projected = dict(row)
        stale = age > timedelta(hours=24)
        projected["freshness"] = "STALE" if stale else "FRESH"
        if stale and row["status"] == "OBSERVED":
            projected["status"] = "STALE"
        result.append(projected)
    return {"schemaVersion": "cyberbench-sources/v1", "audience": "OWNER/SERVICE",
            "catalogRevision": revision, "sources": result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.fixture.read_text(encoding="utf-8"))
        result = project(data["sources"], set(data["allowedEntities"]), data["catalogRevision"], data["now"])
    except (ValueError, TypeError, KeyError, OSError):
        print("REFUS : fixture non conforme ; aucun contenu source publié")
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
