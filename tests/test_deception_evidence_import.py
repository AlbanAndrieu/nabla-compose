"""Contract of the Deception Lab evidence export (H04 HP-06/HP-07): synthetic fixtures, no network."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import pytest
from tests.compose_files import tracked_compose_files

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("deception_import", ROOT / "scripts/security/import-deception-evidence.py")
importer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(importer)

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
RUN = "lab-20261224T100000Z-0123abcd"
REVISION = json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))["catalogRevision"]
EVIDENCE = {
    "schemaVersion": 1,
    "scope": "synthetic-lab",
    "runId": RUN,
    "entityRef": "component:default/alloy",
    "catalogRevision": REVISION,
    "producer": {"repository": "ansible-workstation", "revision": "a" * 40, "sourceSha256": "b" * 64},
    "startedAt": "2026-12-24T10:00:00Z",
    "stoppedAt": "2026-12-24T10:30:00Z",
    "controls": {"cleanWitness": "passed", "networkIsolation": "passed", "snapshotRestored": "passed"},
    "sensors": [{"name": "suricata", "records": 40, "dropped": 0}],
    "events": [
        {"sensor": "suricata", "action": "lure-request", "verdict": "observed", "firstSeen": "2026-12-24T10:05:00Z", "count": 2},
        {
            "sensor": "suricata",
            "action": "marker-transfer",
            "verdict": "simulated-delivery",
            "firstSeen": "2026-12-24T10:06:00Z",
            "count": 1,
            "technique": "T1048.003",
        },
    ],
}


def changed(path: str, value: object) -> dict:
    evidence = copy.deepcopy(EVIDENCE)
    *parents, last = [int(k) if k.isdigit() else k for k in path.split(".")]
    node = evidence
    for key in parents:
        node = node[key]
    if value is None and isinstance(node, dict) and last != "dropped":
        del node[last]
    else:
        node[last] = value
    return evidence


@pytest.fixture
def run(tmp_path, capsys):
    store = tmp_path / "store"
    store.mkdir(mode=0o700)

    def call(content: object, *, mode: str = "--import", private: bool = True) -> tuple[int, str]:
        source = tmp_path / "evidence.json"
        source.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        source.chmod(0o600 if private else 0o644)
        arguments = [mode, str(source)] + (["--store", str(store)] if mode == "--import" else [])
        code = importer.main(arguments, NOW)
        output = capsys.readouterr()
        return code, (output.out + output.err).strip()

    call.store = store
    return call


def test_import_is_private_atomic_and_idempotent(run) -> None:
    assert run(EVIDENCE, mode="--check") == (0, f"VALID: {RUN} status=QUALIFIED events=2")
    assert list(run.store.iterdir()) == []
    assert run(EVIDENCE) == (0, f"IMPORTED: {RUN} status=QUALIFIED events=2")
    [stored] = run.store.iterdir()
    assert stored.stat().st_mode & 0o777 == 0o600
    receipt = json.loads(stored.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator({**importer.SCHEMA, "$ref": "#/$defs/receipt"}).validate(receipt)
    before = stored.read_bytes()
    assert run(json.dumps(EVIDENCE, indent=4))[1].startswith("REPLAYED")
    assert run(changed("events.0.count", 3)) == (2, "REFUSED: RUN_ID_CONFLICT")
    assert stored.read_bytes() == before and len(list(run.store.iterdir())) == 1


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("controls.cleanWitness", "failed"),
        ("controls.networkIsolation", "not_run"),
        ("sensors.0.dropped", 3),
        ("sensors.0.dropped", None),  # unknown is not zero
    ],
)
def test_an_unproven_run_is_never_qualified(run, path, value) -> None:
    code, output = run(changed(path, value))
    assert code == 0 and "status=UNQUALIFIED" in output


def test_a_silent_sensor_proves_nothing(run) -> None:
    evidence = changed("events", [])
    evidence["sensors"][0]["records"] = 0
    assert "status=UNQUALIFIED" in run(evidence)[1]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("payload", "PRIVATE-VALUE"),
        ("runId", RUN + "\n"),
        ("runId", "../" + RUN),
        ("events.0.src_ip", "PRIVATE-VALUE"),
        ("events.0.action", "PRIVATE-VALUE"),
        ("events.0.sensor", "artexpot"),
        ("producer.revision", None),
        ("producer", None),
        ("catalogRevision", None),
        ("stoppedAt", None),
        ("scope", "production"),
        ("schemaVersion", 2),
        ("events.0.count", 0),
        ("events.0.count", True),
        ("events", [EVIDENCE["events"][0]] * 201),
    ],
)
def test_raw_or_unproven_content_is_refused(run, path, value) -> None:
    assert run(changed(path, value)) == (2, "REFUSED: INVALID_CONTRACT")
    assert list(run.store.iterdir()) == []


@pytest.mark.parametrize(
    ("path", "value", "code"),
    [
        ("catalogRevision", "sha256:" + "0" * 64, "CATALOG_REVISION_MISMATCH"),
        ("entityRef", "component:default/not-in-the-catalogue", "UNKNOWN_ENTITY"),
        ("stoppedAt", "2026-12-24T13:00:00Z", "INVALID_TIME"),
        ("stoppedAt", "2026-13-24T13:00:00Z", "INVALID_TIME"),
        ("startedAt", "2026-12-20T10:00:00Z", "INVALID_TIME"),
        ("events.0.firstSeen", "2026-12-24T09:00:00Z", "INVALID_TIME"),
        ("events.0.sensor", "auditd", "UNDECLARED_SENSOR"),
        ("events.1", EVIDENCE["events"][0], "DUPLICATE_EVENT"),
        ("sensors", EVIDENCE["sensors"] * 2, "DUPLICATE_SENSOR"),
        ("events.0.count", 41, "COUNT_MISMATCH"),
    ],
)
def test_inconsistent_evidence_is_refused(run, path, value, code) -> None:
    assert run(changed(path, value)) == (2, f"REFUSED: {code}")


def test_unsafe_files_are_refused(run, tmp_path, capsys) -> None:
    assert run(EVIDENCE, private=False)[1] == "REFUSED: NOT_PRIVATE"
    assert run('{"schemaVersion": 1, "schemaVersion": 1}')[1] == "REFUSED: INVALID_CONTRACT"
    assert run("[" * 60000)[1] == "REFUSED: INVALID_CONTRACT"
    assert run(" " * (importer.MAX_BYTES + 1))[1] == "REFUSED: TOO_LARGE"
    link = tmp_path / "link.json"
    link.symlink_to(tmp_path / "evidence.json")
    assert importer.main(["--check", str(link)], NOW) == 2
    assert capsys.readouterr().err.strip() == "REFUSED: UNREADABLE"
    run.store.chmod(0o755)
    assert run(EVIDENCE)[1] == "REFUSED: STORE_NOT_PRIVATE"


def test_the_contract_only_names_allowlisted_components() -> None:
    lab = (ROOT / "docs/security/deception-lab.md").read_text(encoding="utf-8")
    section = lab.split("### Allowlist de composants inertes", 1)[1].split("\n### ", 1)[0]
    documented = set(re.findall(r"^\| `([a-z-]+)` \|", section, re.M))
    assert documented == set(importer.SCHEMA["$defs"]["sensorName"]["enum"])
    for compose in tracked_compose_files():
        assert "artexpot" not in compose.read_text(encoding="utf-8").lower()


def test_every_object_is_closed() -> None:
    def objects(node: object):
        if isinstance(node, dict):
            if node.get("type") == "object":
                yield node
            for value in node.values():
                yield from objects(value)

    found = list(objects(importer.SCHEMA))
    assert len(found) == 6 and all(item["additionalProperties"] is False for item in found)
