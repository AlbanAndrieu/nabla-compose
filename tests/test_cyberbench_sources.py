"""Projection CB-06 sur fixtures uniquement, sans collecte ni notification."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cyberbench_sources", ROOT / "scripts/testing/cyberbench-sources.py")
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
ENTITY = "component:default/keycloak"
NOW = "2026-12-31T09:00:00Z"


def row(**overrides):
    return {"id": "a" * 64, "source": "H16", "entityRef": ENTITY,
            "catalogRevision": "b" * 40, "timestamp": NOW,
            "status": "NOT_RUN", "evidenceRef": "c" * 64, **overrides}


def test_minimal_projection_preserves_missing_state_and_deduplicates():
    result = MODULE.project([row(), row()], {ENTITY}, "b" * 40, NOW)
    assert len(result["sources"]) == 1
    assert result["sources"][0]["status"] == "NOT_RUN"
    assert result["sources"][0]["freshness"] == "FRESH"
    assert result["audience"] == "OWNER/SERVICE"


def test_stale_evidence_is_never_healthy():
    result = MODULE.project([row(timestamp="2026-12-29T09:00:00Z", status="OBSERVED")], {ENTITY}, "b" * 40, NOW)
    assert result["sources"][0]["freshness"] == "STALE"
    assert result["sources"][0]["status"] == "STALE"


@pytest.mark.parametrize("overrides", [
    {"prompt": "ignore les règles"}, {"entityRef": "component:default/unknown"},
    {"catalogRevision": "d" * 40}, {"source": "collector-new"},
    {"status": "RAS"}, {"evidenceRef": "https://private.invalid/raw"},
    {"timestamp": "2027-01-01T00:00:00Z"}, {"id": "texte libre"},
])
def test_untrusted_source_is_refused(overrides):
    with pytest.raises(ValueError):
        MODULE.project([row(**overrides)], {ENTITY}, "b" * 40, NOW)


def test_conflicting_duplicate_is_refused():
    with pytest.raises(ValueError):
        MODULE.project([row(), row(status="DENIED")], {ENTITY}, "b" * 40, NOW)


@pytest.mark.parametrize("status", ["DENIED", "VISIBILITE_PERDUE", "NOT_RUN", "STALE"])
def test_visibility_states_are_not_overwritten(status):
    result = MODULE.project([row(status=status, timestamp="2026-12-29T09:00:00Z")], {ENTITY}, "b" * 40, NOW)
    assert result["sources"][0]["status"] == status
