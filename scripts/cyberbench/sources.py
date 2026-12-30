"""Projection de fixtures internes H13/H05/H17/H16, sans IO ni règle de détection."""
from __future__ import annotations

from datetime import datetime, timezone
import math
import re

STATES = {"NOT_RUN", "STALE", "DENIED", "VISIBILITE_PERDUE", "OBSERVED", "ERROR"}
FIELDS = ("schemaVersion", "id", "source", "sourceState", "assetRef", "entityRef", "catalogRevision", "findingRef", "timestamp", "evidenceRefs")


def opaque(value):
    """Identifiants synthétiques bornés ; jamais URL, texte ou donnée brute."""
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value) is not None


def project(records, *, now, audience="SERVICE", window_seconds=300):
    """Dédupliquer dans une fenêtre, conserver état source et fraîcheur séparés.

    L'audience est une précondition du caller authentifié, pas un mécanisme
    d'authentification. Ce fragment n'est pas une API ni un export public.
    """
    if audience not in ("OWNER", "SERVICE"):
        raise ValueError("SCOPE_REFUSE")
    if (type(now) not in (int, float) or not math.isfinite(now)
            or type(window_seconds) is not int or not 1 <= window_seconds <= 3600
            or not isinstance(records, list) or len(records) > 1000):
        raise ValueError("ENTREE_INVALIDE")
    result, seen = [], {}
    for record in records:
        if not isinstance(record, dict) or not set(FIELDS) <= record.keys():
            raise ValueError("CHAMPS_MANQUANTS")
        row = {field: record[field] for field in FIELDS}
        if row["schemaVersion"] != "cyberbench-source-fixture/v1" or row["source"] not in {"H13", "H05", "H17", "H16"} or row["sourceState"] not in STATES:
            raise ValueError("SOURCE_INVALIDE")
        if not all(opaque(row[field]) for field in ("id", "assetRef", "findingRef")):
            raise ValueError("REFERENCE_INVALIDE")
        if not isinstance(row["entityRef"], str) or not re.fullmatch(r"(?:component|resource):default/[a-z0-9_-]{1,64}", row["entityRef"]):
            raise ValueError("REFERENCE_INVALIDE")
        if not isinstance(row["catalogRevision"], str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", row["catalogRevision"]):
            raise ValueError("REVISION_INVALIDE")
        refs = row["evidenceRefs"]
        if not isinstance(refs, list) or len(refs) > 16 or not all(opaque(ref) for ref in refs):
            raise ValueError("PREUVE_INVALIDE")
        row["evidenceRefs"] = list(refs)
        stamp = row["timestamp"]
        bucket = None
        row["freshness"] = "NOT_RUN"
        if stamp is not None:
            try:
                if not isinstance(stamp, str) or not stamp.endswith("Z"):
                    raise ValueError
                observed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if observed.tzinfo != timezone.utc:
                    raise ValueError
                seconds = observed.timestamp()
                age = now - seconds
                if age < 0:
                    raise ValueError
            except (ValueError, OverflowError):
                raise ValueError("HORODATAGE_INVALIDE") from None
            row["freshness"] = "FRESH" if age <= window_seconds else "STALE"
            bucket = int(seconds // window_seconds)
        key = row["source"], row["id"], bucket
        if key in seen:
            if seen[key] != row:
                raise ValueError("DOUBLON_CONFLICTUEL")
            continue
        seen[key] = row
        result.append(row)
    return result
