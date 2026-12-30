"""Préparer des preuves locales CyberBench, sans exporter ni qualifier un benchmark.

Fragment interne Compose, pas un second schéma cyberbench/v1 : FastAPI conserve
la définition du résultat complet. Les destinations réelles restent NOT_RUN.
"""
from __future__ import annotations

import json
import math
import re

METRICS = ("tokensInput", "tokensOutput", "latencySeconds", "costUsd", "ramPeakMiB", "vramPeakMiB")
FORBIDDEN = re.compile(r"prompt|completion|messages|authorization|api[_-]?key|secret|raw[_-]?(?:text|log)|input|output", re.I)


def measure(value):
    """Ne convertir ni absence en zéro, ni booléen/texte en mesure."""
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("MESURE_INVALIDE")
    return value


def project(receipt):
    """Allowlist fermée ; aucune réception ni acceptation déduite de la VRAM."""
    if not isinstance(receipt, dict):
        raise ValueError("RECU_INVALIDE")
    metrics = receipt.get("metrics", {})
    capacity = receipt.get("capacity", {})
    if not isinstance(metrics, dict) or not isinstance(capacity, dict):
        raise ValueError("RECU_INVALIDE")
    return {
        "status": "NOT_RUN",
        "metrics": {name: measure(metrics.get(name)) for name in METRICS},
        "capacity": {"status": "NOT_RUN", "vramGiB": measure(capacity.get("vramGiB"))},
    }


def audit_export(sink, payload, canaries):
    """Refuser marqueurs et champs de contenu sur une capture fournie hors ligne.

    Ce contrôle borné ne remplace pas une recette sur les vraies destinations.
    Aucun contenu refusé n'est inclus dans l'exception.
    """
    if sink not in ("langfuse", "prometheus") or not isinstance(payload, str) or len(payload) > 65536:
        raise ValueError("EXPURGATION_REFUSEE")
    if not isinstance(canaries, (list, tuple)) or any(not isinstance(c, str) or not c for c in canaries):
        raise ValueError("EXPURGATION_REFUSEE")
    if any(canary in payload for canary in canaries):
        raise ValueError("EXPURGATION_REFUSEE")
    if sink == "langfuse":
        try:
            data = json.loads(payload)
        except ValueError:
            raise ValueError("EXPURGATION_REFUSEE") from None

        def inspect(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if FORBIDDEN.search(key):
                        raise ValueError("EXPURGATION_REFUSEE")
                    inspect(child)
            elif isinstance(value, list):
                for child in value:
                    inspect(child)
            elif isinstance(value, str):
                # Pas de texte libre dans cette preuve de métriques.
                raise ValueError("EXPURGATION_REFUSEE")
        inspect(data)
    else:
        # Seules séries synthétiques sans labels : cardinalité bornée, aucun texte.
        for line in payload.splitlines():
            if not re.fullmatch(r"cyberbench_[a-z_]+ (?:[0-9]+(?:\.[0-9]+)?)", line):
                raise ValueError("EXPURGATION_REFUSEE")
    return "TESTED_OFFLINE"
