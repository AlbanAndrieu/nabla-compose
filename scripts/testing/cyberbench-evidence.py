#!/usr/bin/env python3
"""Préparer les preuves CB-02 locales ; aucun client Langfuse/Prometheus."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re

# Sous-ensemble Measurements de FastAPI cyberbench/v1 : la matrice actuelle
# n'acquiert aucune de ces mesures. Ce document Compose n'est pas un résultat.
MEASUREMENTS = (
    "latencyP50Seconds", "latencyP95Seconds", "coldTokensPerSecond",
    "warmTokensPerSecond", "inputTokens", "outputTokens", "billedCostUsd",
    "peakRamBytes", "peakVramBytes", "oomCount", "http429Count", "http503Count",
)
STATUSES = {"NOT_RUN", "BLOCKED", "ERROR", "INCOMPLETE"}


def project(payload, capacity):
    if not isinstance(payload, dict) or set(payload) - {"status", "measurements"}:
        raise ValueError("Champs hors contrat de preuve")
    if payload.get("status") not in STATUSES:
        raise ValueError("Aucune réussite runtime déduite des fixtures")
    metrics = payload.get("measurements", {})
    if not isinstance(metrics, dict) or set(metrics) - set(MEASUREMENTS) or any(v is not None for v in metrics.values()):
        raise ValueError("Mesures non acquises : null requis par le contrat FastAPI")
    if capacity is not None:
        if not isinstance(capacity, dict) or set(capacity) != {"source", "gitSha", "observedAt", "status"}:
            raise ValueError("Reçu de capacité non minimal")
        if capacity["source"] != "workstation" or capacity["status"] not in STATUSES:
            raise ValueError("Réception de capacité non attestée")
        if not isinstance(capacity["gitSha"], str) or not re.fullmatch(r"[a-f0-9]{40}", capacity["gitSha"]):
            raise ValueError("Révision du reçu invalide")
        stamp = capacity["observedAt"]
        if not isinstance(stamp, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", stamp):
            raise ValueError("Horodatage UTC du reçu invalide")
        try:
            datetime.fromisoformat(stamp)
        except ValueError:
            raise ValueError("Horodatage UTC du reçu invalide") from None
    return {"schemaVersion": "cyberbench-infrastructure-evidence/v1",
            "status": payload["status"], "measurements": {k: None for k in MEASUREMENTS},
            "capacityReceipt": dict(capacity) if capacity is not None else None}


def check_exports(exports, markers):
    if not isinstance(exports, dict) or not exports or set(exports) - {"langfuse", "prometheus"}:
        raise ValueError("Exports inconnus")
    if not markers or any(not isinstance(marker, str) or not marker for marker in markers):
        raise ValueError("Marqueurs de fixture requis")
    for channel, text in exports.items():
        if not isinstance(text, str):
            raise ValueError("Export textuel requis")
        if any(marker in text for marker in markers):
            # Ne jamais recopier le contenu ni le marqueur dans le diagnostic.
            raise ValueError(f"Fuite de marqueur : {channel}; arrêt du lot requis")
    return "TESTED"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args(argv)
    try:
        fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
        check_exports(fixture["exports"], fixture["markers"])
        result = project(fixture["payload"], fixture.get("capacity"))
    except (ValueError, KeyError, TypeError, OSError):
        print("REFUS : preuve ou export non conforme ; contenu expurgé")
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
