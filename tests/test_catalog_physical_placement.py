"""A declared placement is not a live runtime receipt or a generic dependency."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/quality/audit-catalog-placement.py"
SPEC = importlib.util.spec_from_file_location("catalog_placement", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


@pytest.fixture
def artifacts() -> tuple[dict, dict, dict]:
    entities = [
        {"entityRef": "resource:default/host", "kind": "Resource"},
        {"entityRef": "resource:default/other-host", "kind": "Resource"},
        {"entityRef": "component:default/app", "kind": "Component"},
        {"entityRef": "component:default/client", "kind": "Component"},
    ]
    revision = MODULE.catalog_revision(entities)
    catalog = {"schemaVersion": 2, "model": "backstage", "catalogRevision": revision, "entities": entities}
    services = [
        {"id": "app", "sourcePath": "apps/app/compose.yml", "composeService": "app"},
        {"id": "client", "sourcePath": "apps/client/compose.yml", "composeService": "client"},
    ]
    crosswalk = {
        "model": "backstage-identity-crosswalk", "catalogRevision": revision,
        "mappings": [
            {"sourceType": "compose", "sourceId": f"{s['sourcePath']}#services/{s['composeService']}", "entityRef": f"component:default/{s['id']}"}
            for s in services
        ],
    }
    inventory = {
        "schemaVersion": 2, "model": "backstage-operator-inventory", "catalogRevision": revision,
        "nodes": [{"id": name} for name in ("app", "client", "runtime", "host", "other-host")],
        "services": services,
        "identityBindings": {"app": "component:default/app", "client": "component:default/client"},
        "relations": [
            {"source": "app", "target": "runtime", "type": "hostedBy", "evidence": ["compose binding"]},
            {"source": "runtime", "target": "host", "type": "hostedBy", "evidence": ["host declaration"]},
            {"source": "client", "target": "app", "type": "dependsOn", "evidence": ["dependency"]},
        ],
    }
    return catalog, crosswalk, inventory


def test_only_hosted_by_resolves_transitive_root(artifacts: tuple[dict, dict, dict]) -> None:
    bound, unbound = MODULE.declared_placement(*artifacts, {"host": "resource:default/host"})
    assert bound == {"resource:default/host": {"component:default/app": ["app", "runtime", "host"]}}
    assert unbound == {"resource:default/host": {"runtime": ["runtime", "host"]}}


@pytest.mark.parametrize("defect", ["stale", "cycle", "unknown", "bad_binding", "missing_evidence"])
def test_invalid_placement_fails_closed(artifacts: tuple[dict, dict, dict], defect: str) -> None:
    catalog, crosswalk, inventory = copy.deepcopy(artifacts)
    if defect == "stale":
        inventory["catalogRevision"] = "sha256:stale"
    elif defect == "cycle":
        inventory["relations"].append({"source": "host", "target": "runtime", "type": "hostedBy", "evidence": ["test"]})
    elif defect == "unknown":
        inventory["relations"][0]["target"] = "invented"
    elif defect == "bad_binding":
        inventory["identityBindings"]["app"] = "component:default/client"
    else:
        inventory["relations"][0]["evidence"] = []
    with pytest.raises(ValueError):
        MODULE.declared_placement(catalog, crosswalk, inventory, {"host": "resource:default/host"})


def test_multiple_declared_hosts_are_kept(artifacts: tuple[dict, dict, dict]) -> None:
    artifacts[2]["relations"].append({"source": "runtime", "target": "other-host", "type": "hostedBy", "evidence": ["test"]})
    bound, _ = MODULE.declared_placement(*artifacts, {"host": "resource:default/host", "other-host": "resource:default/other-host"})
    assert bound["resource:default/host"]["component:default/app"][-1] == "host"
    assert bound["resource:default/other-host"]["component:default/app"][-1] == "other-host"


def test_existing_v2_projection_report_is_read_only() -> None:
    inputs = [ROOT / "catalog/generated" / filename for filename in ("entities.json", "identity-map.json", "operator-inventory.json")]
    original = [path.read_bytes() for path in inputs]
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--host", "truenas=resource:default/truenas", "--host", "workstation=resource:default/workstation", "--list"],
        text=True, capture_output=True, check=False, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "placement=DECLARED_ONLY runtime=NOT_RUN" in result.stdout
    assert "component:default/netbox: netbox -> docker -> truenas" in result.stdout
    assert "UNBOUND " in result.stdout
    assert all(path.read_bytes() == before for path, before in zip(inputs, original, strict=True))
    assert json.loads(original[0])["schemaVersion"] == 2


def receipt(catalog, host, now, rows, complete=True):
    return {
        "schema": "nabla-service-resources/v1", "catalog_revision": catalog["catalogRevision"],
        "source_host": host, "observed_at_utc": now.isoformat(),
        "collection": {"docker": "observed"}, "coverage": {"inventory_complete": complete},
        "services": [
            {"entityRef": ref, "host": host, "observed_containers": names,
             "runtime": "running_observed" if names else "not_observed"}
            for ref, names in rows
        ],
    }


def test_native_receipts_show_matches_drift_and_undeclared_without_outage(artifacts):
    from datetime import datetime, timezone

    hosts = {"host": "resource:default/host", "other-host": "resource:default/other-host"}
    placement, _ = MODULE.declared_placement(*artifacts, hosts)
    now = datetime.now(timezone.utc)
    receipts = [
        receipt(artifacts[0], "host", now, [("component:default/app", ["private-a"]), ("component:default/client", [])]),
        receipt(artifacts[0], "other-host", now, [("component:default/app", ["private-b"]), ("component:default/client", ["private-c"])], False),
    ]
    observed, declared, coverage = MODULE.correlate_receipts(artifacts[0], placement, hosts, receipts, now)
    assert observed["component:default/app"] == set(hosts.values())
    assert observed["component:default/client"] == {hosts["other-host"]}
    assert declared == {"component:default/app": {hosts["host"]}}
    assert coverage == {hosts["host"]: True, hosts["other-host"]: False}


@pytest.mark.parametrize("defect", ["stale", "future", "timezone", "revision", "unknown_host", "unverified", "unknown_ref", "wrong_host", "duplicate", "duplicate_host", "not_observed_with_names", "duplicate_container"])
def test_receipt_rejects_untrusted_evidence(artifacts, defect):
    from datetime import datetime, timedelta, timezone

    hosts = {"host": "resource:default/host"}
    placement, _ = MODULE.declared_placement(*artifacts, hosts)
    now = datetime.now(timezone.utc)
    item = receipt(artifacts[0], "host", now, [("component:default/app", ["private-a"])])
    row = item["services"][0]
    if defect == "stale":
        item["observed_at_utc"] = (now - timedelta(minutes=31)).isoformat()
    elif defect == "future":
        item["observed_at_utc"] = (now + timedelta(seconds=1)).isoformat()
    elif defect == "timezone":
        item["observed_at_utc"] = now.replace(tzinfo=None).isoformat()
    elif defect == "revision":
        item["catalog_revision"] = "sha256:wrong"
    elif defect == "unknown_host":
        item["source_host"] = "other"
    elif defect == "unverified":
        item["collection"]["docker"] = "unverified"
    elif defect == "unknown_ref":
        row["entityRef"] = "component:default/unknown"
    elif defect == "wrong_host":
        row["host"] = "other"
    elif defect == "duplicate":
        item["services"].append(copy.deepcopy(row))
    elif defect == "not_observed_with_names":
        row["runtime"] = "not_observed"
    elif defect == "duplicate_container":
        item["services"].append({**row, "entityRef": "component:default/client"})
    with pytest.raises(ValueError):
        MODULE.correlate_receipts(artifacts[0], placement, hosts, [item, item] if defect == "duplicate_host" else [item], now)


def test_receipt_requires_private_regular_file(tmp_path):
    path = tmp_path / "receipt.json"
    path.write_text("{}")
    path.chmod(0o644)
    with pytest.raises(ValueError):
        MODULE.read_private_receipt(path)
    path.chmod(0o600)
    assert MODULE.read_private_receipt(path) == {}
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(OSError):
        MODULE.read_private_receipt(link)


def test_new_assets_have_single_canonical_resource_and_no_fake_hosting():
    catalog = json.loads((ROOT / "catalog/generated/entities.json").read_text())
    refs = {item["entityRef"]: item for item in catalog["entities"]}
    # Seule dépendance admise : R7000 -> Freebox (décision propriétaire du 20/12/2026,
    # qui lève la condition H18 pour ce seul lien) ; aucune autre n'est inventée.
    allowed = {"r7000": ["resource:default/freebox"]}
    for name in ("freebox", "r7000", "flexom", "sonoff-zigbee"):
        item = refs[f"resource:default/{name}"]
        assert item["kind"] == "Resource"
        assert (item["spec"].get("dependsOn") or []) == allowed.get(name, [])
        # Adresses prouvées (20/12/2026) : R7000 = passerelle 172.17.0.1 (route DHCP, OUI Netgear) ;
        # Freebox = 192.168.1.254, saut suivant le R7000 vers l'IP publique (tracepath).
        expected = {"r7000": "172.17.0.1", "freebox": "192.168.1.254"}.get(name)
        assert item["metadata"].get("annotations", {}).get("albandrieu.com/lan-address") == expected


def test_receipt_cli_emits_only_canonical_refs(tmp_path):
    from datetime import datetime, timezone

    catalog = json.loads((ROOT / "catalog/generated/entities.json").read_text())
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(receipt(catalog, "truenas", datetime.now(timezone.utc), [
        ("component:default/netbox", ["private-container-name"]),
    ])))
    path.chmod(0o600)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--host", "truenas=resource:default/truenas",
         "--receipt", str(path), "--list"],
        text=True, capture_output=True, check=False, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "observed_matches=1 observed_different_host=0 observed_without_placement=0" in result.stdout
    assert "RECEIPT MATCH component:default/netbox -> resource:default/truenas" in result.stdout
    assert "private-container-name" not in result.stdout
    assert "private-container-name" not in result.stderr
