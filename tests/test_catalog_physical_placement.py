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
