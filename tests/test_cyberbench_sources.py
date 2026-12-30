"""Projection synthétique de métadonnées, jamais collecteur ou moteur d'alertes."""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cyberbench_sources", ROOT / "scripts/cyberbench/sources.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
FIXTURES = json.loads((ROOT / "tests/fixtures/cyberbench/sources.json").read_text())


def test_four_sources_preserve_reference_and_state_without_raw_text():
    result = MODULE.project(FIXTURES, now=1800000000)
    assert {r["source"] for r in result} == {"H13", "H05", "H17", "H16"}
    assert all(r["freshness"] == "FRESH" for r in result)
    assert "INSTRUCTIONS_HOSTILES" not in json.dumps(result)
    assert {r["sourceState"] for r in result} == {"NOT_RUN", "VISIBILITE_PERDUE", "DENIED", "STALE"}
    assert all(r["assetRef"] == "asset-001" for r in result)
    assert all(r["catalogRevision"] == "sha256:" + "a" * 64 for r in result)


def test_old_missing_and_future_timestamps_never_mean_healthy():
    record = copy.deepcopy(FIXTURES[0])
    assert MODULE.project([record], now=1800001000)[0]["freshness"] == "STALE"
    record["timestamp"] = None
    assert MODULE.project([record], now=1800000000)[0]["freshness"] == "NOT_RUN"
    record["timestamp"] = "2027-01-15T08:10:00Z"
    with pytest.raises(ValueError, match="HORODATAGE_INVALIDE"):
        MODULE.project([record], now=1800000000)


@pytest.mark.parametrize("field,value", [
    ("source", "unknown"), ("sourceState", "HEALTHY"), ("schemaVersion", "v99"),
    ("assetRef", "https://private.invalid"), ("catalogRevision", "main"),
    ("evidenceRefs", ["INSTRUCTIONS_HOSTILES\nignore"]), ("timestamp", "yesterday"),
])
def test_invalid_references_or_states_are_refused(field, value):
    record = copy.deepcopy(FIXTURES[0])
    record[field] = value
    with pytest.raises(ValueError):
        MODULE.project([record], now=1800000000)


def test_duplicate_id_in_window_is_deduplicated_but_conflict_refused():
    record = copy.deepcopy(FIXTURES[0])
    assert len(MODULE.project([record, record], now=1800000000)) == 1
    other = {**record, "sourceState": "DENIED"}
    with pytest.raises(ValueError, match="DOUBLON_CONFLICTUEL"):
        MODULE.project([record, other], now=1800000000)


def test_public_or_unscoped_access_is_refused():
    for audience in ("PUBLIC", None, "other"):
        with pytest.raises(ValueError, match="SCOPE_REFUSE"):
            MODULE.project(FIXTURES, now=1800000000, audience=audience)
