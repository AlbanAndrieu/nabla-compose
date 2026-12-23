"""Read-only, ordered and fail-closed TrueNAS Catalog v2 restart plan."""
from __future__ import annotations

import contextlib
import runpy
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ops = runpy.run_path(str(ROOT / "scripts/truenas/restart-catalog-v2-apps.py"))


@pytest.fixture(autouse=True)
def profile_guard(monkeypatch):
    """The real guard needs root and /run; record its use instead."""
    held = []

    @contextlib.contextmanager
    def legacy_mutation():
        if held == ["deny"]:
            raise RuntimeError("synthetic managed state")
        held.append("held")
        yield

    monkeypatch.setitem(sys.modules, "operational_profile_state",
                        types.SimpleNamespace(legacy_mutation=legacy_mutation))
    return held


def test_managed_profile_refuses_apply_before_any_effect(monkeypatch, tmp_path, profile_guard):
    ops = runpy.run_path(str(ROOT / "scripts/truenas/restart-catalog-v2-apps.py"))
    globals_ = ops["main"].__globals__
    profile_guard.append("deny")
    monkeypatch.setitem(globals_, "AUDIT_DIR", tmp_path / "audit")
    monkeypatch.setitem(globals_, "query_apps", lambda: pytest.fail("queried"))
    monkeypatch.setattr(globals_["os"], "geteuid", lambda: 0)
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--apply", "--expected-plan-hash", "a" * 64,
        "--acknowledge-downtime", ops["ACK"],
    ])
    with pytest.raises(RuntimeError, match="synthetic managed state"):
        ops["main"]()
    assert not (tmp_path / "audit").exists()


def test_gatus_separate_deferred_last_and_core_dependencies():
    apps = [
        {"id": "api", "state": "RUNNING"},
        {"id": "postgres", "state": "RUNNING"},
        {"id": "gatus", "state": "STOPPED"},
        {"id": "plex", "state": "STOPPED"},
    ]
    catalog = {"catalogRevision": "sha256:demo", "entities": [
        {"entityRef": "component:default/api", "metadata": {}, "spec": {
            "dependsOn": ["resource:default/postgresql"]}},
        {"entityRef": "resource:default/postgresql", "metadata": {}, "spec": {}},
    ]}
    identity = {"catalogRevision": "sha256:demo", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/api/compose.yml#services/api",
         "entityRef": "component:default/api"},
        {"sourceType": "compose", "sourceId": "apps/postgres/compose.yml#services/db",
         "entityRef": "resource:default/postgresql"},
    ]}
    manifest = {"items": []}
    report = ops["make_plan"](apps, catalog, identity, manifest, {"plex"}, Path("/"))
    assert report["coreRestartOrder"] == ["postgres", "api"]
    assert report["nonBlockingGatus"] == ["gatus"]
    assert report["deferredLast"] == ["plex"]
    assert report["counts"]["running"] == 2
    assert report["counts"]["stopped"] == 2
    assert report["planHash"] == ops["make_plan"](
        apps, catalog, identity, manifest, {"plex"}, Path("/"))["planHash"]


def test_running_secret_gap_is_preflight_blocker_not_secret_verified():
    apps = [{"id": "api", "state": "RUNNING"}]
    catalog = {"catalogRevision": "sha256:demo", "entities": [
        {"entityRef": "component:default/api", "metadata": {}, "spec": {}}
    ]}
    mapping = {"catalogRevision": "sha256:demo", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/api/compose.yml#services/api",
         "entityRef": "component:default/api"}
    ]}
    manifest = {"items": [{"app": "api"}]}
    report = ops["make_plan"](apps, catalog, mapping, manifest, set(), Path("/impossible-namespace"))
    assert report["missingRunningSecrets"] == ["api"]


def test_deferred_policy_rejects_gatus_or_critical(tmp_path: Path):
    file = tmp_path / "optional.txt"
    file.write_text("gatus\n", encoding="utf-8")
    with pytest.raises(ValueError, match="gatus"):
        ops["load_deferred"](file)
    file.write_text("vaultwarden\n", encoding="utf-8")
    with pytest.raises(ValueError, match="critical"):
        ops["load_deferred"](file)


def test_duplicate_true_nas_identifiers_fail():
    with pytest.raises(ValueError, match="duplicate"):
        ops["state_by_app"]([
            {"id": "api", "state": "RUNNING"},
            {"id": "api", "state": "STOPPED"},
        ])


def test_optional_waves_do_not_depend_on_core_secret_readiness():
    apps = [
        {"id": "api", "state": "RUNNING"},
        {"id": "gatus", "state": "STOPPED"},
        {"id": "plex", "state": "STOPPED"},
    ]
    catalog = {"catalogRevision": "sha256:test", "entities": []}
    mappings = {"catalogRevision": "sha256:test", "mappings": []}
    manifest = {"items": [{"app": "api"}]}
    report = ops["make_plan"](
        apps, catalog, mappings, manifest, {"plex"}, Path("/no-runtime-secrets")
    )
    assert report["missingRunningSecrets"] == ["api"]
    with pytest.raises(RuntimeError, match="core blocked"):
        ops["validate_wave"](report, "core")
    ops["validate_wave"](report, "gatus")
    ops["validate_wave"](report, "deferred")


def test_gatus_wave_requires_safe_state_and_its_own_secrets():
    apps = [{"id": "gatus", "state": "CRASHED"}]
    catalog = {"catalogRevision": "sha256:test", "entities": []}
    mappings = {"catalogRevision": "sha256:test", "mappings": []}
    report = ops["make_plan"](
        apps, catalog, mappings, {"items": []}, set(), Path("/")
    )
    with pytest.raises(RuntimeError, match="RUNNING or STOPPED"):
        ops["validate_wave"](report, "gatus")
    apps[0]["state"] = "STOPPED"
    report = ops["make_plan"](
        apps, catalog, mappings, {"items": [{"app": "gatus"}]}, set(),
        Path("/no-runtime-secrets"),
    )
    assert report["gatusMissingSecret"]
    with pytest.raises(RuntimeError, match="Gatus blocked"):
        ops["validate_wave"](report, "gatus")


def test_deferred_planned_workload_rejected_before_mutation():
    apps = [{"id": "plex", "state": "STOPPED"}]
    catalog = {"catalogRevision": "sha256:test", "entities": [
        {"entityRef": "component:default/plex",
         "metadata": {"labels": {"albandrieu.com/operational-state": "planned"}},
         "spec": {}},
    ]}
    mappings = {"catalogRevision": "sha256:test", "mappings": [
        {"sourceType": "compose",
         "sourceId": "apps/plex/compose.yml#services/plex",
         "entityRef": "component:default/plex"},
    ]}
    report = ops["make_plan"](
        apps, catalog, mappings, {"items": []}, {"plex"}, Path("/")
    )
    assert report["plannedOrDisabledDeferred"] == ["plex"]
    with pytest.raises(RuntimeError, match="deferred wave blocked"):
        ops["validate_wave"](report, "deferred")


def test_gatus_only_apply_never_restarts_core_and_reports_failure(monkeypatch, tmp_path):
    import hashlib
    import sys

    globals_ = ops["main"].__globals__
    calls = []
    fake = {
        "planHash": "a" * 64,
        "states": {"api": "RUNNING", "gatus": "STOPPED"},
        "coreRestartOrder": ["api"],
        "nonBlockingGatus": ["gatus"],
        "deferredLast": [], "deferredStartOrder": [],
        "deferredDependencyBlockers": [], "coreDependencyBlockers": [],
        "catalogRevision": "sha256:fixture",
        "counts": {},
        "missingRunningSecrets": ["api"],
        "blockedApps": [],
        "blockedCoreApps": [],
        "runningDeferredExcluded": [],
        "gatusBlocked": False,
        "gatusMissingSecret": False,
        "gatusDeclaredInactive": False,
        "gatusSecretUnverified": False,
        "declaredCoreInactive": [],
        "missingDeferredSecrets": [],
        "unverifiedRunningSecrets": [],
        "unverifiedDeferredSecrets": [],
        "blockedDeferredApps": [],
        "plannedOrDisabledDeferred": [],
    }
    monkeypatch.setitem(globals_, "AUDIT_DIR", tmp_path)
    monkeypatch.setitem(globals_, "query_apps", lambda: [])
    monkeypatch.setitem(globals_, "read_json", lambda _: {})
    monkeypatch.setitem(globals_, "load_deferred", lambda: set())
    monkeypatch.setitem(globals_, "make_plan", lambda *args: fake.copy())
    monkeypatch.setitem(globals_, "restart_one", lambda app: calls.append(("restart", app)))
    monkeypatch.setitem(globals_, "start_one", lambda app: calls.append(("start", app)))
    monkeypatch.setattr(globals_["os"], "geteuid", lambda: 0)
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--apply", "--include-gatus",
        "--expected-plan-hash", hashlib.sha256(("a" * 64 + ":gatus").encode()).hexdigest(),
        "--acknowledge-downtime", ops["ACK"],
    ])
    assert ops["main"]() == 0
    assert calls == [("start", "gatus")]
    assert len(list(tmp_path.glob("catalog-v2-gatus-*.jsonl"))) == 1

    def failure(app):
        calls.append(("failed", app))
        raise RuntimeError("sensitive diagnostic not to log")

    monkeypatch.setitem(globals_, "start_one", failure)
    assert ops["main"]() == 1
    assert calls[-1] == ("failed", "gatus")
    assert len(list(tmp_path.glob("catalog-v2-gatus-*.jsonl"))) == 2


def test_broken_gatus_mapping_does_not_block_core():
    apps = [
        {"id": "api", "state": "RUNNING"},
        {"id": "gatus", "state": "RUNNING"},
    ]
    catalog = {"catalogRevision": "sha256:test", "entities": [
        {"entityRef": "component:default/gatus", "metadata": {},
         "spec": {"dependsOn": ["resource:default/missing"]}},
    ]}
    mappings = {"catalogRevision": "sha256:test", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/gatus/compose.yml#services/gatus",
         "entityRef": "component:default/gatus"},
    ]}
    report = ops["make_plan"](
        apps, catalog, mappings, {"items": []}, set(), Path("/")
    )
    assert report["gatusBlocked"]
    assert report["blockedCoreApps"] == []
    ops["validate_wave"](report, "core")
    with pytest.raises(RuntimeError, match="Gatus blocked"):
        ops["validate_wave"](report, "gatus")


def test_deferred_only_apply_never_restarts_core(monkeypatch, tmp_path):
    import hashlib
    import sys

    globals_ = ops["main"].__globals__
    calls = []
    fake = {
        "planHash": "b" * 64,
        "states": {"api": "RUNNING", "plex": "STOPPED"},
        "coreRestartOrder": ["api"],
        "nonBlockingGatus": [],
        "deferredLast": ["plex"], "deferredStartOrder": ["plex"],
        "deferredDependencyBlockers": [], "coreDependencyBlockers": [],
        "catalogRevision": "sha256:fixture",
        "counts": {},
        "missingRunningSecrets": ["api"],
        "blockedApps": [],
        "blockedCoreApps": [],
        "runningDeferredExcluded": [],
        "gatusBlocked": False,
        "gatusMissingSecret": False,
        "gatusDeclaredInactive": False,
        "gatusSecretUnverified": False,
        "declaredCoreInactive": [],
        "missingDeferredSecrets": [],
        "unverifiedRunningSecrets": [],
        "unverifiedDeferredSecrets": [],
        "blockedDeferredApps": [],
        "plannedOrDisabledDeferred": [],
    }
    monkeypatch.setitem(globals_, "AUDIT_DIR", tmp_path)
    monkeypatch.setitem(globals_, "query_apps", lambda: [])
    monkeypatch.setitem(globals_, "read_json", lambda _: {})
    monkeypatch.setitem(globals_, "load_deferred", lambda: set())
    monkeypatch.setitem(globals_, "make_plan", lambda *args: fake.copy())
    monkeypatch.setitem(globals_, "restart_one", lambda app: calls.append(("restart", app)))
    monkeypatch.setitem(globals_, "start_one", lambda app: calls.append(("start", app)))
    monkeypatch.setattr(globals_["os"], "geteuid", lambda: 0)
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--apply", "--include-deferred",
        "--expected-plan-hash", hashlib.sha256(("b" * 64 + ":deferred").encode()).hexdigest(),
        "--acknowledge-downtime", ops["ACK"],
    ])
    assert ops["main"]() == 0
    assert calls == [("start", "plex")]


def test_true_nas_id_and_name_must_match_before_any_action():
    with pytest.raises(ValueError, match="id/name mismatch"):
        ops["state_by_app"]([
            {"id": "trusted-service", "name": "another-service", "state": "RUNNING"},
        ])


def test_mutation_lock_is_exclusive_and_released_on_failure(monkeypatch, tmp_path):
    """No two human or agent apply sessions may mutate TrueNAS concurrently."""
    audit_dir = tmp_path / "private-audit"
    monkeypatch.setitem(ops["main"].__globals__, "AUDIT_DIR", audit_dir)
    lock = ops["mutation_lock"]
    with lock():
        with pytest.raises(RuntimeError, match="another TrueNAS"):
            with lock():
                pytest.fail("second writer must never acquire lock")
        assert (audit_dir / ".catalog-v2-restart.lock").stat().st_mode & 0o777 == 0o600
        assert audit_dir.stat().st_mode & 0o777 == 0o700
    with pytest.raises(ZeroDivisionError):
        with lock():
            1 / 0
    with lock():
        pass


def test_mutation_lock_rejects_symlinked_audit_directory(monkeypatch, tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    monkeypatch.setitem(ops["main"].__globals__, "AUDIT_DIR", link)
    with pytest.raises(RuntimeError, match="symlink"):
        with ops["mutation_lock"]():
            pytest.fail("symlink must be rejected")


def test_check_reports_readiness_without_creating_audit_dir(
    monkeypatch, tmp_path, capsys,
):
    import json
    import sys

    audit_dir = tmp_path / "audit"
    snapshot = tmp_path / "apps.json"
    snapshot.write_text("[]", encoding="utf-8")
    globals_ = ops["main"].__globals__
    monkeypatch.setitem(globals_, "AUDIT_DIR", audit_dir)
    monkeypatch.setitem(globals_, "read_json", lambda _: [])
    monkeypatch.setitem(globals_, "load_deferred", lambda: set())
    monkeypatch.setitem(globals_, "make_plan", lambda *args: {
        "planHash": "d" * 64, "catalogRevision": "sha256:local",
        "counts": {}, "states": {"gatus": "CRASHED"}, "coreRestartOrder": [],
        "nonBlockingGatus": ["gatus"], "deferredLast": [], "deferredStartOrder": [],
        "deferredDependencyBlockers": [], "coreDependencyBlockers": [],
        "runningDeferredExcluded": [], "missingRunningSecrets": [],
        "missingDeferredSecrets": [], "unverifiedRunningSecrets": [],
        "unverifiedDeferredSecrets": [], "blockedCoreApps": [],
        "blockedDeferredApps": [], "plannedOrDisabledDeferred": [],
        "gatusBlocked": False, "gatusMissingSecret": False,
        "gatusSecretUnverified": False, "gatusDeclaredInactive": False,
        "declaredCoreInactive": [],
    })
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--check", "--include-gatus",
        "--apps-json", str(snapshot),
    ])
    assert ops["main"]() == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["selectedWave"] == "gatus"
    assert payload["selectedWaveReady"] is False
    assert "RUNNING or STOPPED" in payload["selectedWaveBlocker"]
    assert not audit_dir.exists()


def test_planned_gatus_and_running_core_are_not_started_automatically():
    catalog = {"catalogRevision": "sha256:test", "entities": [
        {"entityRef": "component:default/gatus",
         "metadata": {"labels": {"albandrieu.com/operational-state": "planned"}},
         "spec": {}},
        {"entityRef": "component:default/api",
         "metadata": {"labels": {"albandrieu.com/operational-state": "planned"}},
         "spec": {}},
    ]}
    mappings = {"catalogRevision": "sha256:test", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/gatus/compose.yml#services/gatus",
         "entityRef": "component:default/gatus"},
        {"sourceType": "compose", "sourceId": "apps/api/compose.yml#services/api",
         "entityRef": "component:default/api"},
    ]}
    apps = [{"id": "gatus", "state": "STOPPED"}, {"id": "api", "state": "RUNNING"}]
    report = ops["make_plan"](
        apps, catalog, mappings, {"items": []}, set(), Path("/")
    )
    assert report["gatusDeclaredInactive"]
    assert report["declaredCoreInactive"] == ["api"]
    with pytest.raises(RuntimeError, match="Gatus blocked"):
        ops["validate_wave"](report, "gatus")
    with pytest.raises(RuntimeError, match="core blocked"):
        ops["validate_wave"](report, "core")


def test_ambiguous_backstage_provider_fails_before_restart():
    rows = [
        {"app": "db-one", "entityRefs": ["resource:default/db"], "dependsOn": []},
        {"app": "db-two", "entityRefs": ["resource:default/db"], "dependsOn": []},
        {"app": "api", "entityRefs": ["component:default/api"],
         "dependsOn": ["resource:default/db"]},
    ]
    with pytest.raises(ValueError, match="ambiguous Backstage dependency provider"):
        ops["dependency_order"](rows)


def test_mutation_lock_rejects_fifo_instead_of_lock_file(monkeypatch, tmp_path):
    import os

    audit_dir = tmp_path / "private-audit"
    audit_dir.mkdir()
    os.mkfifo(audit_dir / ".catalog-v2-restart.lock", 0o600)
    monkeypatch.setitem(ops["main"].__globals__, "AUDIT_DIR", audit_dir)
    with pytest.raises(RuntimeError, match="regular file"):
        with ops["mutation_lock"]():
            pytest.fail("FIFO cannot be a coordination lock")


def test_offline_secret_readiness_is_unknown_not_missing():
    apps = [{"id": "api", "state": "RUNNING"}]
    catalog = {"catalogRevision": "sha256:offline", "entities": []}
    mappings = {"catalogRevision": "sha256:offline", "mappings": []}
    manifest = {"items": [{"app": "api"}]}
    report = ops["make_plan"](apps, catalog, mappings, manifest, set(), None)
    assert report["missingRunningSecrets"] == []
    assert report["unverifiedRunningSecrets"] == ["api"]
    with pytest.raises(RuntimeError, match="core blocked"):
        ops["validate_wave"](report, "core")


def test_offline_gatus_and_deferred_secrets_fail_closed():
    apps = [{"id": "gatus", "state": "STOPPED"},
            {"id": "plex", "state": "STOPPED"}]
    catalog = {"catalogRevision": "sha256:offline", "entities": []}
    mappings = {"catalogRevision": "sha256:offline", "mappings": []}
    manifest = {"items": [{"app": "gatus"}, {"app": "plex"}]}
    report = ops["make_plan"](apps, catalog, mappings, manifest, {"plex"}, None)
    assert report["gatusSecretUnverified"]
    assert report["unverifiedDeferredSecrets"] == ["plex"]
    with pytest.raises(RuntimeError, match="Gatus blocked"):
        ops["validate_wave"](report, "gatus")
    with pytest.raises(RuntimeError, match="deferred wave blocked"):
        ops["validate_wave"](report, "deferred")


def test_plan_confirmation_hash_is_wave_bound(monkeypatch, tmp_path):
    import hashlib
    import sys

    globals_ = ops["main"].__globals__
    report = {
        "planHash": "c" * 64, "catalogRevision": "sha256:fixture",
        "counts": {}, "states": {"gatus": "STOPPED"},
        "coreRestartOrder": [], "nonBlockingGatus": ["gatus"],
        "deferredLast": [], "deferredStartOrder": [],
        "deferredDependencyBlockers": [], "coreDependencyBlockers": [], "runningDeferredExcluded": [],
        "missingRunningSecrets": [], "unverifiedRunningSecrets": [],
        "missingDeferredSecrets": [], "unverifiedDeferredSecrets": [],
        "blockedCoreApps": [], "blockedDeferredApps": [],
        "plannedOrDisabledDeferred": [], "declaredCoreInactive": [],
        "gatusBlocked": False, "gatusMissingSecret": False,
        "gatusSecretUnverified": False, "gatusDeclaredInactive": False,
    }
    monkeypatch.setitem(globals_, "AUDIT_DIR", tmp_path / "audit")
    monkeypatch.setitem(globals_, "query_apps", lambda: [])
    monkeypatch.setitem(globals_, "read_json", lambda _: {})
    monkeypatch.setitem(globals_, "load_deferred", lambda: set())
    monkeypatch.setitem(globals_, "make_plan", lambda *args: report.copy())
    monkeypatch.setitem(globals_, "restart_one",
                        lambda app: pytest.fail("unexpected mutation"))
    monkeypatch.setattr(globals_["os"], "geteuid", lambda: 0)
    gatus_hash = hashlib.sha256(("c" * 64 + ":gatus").encode()).hexdigest()
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--apply",
        "--expected-plan-hash", gatus_hash,
        "--acknowledge-downtime", ops["ACK"],
    ])
    with pytest.raises(RuntimeError, match="plan changed"):
        ops["main"]()


def test_runbook_shell_examples_compile_without_execution():
    """Prevent broken backslash continuations in operator-facing commands."""
    import re
    import subprocess

    runbook = (ROOT / "docs/runbooks/catalog-v2-truenas-two-wave-restart.md"
               ).read_text(encoding="utf-8")
    blocks = re.findall(r"```bash\n(.*?)\n```", runbook, flags=re.DOTALL)
    assert len(blocks) >= 3
    for block in blocks:
        for line in block.splitlines():
            assert not line.endswith("\\\\"), (
                "double shell continuation breaks the multi-line command"
            )
        result = subprocess.run(
            ["bash", "-n"], input=block, text=True, capture_output=True,
            check=False, timeout=5,
        )
        assert result.returncode == 0, result.stderr


def test_hash_requires_valid_input_and_separates_all_waves():
    source = "a" * 64
    hashes = {ops["confirmation_hash"](source, wave)
              for wave in ("core", "gatus", "deferred")}
    assert len(hashes) == 3
    assert all(len(item) == 64 for item in hashes)
    with pytest.raises(ValueError, match="invalid planHash"):
        ops["confirmation_hash"]("not-a-sha256", "core")
    with pytest.raises(ValueError, match="unknown restart wave"):
        ops["confirmation_hash"](source, "unknown")


def test_offline_snapshot_is_never_ready_even_without_secret_manifest(
    monkeypatch, tmp_path, capsys,
):
    import json
    import sys

    snapshot = tmp_path / "apps.json"
    snapshot.write_text("[]", encoding="utf-8")
    globals_ = ops["main"].__globals__
    mock = {
        "planHash": "e" * 64, "catalogRevision": "sha256:test",
        "counts": {}, "states": {}, "coreRestartOrder": [],
        "nonBlockingGatus": [], "deferredLast": [], "deferredStartOrder": [],
        "deferredDependencyBlockers": [], "coreDependencyBlockers": [], "runningDeferredExcluded": [],
        "missingRunningSecrets": [], "unverifiedRunningSecrets": [],
        "missingDeferredSecrets": [], "unverifiedDeferredSecrets": [],
        "blockedCoreApps": [], "blockedDeferredApps": [],
        "plannedOrDisabledDeferred": [], "declaredCoreInactive": [],
        "gatusBlocked": False, "gatusMissingSecret": False,
        "gatusSecretUnverified": False, "gatusDeclaredInactive": False,
    }
    monkeypatch.setitem(globals_, "read_json", lambda _: [])
    monkeypatch.setitem(globals_, "make_plan", lambda *args: mock.copy())
    monkeypatch.setitem(globals_, "load_deferred", lambda: set())
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--check",
        "--apps-json", str(snapshot),
    ])
    assert ops["main"]() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["inventorySource"] == "snapshot"
    assert result["runtimeSecretsSource"] == "not-checked"
    assert result["selectedWaveReady"] is False
    assert "live --check" in result["selectedWaveBlocker"]


def test_report_output_never_truncates_existing_file(monkeypatch, tmp_path):
    import sys

    snapshot = tmp_path / "apps.json"
    snapshot.write_text("[]", encoding="utf-8")
    report_file = tmp_path / "existing.json"
    report_file.write_text("operator-owned\n", encoding="utf-8")
    globals_ = ops["main"].__globals__
    monkeypatch.setitem(globals_, "read_json", lambda _: [])
    monkeypatch.setitem(globals_, "load_deferred", lambda: set())
    monkeypatch.setitem(globals_, "make_plan", lambda *args: {
        "planHash": "f" * 64, "catalogRevision": "sha256:test", "counts": {},
        "states": {}, "coreRestartOrder": [], "nonBlockingGatus": [],
        "deferredLast": [], "deferredStartOrder": [],
        "deferredDependencyBlockers": [], "coreDependencyBlockers": [], "runningDeferredExcluded": [],
        "missingRunningSecrets": [], "unverifiedRunningSecrets": [],
        "missingDeferredSecrets": [], "unverifiedDeferredSecrets": [],
        "blockedCoreApps": [], "blockedDeferredApps": [],
        "plannedOrDisabledDeferred": [], "declaredCoreInactive": [],
        "gatusBlocked": False, "gatusMissingSecret": False,
        "gatusSecretUnverified": False, "gatusDeclaredInactive": False,
    })
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--check",
        "--apps-json", str(snapshot), "--output", str(report_file),
    ])
    with pytest.raises(FileExistsError):
        ops["main"]()
    assert report_file.read_text(encoding="utf-8") == "operator-owned\n"


def test_stopped_unrelated_app_cannot_block_running_core_wave():
    catalog = {"catalogRevision": "sha256:offline", "entities": [
        {"entityRef": "component:default/api", "metadata": {}, "spec": {}},
        {"entityRef": "component:default/unrelated", "metadata": {},
         "spec": {"dependsOn": ["resource:default/not-in-catalog"]}},
    ]}
    mappings = {"catalogRevision": "sha256:offline", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/api/compose.yml#services/api",
         "entityRef": "component:default/api"},
        {"sourceType": "compose",
         "sourceId": "apps/unrelated/compose.yml#services/unrelated",
         "entityRef": "component:default/unrelated"},
    ]}
    apps = [{"id": "api", "state": "RUNNING"},
            {"id": "unrelated", "state": "STOPPED"}]
    report = ops["make_plan"](apps, catalog, mappings, {"items": []},
                              set(), Path("/"))
    assert report["blockedCoreApps"] == []
    assert report["coreRestartOrder"] == ["api"]
    ops["validate_wave"](report, "core")


def test_deferred_wave_respects_graph_not_alphabetical_order():
    catalog = {"catalogRevision": "sha256:offline", "entities": [
        {"entityRef": "component:default/web", "metadata": {},
         "spec": {"dependsOn": ["resource:default/db"]}},
        {"entityRef": "resource:default/db", "metadata": {}, "spec": {}},
    ]}
    mappings = {"catalogRevision": "sha256:offline", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/a-web/compose.yml#services/web",
         "entityRef": "component:default/web"},
        {"sourceType": "compose", "sourceId": "apps/z-db/compose.yml#services/db",
         "entityRef": "resource:default/db"},
    ]}
    apps = [{"id": "a-web", "state": "STOPPED"},
            {"id": "z-db", "state": "STOPPED"}]
    report = ops["make_plan"](apps, catalog, mappings, {"items": []},
                              {"a-web", "z-db"}, Path("/"))
    assert report["deferredLast"] == ["a-web", "z-db"]
    assert report["deferredStartOrder"] == ["z-db", "a-web"]
    assert report["deferredDependencyBlockers"] == []
    ops["validate_wave"](report, "deferred")


def test_deferred_inactive_external_dependency_blocks_start():
    catalog = {"catalogRevision": "sha256:offline", "entities": [
        {"entityRef": "component:default/web", "metadata": {},
         "spec": {"dependsOn": ["resource:default/db"]}},
        {"entityRef": "resource:default/db", "metadata": {}, "spec": {}},
    ]}
    mappings = {"catalogRevision": "sha256:offline", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/web/compose.yml#services/web",
         "entityRef": "component:default/web"},
        {"sourceType": "compose", "sourceId": "apps/postgres/compose.yml#services/db",
         "entityRef": "resource:default/db"},
    ]}
    apps = [{"id": "web", "state": "STOPPED"},
            {"id": "postgres", "state": "STOPPED"}]
    report = ops["make_plan"](apps, catalog, mappings, {"items": []},
                              {"web"}, Path("/"))
    assert report["deferredDependencyBlockers"] == [
        "web: dependency postgres is not RUNNING"
    ]
    with pytest.raises(RuntimeError, match="deferred wave blocked"):
        ops["validate_wave"](report, "deferred")


def test_core_critical_apps_cannot_be_in_optional_list(tmp_path):
    names = tmp_path / "optional.txt"
    for app in ("postgres", "traefik", "cloudflared", "redis"):
        names.write_text(app + "\n", encoding="utf-8")
        with pytest.raises(ValueError, match="critical infrastructure"):
            ops["load_deferred"](names)


def test_deferred_wave_stops_after_first_failed_app(monkeypatch, tmp_path):
    """No dependent/next optional application may start after a failure."""
    import hashlib
    import sys

    globals_ = ops["main"].__globals__
    observed = []
    fake = {
        "planHash": "a" * 64, "catalogRevision": "sha256:fixture",
        "counts": {}, "states": {"first": "STOPPED", "second": "STOPPED"},
        "coreRestartOrder": [], "nonBlockingGatus": [],
        "deferredLast": ["first", "second"],
        "deferredStartOrder": ["first", "second"],
        "deferredDependencyBlockers": [], "coreDependencyBlockers": [],
        "runningDeferredExcluded": [], "missingRunningSecrets": [],
        "unverifiedRunningSecrets": [], "missingDeferredSecrets": [],
        "unverifiedDeferredSecrets": [], "blockedCoreApps": [],
        "blockedDeferredApps": [], "plannedOrDisabledDeferred": [],
        "declaredCoreInactive": [], "gatusBlocked": False,
        "gatusMissingSecret": False, "gatusSecretUnverified": False,
        "gatusDeclaredInactive": False,
    }
    def start(app):
        observed.append(app)
        if app == "first":
            raise RuntimeError("health gate failure")
    monkeypatch.setitem(globals_, "AUDIT_DIR", tmp_path)
    monkeypatch.setitem(globals_, "query_apps", lambda: [])
    monkeypatch.setitem(globals_, "read_json", lambda _: {})
    monkeypatch.setitem(globals_, "load_deferred", lambda: set())
    monkeypatch.setitem(globals_, "make_plan", lambda *args: fake.copy())
    monkeypatch.setitem(globals_, "start_one", start)
    monkeypatch.setattr(globals_["os"], "geteuid", lambda: 0)
    expected = hashlib.sha256(("a" * 64 + ":deferred").encode()).hexdigest()
    monkeypatch.setattr(sys, "argv", [
        "restart-catalog-v2-apps.py", "--apply", "--include-deferred",
        "--expected-plan-hash", expected,
        "--acknowledge-downtime", ops["ACK"],
    ])
    with pytest.raises(RuntimeError, match="health gate failure"):
        ops["main"]()
    assert observed == ["first"]
    audit = list(tmp_path.glob("catalog-v2-deferred-*.jsonl"))
    assert len(audit) == 1
    assert '"success": false' in audit[0].read_text(encoding="utf-8")


def test_core_wave_blocked_if_verified_provider_is_stopped():
    """Preflight cannot restart API when its verified postgres App is down."""
    catalog = {"catalogRevision": "sha256:core", "entities": [
        {"entityRef": "component:default/api", "metadata": {},
         "spec": {"dependsOn": ["resource:default/postgres"]}},
        {"entityRef": "resource:default/postgres", "metadata": {}, "spec": {}},
    ]}
    crosswalk = {"catalogRevision": "sha256:core", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/api/compose.yml#services/api",
         "entityRef": "component:default/api"},
        {"sourceType": "compose",
         "sourceId": "apps/postgres/compose.yml#services/postgres",
         "entityRef": "resource:default/postgres"},
    ]}
    apps = [{"id": "api", "state": "RUNNING"},
            {"id": "postgres", "state": "STOPPED"}]
    report = ops["make_plan"](apps, catalog, crosswalk, {"items": []},
                              set(), Path("/"))
    assert report["coreRestartOrder"] == ["api"]
    assert report["blockedCoreApps"] == []
    assert report["coreDependencyBlockers"] == [
        "api: dependency postgres is not RUNNING"
    ]
    with pytest.raises(RuntimeError, match="core blocked"):
        ops["validate_wave"](report, "core")
    apps[1]["state"] = "RUNNING"
    healthy = ops["make_plan"](apps, catalog, crosswalk, {"items": []},
                               set(), Path("/"))
    assert healthy["coreDependencyBlockers"] == []
    assert healthy["coreRestartOrder"] == ["postgres", "api"]
    ops["validate_wave"](healthy, "core")


def test_gatus_check_not_blocked_by_unrelated_core_provider_failure():
    """A core blocker must not automatically invalidate an isolated Gatus wave."""
    catalog = {"catalogRevision": "sha256:core", "entities": [
        {"entityRef": "component:default/api", "metadata": {},
         "spec": {"dependsOn": ["resource:default/postgres"]}},
        {"entityRef": "resource:default/postgres", "metadata": {}, "spec": {}},
    ]}
    crosswalk = {"catalogRevision": "sha256:core", "mappings": [
        {"sourceType": "compose", "sourceId": "apps/api/compose.yml#services/api",
         "entityRef": "component:default/api"},
        {"sourceType": "compose",
         "sourceId": "apps/postgres/compose.yml#services/postgres",
         "entityRef": "resource:default/postgres"},
    ]}
    apps = [{"id": "api", "state": "RUNNING"},
            {"id": "postgres", "state": "STOPPED"},
            {"id": "gatus", "state": "STOPPED"}]
    report = ops["make_plan"](apps, catalog, crosswalk, {"items": []},
                              set(), Path("/"))
    assert report["coreDependencyBlockers"]
    ops["validate_wave"](report, "gatus")
