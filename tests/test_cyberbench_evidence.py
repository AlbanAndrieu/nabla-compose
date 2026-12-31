"""Preuves synthétiques CB-02 : expurgation fermée, aucune mesure inventée."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cyberbench_evidence", ROOT / "scripts/testing/cyberbench-evidence.py")
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_missing_capacity_preserves_null_measurements():
    result = MODULE.project({"status": "NOT_RUN", "measurements": {}}, None)
    assert result["status"] == "NOT_RUN"
    assert all(v is None for v in result["measurements"].values())
    assert result["capacityReceipt"] is None


@pytest.mark.parametrize("payload", [
    {"status": "NOT_RUN", "prompt": "MARQUEUR_SYNTHETIQUE"},
    {"status": "NOT_RUN", "measurements": {"billedCostUsd": 0}},
    {"status": "COMPLETE"},
    {"status": "NOT_RUN", "api_key": "inerte"},
    {"status": "NOT_RUN", "measurements": {"unknown": None}},
])
def test_free_text_and_fabricated_metrics_are_refused(payload):
    with pytest.raises(ValueError):
        MODULE.project(payload, None)


@pytest.mark.parametrize("channel", ["langfuse", "prometheus"])
def test_marker_never_leaks_in_diagnostic(channel):
    with pytest.raises(ValueError) as error:
        MODULE.check_exports({channel: "prompt=MARQUEUR_SYNTHETIQUE"}, ["MARQUEUR_SYNTHETIQUE"])
    assert "MARQUEUR_SYNTHETIQUE" not in str(error.value)


def test_clean_exports_are_not_runtime_receipts():
    assert MODULE.check_exports({"langfuse": "", "prometheus": "cb_runs 0\n"}, ["MARQUEUR_SYNTHETIQUE"]) == "TESTED"


def test_capacity_receipt_is_minimal_and_bound_to_revision():
    receipt = {"source": "workstation", "gitSha": "a" * 40, "observedAt": "2026-12-31T09:00:00Z", "status": "NOT_RUN"}
    assert MODULE.project({"status": "NOT_RUN"}, receipt)["capacityReceipt"] == receipt
    receipt["rawLog"] = "texte hostile"
    with pytest.raises(ValueError):
        MODULE.project({"status": "NOT_RUN"}, receipt)
