"""Offline contracts for candidate profile previews; never operate TrueNAS."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / "scripts/truenas/plan-app-lifecycle-order.py"
POLICY = ROOT / "config/truenas/operational-profiles.json"
INVENTORY = ROOT / "catalog/generated/operator-inventory.json"


def test_policy_roots_are_v2_bound() -> None:
    policy = json.loads(POLICY.read_text())
    inventory = json.loads(INVENTORY.read_text())
    refs = set(inventory["identityBindings"].values())
    for name, profile in policy["profiles"].items():
        assert set(profile["rootEntityRefs"]) <= refs, name
    assert policy["profiles"]["deception"]["blocked"] is True


def preview(tmp_path: Path, *, scenario: str = "normal", extra: tuple[str, ...] = (), selection: str | None = None):
    nodes = [
        {"id": "sample", "runtime": {"provider": "truenas-app", "appId": "sample"}},
        {"id": "db", "runtime": {"provider": "truenas-app", "appId": "postgres"}},
        {"id": "cache", "runtime": {"provider": "truenas-app", "appId": "redis"}},
        {"id": "external", "runtime": {"provider": "external"}},
    ]
    relations = [
        {"source": "sample", "target": "db", "type": "dependsOn", "strength": "required"},
        {"source": "db", "target": "cache", "type": "dependsOn", "strength": "required"},
        {"source": "sample", "target": "external", "type": "consumesApi", "strength": "required"},
    ]
    apps = [
        {"id": "sample", "state": "STOPPED"},
        {"id": "postgres", "state": "RUNNING"},
        {"id": "redis", "state": "STOPPED"},
        {"id": "vaultwarden", "state": "RUNNING"},
    ]
    if scenario == "missing":
        apps.pop(2)
    if scenario == "disabled":
        nodes[2]["status"] = "disabled"
    if scenario == "cycle":
        relations.append(
            {"source": "cache", "target": "sample", "type": "dependsOn", "strength": "required"}
        )
    inventory = {
        "schemaVersion": 2,
        "catalogRevision": "sha256:fixture-catalog",
        "operatorRevision": "sha256:fixture-operator",
        "identityBindings": {"sample": "component:default/sample", "db": "resource:default/postgres"},
        "nodes": nodes,
        "services": [],
        "relations": relations,
    }
    policy = {
        "schemaVersion": 1,
        "profiles": {
            "devsecops": {"rootEntityRefs": ["component:default/sample"]},
            "core": {"rootEntityRefs": ["resource:default/postgres"]},
            "deception": {"rootEntityRefs": [], "blocked": True, "exclusive": True},
        },
    }
    paths = {}
    for key, value in (("apps", apps), ("inventory", inventory), ("policy", policy)):
        path = tmp_path / f"{key}.json"
        path.write_text(json.dumps(value))
        paths[key] = str(path)
    name = selection or ("deception" if scenario == "deception" else "devsecops")
    return subprocess.run(
        [
            sys.executable, str(PLANNER), "--apps", paths["apps"],
            "--services", paths["inventory"], "--topology", paths["inventory"],
            "--states", "__NONE__", "--profile", name, "--profiles-file", paths["policy"],
            *extra,
        ],
        capture_output=True, text=True, check=False,
    )


def test_dependency_closure_and_no_apply(tmp_path: Path) -> None:
    result = preview(tmp_path)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["start_order"] == ["redis", "postgres", "sample"]
    assert plan["stop_order"] == ["sample", "postgres", "redis"]
    meta = plan["profile_preview"]
    assert meta["dependencyApps"] == ["postgres", "redis"]
    assert meta["observedOutsideProfile"] == ["vaultwarden"]
    assert meta["externalDependenciesNotVerified"] == ["external"]
    assert meta["applySupported"] is False
    assert meta["securityAccepted"] is False
    assert meta["resourceBudgetAccepted"] is False


@pytest.mark.parametrize("scenario, message", [
    ("missing", "unresolved required App dependency"),
    ("disabled", "non-active Apps"),
    ("cycle", "dependency cycle"),
    ("deception", "independent security gates"),
])
def test_preview_refuses_unaccepted_plan(tmp_path: Path, scenario: str, message: str) -> None:
    result = preview(tmp_path, scenario=scenario)
    assert result.returncode != 0
    assert message in result.stderr
    assert not result.stdout


def test_preview_cannot_bypass_catalog_status(tmp_path: Path) -> None:
    result = preview(tmp_path, extra=("--include-apps", "vaultwarden"))
    assert result.returncode != 0
    assert "no explicit App overrides" in result.stderr


def test_composed_profiles_share_dependencies(tmp_path: Path) -> None:
    result = preview(tmp_path, selection="core,devsecops")
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["start_order"] == ["redis", "postgres", "sample"]
    assert plan["profile_preview"]["profiles"] == ["core", "devsecops"]
    assert plan["profile_preview"]["dependencyApps"] == ["redis"]


@pytest.mark.parametrize("selection", ["core,core", "core,deception", "core,unknown"])
def test_composed_profiles_reject_conflicts(tmp_path: Path, selection: str) -> None:
    result = preview(tmp_path, selection=selection)
    assert result.returncode != 0
    assert not result.stdout
