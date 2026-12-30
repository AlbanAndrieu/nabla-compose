"""Preuves CyberBench minimisées, nullables et sans transport réseau."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cyberbench_evidence", ROOT / "scripts/cyberbench/evidence.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_missing_metrics_are_null_not_zero_or_success():
    result = MODULE.project({})
    assert result["status"] == "NOT_RUN"
    assert all(value is None for value in result["metrics"].values())
    assert result["capacity"] == {"status": "NOT_RUN", "vramGiB": None}


def test_free_text_and_identifiers_never_leave_projection():
    result = MODULE.project({"prompt": "CANARY_PRIVATE", "host": "private.invalid", "metrics": {"tokensInput": 0, "costUsd": None, "prompt": "CANARY_PRIVATE"}})
    assert result["metrics"]["tokensInput"] == 0
    assert "CANARY_PRIVATE" not in json.dumps(result)
    assert "private.invalid" not in json.dumps(result)
    assert "prompt" not in json.dumps(result)


@pytest.mark.parametrize("value", [-1, True, "10", float("nan"), float("inf"), {"secret": "x"}])
def test_invalid_metrics_are_refused(value):
    with pytest.raises(ValueError, match="MESURE_INVALIDE"):
        MODULE.project({"metrics": {"costUsd": value}})


def test_capacity_does_not_infer_acceptance_from_vram():
    result = MODULE.project({"capacity": {"status": "COMPLETE", "vramGiB": 6}})
    assert result["capacity"]["status"] == "NOT_RUN"
    assert result["status"] == "NOT_RUN"


@pytest.mark.parametrize("sink", ["langfuse", "prometheus"])
def test_raw_trace_or_canary_stops_the_lot(sink):
    with pytest.raises(ValueError, match="EXPURGATION_REFUSEE"):
        MODULE.audit_export(sink, '{"prompt":"CANARY_PRIVATE"}', ["CANARY_PRIVATE"])
    with pytest.raises(ValueError, match="EXPURGATION_REFUSEE"):
        MODULE.audit_export(sink, '{"metadata":{"authorization":"opaque"}}', [])
    with pytest.raises(ValueError, match="EXPURGATION_REFUSEE"):
        MODULE.audit_export(sink, 'sample{prompt="hidden"} 1', [])


def test_safe_export_checks_do_not_certify_real_destinations():
    assert MODULE.audit_export("langfuse", '{"costUsd":null}', []) == "TESTED_OFFLINE"
    assert MODULE.audit_export("prometheus", 'cyberbench_runs_total 0\n', []) == "TESTED_OFFLINE"
