"""Fail-closed tests of the read-only H17 runtime receipt gate."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import tempfile

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/quality/check-h17-runtime-receipts.py"
SPEC = importlib.util.spec_from_file_location("h17_receipts", SCRIPT)
assert SPEC and SPEC.loader
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def fixtures():
    now = datetime.now(timezone.utc)
    entities = [
        {
            "kind": "Component",
            "entityRef": "component:default/sentry-edge",
            "metadata": {"name": "sentry-edge"},
            "spec": {},
        },
        {
            "kind": "Resource",
            "entityRef": "resource:default/postgres",
            "metadata": {"name": "postgres"},
            "spec": {},
        },
    ]
    encoded = json.dumps(
        sorted(entities, key=lambda e: e["entityRef"]),
        sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    revision = "sha256:" + sha256(encoded).hexdigest()
    catalog = {
        "schemaVersion": 2, "model": "backstage",
        "catalogRevision": revision, "entities": entities,
    }
    status = {
        "catalogRevision": revision,
        "checkedAt": now.isoformat(),
        "runtime": {"reachable": True, "stale": False},
        "driftSummary": {"bindingConflicts": 0},
        "services": [
            {
                "id": "sentry-edge", "reconciliation": "in_sync",
                "observed": {"appId": "sentry"},
            }
        ],
    }
    return catalog, status, now


def test_v2_receipts_pass_without_claiming_production_acceptance():
    catalog, status, now = fixtures()
    result = gate.verify(catalog, catalog, catalog, status, now=now)
    assert result["result"] == "CONTRACT_PASS"
    assert result["entityRefs"] == 2
    assert result["runtimeAcceptance"] == "NOT_VERIFIED"


@pytest.mark.parametrize("mutate", [
    lambda c, s: s.update(catalogRevision="sha256:" + "a" * 64),
    lambda c, s: s["services"][0]["observed"].update(appId="other"),
    lambda c, s: s["services"][0].update(reconciliation="binding_conflict"),
    lambda c, s: s["driftSummary"].update(bindingConflicts=1),
    lambda c, s: s["runtime"].update(reachable=False),
    lambda c, s: s.update(checkedAt="2026-01-01T00:00:00Z"),
])
def test_bad_runtime_receipts_are_rejected(mutate):
    catalog, status, now = fixtures()
    mutate(catalog, status)
    with pytest.raises(ValueError):
        gate.verify(catalog, catalog, catalog, status, now=now)


def test_ref_mismatch_or_malformed_v2_never_passes():
    catalog, status, now = fixtures()
    wrong = json.loads(json.dumps(catalog))
    wrong["entities"].pop()
    with pytest.raises(ValueError, match="entityRef"):
        gate.verify(catalog, catalog, wrong, status, now=now)
    wrong = {"version": 1, "services": []}
    with pytest.raises(ValueError, match="Backstage V2"):
        gate.verify(catalog, wrong, catalog, status, now=now)


def test_duplicate_entities_rejected_even_with_matching_revision():
    catalog, status, now = fixtures()
    catalog["entities"].append(catalog["entities"][0])
    with pytest.raises(ValueError, match="duplicate"):
        gate.verify(catalog, catalog, catalog, status, now=now)


def test_private_receipts_require_private_regular_files():
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "status.json"
        path.write_text('{"schemaVersion":2}', encoding="utf-8")
        path.chmod(0o644)
        with pytest.raises(ValueError, match="permissions"):
            gate.read_receipt(path)
        path.chmod(0o600)
        assert gate.read_receipt(path)["schemaVersion"] == 2
        symlink = Path(temporary) / "alias.json"
        symlink.symlink_to(path)
        with pytest.raises(ValueError, match="invalid receipt"):
            gate.read_receipt(symlink)


@pytest.mark.parametrize("mutate, message", [
    (lambda c, s, n: s["runtime"].update(stale=True), "stale"),
    (lambda c, s, n: s["services"][0].update(matchingApps=["sentry", "other"]), "uniquely"),
    (lambda c, s, n: s["services"].append(dict(s["services"][0])), "not unique"),
    (lambda c, s, n: s.update(checkedAt=(n.replace(tzinfo=None)).isoformat()), "invalid|stale"),
    (lambda c, s, n: s.update(checkedAt=(n + gate.timedelta(minutes=10)).isoformat()), "future"),
    (lambda c, s, n: s.update(checkedAt="not-a-date"), "invalid"),
    (lambda c, s, n: s.pop("checkedAt"), "timestamp missing"),
    (lambda c, s, n: s.update(services="nope"), "inventory missing"),
])
def test_runtime_receipt_edge_cases_fail_closed(mutate, message):
    catalog, status, now = fixtures()
    mutate(catalog, status, now)
    with pytest.raises(ValueError, match=message):
        gate.verify(catalog, catalog, catalog, status, now=now)


def test_source_digest_tampering_and_missing_sentry_edge_are_rejected():
    catalog, status, now = fixtures()
    tampered = json.loads(json.dumps(catalog))
    tampered["entities"][1]["metadata"]["name"] = "changed"
    with pytest.raises(ValueError, match="digest mismatch"):
        gate.verify(tampered, tampered, tampered, status, now=now)
    with pytest.raises(ValueError, match="timezone-aware"):
        gate.verify(catalog, catalog, catalog, status, now=now.replace(tzinfo=None))


def test_cli_prints_only_a_generic_failure_and_never_leaks_details(tmp_path, capsys, monkeypatch):
    catalog, status, _ = fixtures()
    files = {}
    for name, payload in (("compose", catalog), ("fastapi", catalog), ("site", catalog), ("status", status)):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        path.chmod(0o600)
        files[name] = path
    argv = ["gate", "--compose", str(files["compose"]), "--fastapi", str(files["fastapi"]),
            "--site", str(files["site"]), "--status", str(files["status"])]
    monkeypatch.setattr("sys.argv", argv)
    assert gate.main() == 0
    assert json.loads(capsys.readouterr().out)["result"] == "CONTRACT_PASS"
    files["status"].chmod(0o644)
    assert gate.main() == 2
    out = capsys.readouterr().out
    assert json.loads(out) == {"result": "CONTRACT_FAIL", "runtimeAcceptance": "NOT_VERIFIED"}
    assert "permissions" not in out
