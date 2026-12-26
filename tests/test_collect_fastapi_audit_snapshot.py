"""Contrat hors ligne de collect-fastapi-audit-snapshot.py (agrégat v1 lu par l'audit)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import importlib.util
import json
from pathlib import Path
import stat

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "collect_fastapi_audit_snapshot", ROOT / "scripts/truenas/collect-fastapi-audit-snapshot.py"
)
assert SPEC and SPEC.loader
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)

NOW = datetime(2026, 12, 19, 9, 20, tzinfo=UTC)
REVISION = "6" * 40


def responses(**overrides):
    data = {
        "/livez": {"status": "alive", "version": "v0+1.76.2", "contract": "x", "checked_at": "t"},
        "/v2/version": {"release_version": "1.76.2", "build_revision": REVISION, "mcp": {"secret": "no"}},
        "/api/v1/endpoints/statuses": [
            {"key": "core_vaultwarden", "results": [{"success": False, "timestamp": NOW.isoformat()}, {"success": True, "timestamp": NOW.isoformat()}]},
            {"key": "home_home-assistant", "results": [{"success": False, "timestamp": NOW.isoformat()}]},
            {"key": "new_endpoint", "results": []},
        ],
        "/api/v1/query": {"data": {"result": [
            {"metric": {"job": "node"}, "value": [0, "1"]},
            {"metric": {"job": "clickhouse"}, "value": [0, "0"]},
        ]}},
    }
    data.update(overrides)

    def fetch(url: str):
        for suffix, body in data.items():
            if suffix in url:
                if isinstance(body, Exception):
                    raise body
                return body
        raise AssertionError(url)

    return fetch


def board(state="fresh", rows=None):
    rows = rows if rows is not None else [
        {"id": "immich", "state": "ok", "url": "http://172.17.0.24:30041"},
        {"id": "langfuse-web", "state": "fail", "error": "connection refused to 10.0.0.1"},
        {"id": "freshrss", "state": "scheduled"},
        {"id": "bad id with spaces", "state": "fail"},
        {"id": "ollama", "state": "unknown"},
    ]
    return lambda path: {"state": state, "homelab": {"services": rows}}


def by_id(snapshot):
    return {check["id"]: check for check in snapshot["checks"]}


def test_snapshot_reports_counts_and_failing_ids_only():
    snap = collector.build_snapshot(responses(), board(), now=NOW, sha=REVISION, catalog={})
    checks = by_id(snap)
    assert snap["schema"] == "nabla-fastapi-audit-snapshot/v1" and snap["read_only"] is True
    assert snap["generated_at"] == "2026-12-19T09:20:00Z"
    assert checks["fastapi_livez"]["verdict"] == "PASS"
    assert checks["fastapi_version"]["details"] == {"state": "1.76.2", "build_revision": REVISION}
    hb = checks["health_board"]
    assert hb["verdict"] == "FAIL"
    # Seuls les identifiants valides sortent ; « scheduled » n'est ni up ni inconnu.
    assert hb["details"] == {"state": "fresh", "up": 1, "down": 2, "unverified": 1,
                             "failing_components": ["langfuse-web"]}
    assert checks["gatus"]["details"] == {"up": 1, "down": 1, "unverified": 1,
                                          "failing_components": ["home_home-assistant"]}
    assert checks["prometheus_targets"]["details"]["failing_components"] == ["clickhouse"]
    assert snap["overall"] == "FAIL" and snap["verdict_counts"] == {"PASS": 2, "FAIL": 3}


def test_snapshot_never_leaks_urls_bodies_or_errors():
    text = json.dumps(collector.build_snapshot(responses(), board(), now=NOW, sha=REVISION))
    for leaked in ("http://", "172.17", "10.0.0.1", "connection refused", "secret", "bad id"):
        assert leaked not in text


def test_unreadable_source_is_not_run_not_a_service_failure():
    def keyed_denied(path):
        raise PermissionError("missing key file")

    snap = collector.build_snapshot(responses(**{"/livez": TimeoutError("slow")}), keyed_denied, now=NOW)
    checks = by_id(snap)
    assert checks["fastapi_livez"] == {"id": "fastapi_livez", "verdict": "NOT_RUN", "reason": "TimeoutError",
                                       "duration_s": checks["fastapi_livez"]["duration_s"]}
    assert checks["health_board"]["verdict"] == "NOT_RUN"
    # Les autres sondes échouent ici ; sans elles l'agrégat resterait INCOMPLETE, jamais PASS.
    assert snap["overall"] == "FAIL"


def test_all_green_is_pass_and_missing_revision_is_unverified():
    healthy = responses(**{
        "/api/v1/endpoints/statuses": [{"key": "a", "results": [{"success": True, "timestamp": NOW.isoformat()}]}],
        "/api/v1/query": {"data": {"result": [{"metric": {"job": "node"}, "value": [0, "1"]}]}},
    })
    green = board(rows=[{"id": "immich", "state": "ok"}])
    assert collector.build_snapshot(healthy, green, now=NOW)["overall"] == "PASS"
    no_sha = responses(**{
        "/v2/version": {"release_version": "1.76.2", "build_revision": "unknown"},
        "/api/v1/endpoints/statuses": [],
        "/api/v1/query": {"data": {"result": []}},
    })
    snap = collector.build_snapshot(no_sha, board(state="pending", rows=[]), now=NOW)
    assert by_id(snap)["fastapi_version"]["verdict"] == "UNVERIFIED"
    assert by_id(snap)["health_board"]["verdict"] == "UNVERIFIED"
    assert snap["overall"] == "INCOMPLETE"


def test_write_is_atomic_and_world_readable(tmp_path):
    target = tmp_path / "audit" / "fastapi-audit-snapshot.json"
    collector.write_atomic(target, {"schema": "x"})
    assert json.loads(target.read_text()) == {"schema": "x"}
    assert stat.S_IMODE(target.stat().st_mode) == 0o644
    assert not list(target.parent.glob(".*.tmp"))


def test_sample_reads_the_snapshot_read_only_and_the_cron_writes_it_before_the_audit():
    import yaml

    sample = yaml.safe_load((ROOT / "apps/sample/compose.yml").read_text(encoding="utf-8"))
    service = sample["services"]["fastapi-sample"]
    assert "/mnt/cpool/nabla-ops/reports/fastapi-audit:/run/nabla/audit:ro" in service["volumes"]
    assert service["environment"]["AUDIT_SNAPSHOT_FILE"] == "/run/nabla/audit/fastapi-audit-snapshot.json"
    assert str(collector.DEFAULT_OUTPUT) == "/mnt/cpool/nabla-ops/reports/fastapi-audit/fastapi-audit-snapshot.json"
    cron = (ROOT / "scripts/truenas/reconcile-cron-jobs.py").read_text(encoding="utf-8")
    assert 'collect-fastapi-audit-snapshot.py --write",\n        {"minute": "20", "hour": "9"}' in cron


def test_targets_of_planned_or_disabled_components_are_expected_not_failures():
    """H05 (20/12) : 10 cibles down faisaient FAIL, dont 9 d'Apps arrêtées sur décision."""
    query = {"data": {"result": [
        {"metric": {"job": "node"}, "value": [0, "1"]},
        {"metric": {"job": "clickhouse"}, "value": [0, "0"]},
        {"metric": {"job": "exportarr_sonarr"}, "value": [0, "0"]},
        {"metric": {"job": "jellyfin"}, "value": [0, "0"]},
        {"metric": {"job": "opensearch"}, "value": [0, "0"]},
    ]}}
    catalog = {"clickhouse": "disabled", "sonarr": "planned", "sonarr-exporter": "planned",
               "jellyfin": "planned", "opensearch": "active", "node": "active"}
    prom = by_id(collector.build_snapshot(responses(**{"/api/v1/query": query}), board(),
                                          now=NOW, sha=REVISION, catalog=catalog))["prometheus_targets"]
    # opensearch est déclaré actif : sa cible down reste une panne.
    assert prom["verdict"] == "FAIL"
    assert prom["details"] == {"up": 1, "down": 1, "expected_down": 3, "failing_components": ["opensearch"],
                               "expected_components": ["clickhouse", "exportarr_sonarr", "jellyfin"]}
    # Sans panne réelle, le contrôle passe ; un job hors catalogue reste une panne.
    catalog["opensearch"] = "disabled"
    assert collector.check_prometheus(responses(**{"/api/v1/query": query}), catalog)["verdict"] == "PASS"
    assert collector.check_prometheus(responses(**{"/api/v1/query": query}), {})["details"]["down"] == 4


def test_real_inventory_declares_the_stopped_apps():
    catalog = collector.catalog_status()
    assert catalog["clickhouse"] == "disabled" and catalog["opensearch"] == "active"
    assert collector.component_of("exportarr_sonarr", catalog) == "sonarr-exporter"
    assert collector.component_of("opensearch-security", catalog) == "opensearch-security"


@pytest.mark.parametrize("state", ["stale", "pending"])
@pytest.mark.parametrize("observed", ["ok", "fail"])
def test_board_without_fresh_evidence_is_unverified(state, observed):
    result = collector.check_health_board(board(state=state, rows=[{"id": "app", "state": observed}]))
    assert result["verdict"] == "UNVERIFIED"


@pytest.mark.parametrize("rows", [[], [None], [{"id": "app", "state": "unknown"}],
                                    [{"id": "app", "state": "profile_inactive"}],
                                    [{"id": "app", "state": "ok"}, {"id": "other", "state": "pending"}]])
def test_board_empty_or_unknown_never_passes(rows):
    assert collector.check_health_board(board(rows=rows))["verdict"] == "UNVERIFIED"


def test_board_failure_verdict_does_not_depend_on_exportable_identifier():
    result = collector.check_health_board(board(rows=[{"id": "not exportable", "state": "fail"}]))
    assert result["verdict"] == "FAIL"
    assert result["details"]["failing_components"] == []


@pytest.mark.parametrize("success", [True, False])
@pytest.mark.parametrize("offset", [-181, 1])
def test_gatus_old_or_future_samples_never_assert_service_health(success, offset):
    result = collector.check_gatus(responses(**{"/api/v1/endpoints/statuses": [
        {"key": "app", "results": [{"success": success, "timestamp":
                                   (NOW + timedelta(seconds=offset)).isoformat()}]},
    ]}), now=NOW)
    assert result["verdict"] == "UNVERIFIED"
    assert result["details"]["down"] == result["details"]["up"] == 0


@pytest.mark.parametrize("error", ["HTTP 401 private", "HTTP 403 private"])
def test_gatus_denial_is_not_service_failure(error):
    result = collector.check_gatus(responses(**{"/api/v1/endpoints/statuses": [
        {"key": "app", "results": [{"success": False, "timestamp": NOW.isoformat(), "error": error}]},
    ]}), now=NOW)
    assert result["verdict"] == "UNVERIFIED"
    assert result["details"]["unverified"] == 1
    assert "private" not in json.dumps(result)


def test_gatus_failure_verdict_does_not_depend_on_exportable_identifier():
    result = collector.check_gatus(responses(**{"/api/v1/endpoints/statuses": [
        {"key": "not exportable", "results": [{"success": False, "timestamp": NOW.isoformat()}]},
    ]}), now=NOW)
    assert result["verdict"] == "FAIL"
    assert result["details"]["failing_components"] == []


@pytest.mark.parametrize("endpoints", [[], [{"key": "app", "results": []}],
                                         [{"key": "app", "results": [{"success": True}]}]])
def test_gatus_empty_or_undated_evidence_never_passes(endpoints):
    assert collector.check_gatus(responses(**{"/api/v1/endpoints/statuses": endpoints}), now=NOW)["verdict"] == "UNVERIFIED"


def test_empty_prometheus_result_is_not_healthy():
    assert collector.check_prometheus(responses(**{"/api/v1/query": {"data": {"result": []}}}), {})["verdict"] == "UNVERIFIED"


@pytest.mark.parametrize("state", ["stale", "pending", "fresh"])
def test_snapshot_without_board_evidence_is_incomplete_not_green(state):
    healthy = responses(**{
        "/api/v1/endpoints/statuses": [{"key": "app", "results": [{"success": True, "timestamp": NOW.isoformat()}]}],
        "/api/v1/query": {"data": {"result": [{"metric": {"job": "node"}, "value": [0, "1"]}]}},
    })
    snap = collector.build_snapshot(healthy, board(state=state, rows=[]), now=NOW, catalog={})
    assert snap["overall"] == "INCOMPLETE"
    assert snap["verdict_counts"] == {"PASS": 4, "UNVERIFIED": 1}
