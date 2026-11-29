"""Hermetic contract for scripts/truenas/verify-service-observability.py."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("verify_obs", ROOT / "scripts/truenas/verify-service-observability.py")
assert SPEC is not None and SPEC.loader is not None
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)


def test_gatus_key_matches_gatus_normalisation() -> None:
    assert verify._gatus_key({"group": "productivity", "name": "Joplin Server"}) == "productivity_joplin-server"
    assert verify._gatus_key({"group": "data", "name": "Dependency-Track API"}) == "data_dependency-track-api"


def test_every_default_service_is_declared_and_probed_by_gatus() -> None:
    catalog = verify._services()
    endpoints = verify._gatus_endpoints()
    missing_catalog = [s for s in verify.DEFAULT_SERVICES if s not in catalog]
    assert missing_catalog == []
    # Gatus emits only operational-state=active services; the others must be
    # explained by their Backstage label, never silently missing.
    for service in verify.DEFAULT_SERVICES:
        if service not in endpoints:
            result = verify.check_gatus(None, "http://gatus", service)
            expected = "unknown" if verify._operational_state(service) in {
                "planned", "disabled", "retired"
            } else "fail"
            assert result["state"] == expected


def test_all_three_facts_must_hold(monkeypatch) -> None:
    requested_urls = []

    def fake_get(url: str, timeout: float = 0) -> tuple[int, bytes]:
        requested_urls.append(unquote(url))
        if "/api/v1/endpoints/" in url:
            return 200, json.dumps({"results": [{"success": True,
                "timestamp": datetime.now(timezone.utc).isoformat()}]}).encode()
        if "gatus_results_endpoint_success" in url:
            return 200, json.dumps({"status": "success", "data": {"result": [{"value": [0, "1"]}]}}).encode()
        if "up%7Bjob" in url:
            return 200, json.dumps({"status": "success", "data": {"result": [{"value": [0, "0"]}]}}).encode()
        return 200, b""

    monkeypatch.setattr(verify, "_get", fake_get)
    jobs = {"netbox"}
    prometheus = verify.check_prometheus(
        "netbox", jobs, "http://prom", {"group": "infrastructure", "name": "NetBox"})
    assert prometheus["state"] == "fail" and prometheus["up"] == ["0"]
    assert verify.check_prometheus("joplin", jobs, "http://prom", {
        "group": "productivity", "name": "Joplin Server"
    })["state"] == "ok"
    assert any(
        'gatus_results_endpoint_success{group="infrastructure",name="NetBox"}' in url
        for url in requested_urls
    )
    assert all("nabla_service_id" not in url for url in requested_urls)
    gatus = verify.check_gatus({"group": "productivity", "name": "Joplin Server"}, "http://gatus")
    assert gatus["state"] == "ok"


def test_missing_prometheus_telemetry_remains_unverified(monkeypatch) -> None:
    endpoint = {"group": "security", "name": "Dependency-Track API"}
    assert verify.check_prometheus("dependency-track", set(), "http://prom") == {
        "state": "unknown", "verdict": "NOT_RUN",
        "reason": "no matching catalog-generated Gatus endpoint",
    }

    monkeypatch.setattr(verify, "_get", lambda _url, timeout=0: (503, b""))
    result = verify.check_prometheus("dependency-track", set(), "http://prom", endpoint)
    assert result["state"] == "unknown"
    assert result["verdict"] == "UNVERIFIED"

    no_series = {"status": "success", "data": {"result": []}}
    monkeypatch.setattr(
        verify, "_get", lambda _url, timeout=0: (200, json.dumps(no_series).encode()))
    result = verify.check_prometheus("dependency-track", set(), "http://prom", endpoint)
    assert result["state"] == "unknown"
    assert result["verdict"] == "NOT_RUN"


def test_stale_missing_or_denied_gatus_is_not_a_confirmed_outage(monkeypatch) -> None:
    endpoint = {"group": "monitor", "name": "Protected"}
    stale = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    def fake(_url, timeout=0):
        return 200, json.dumps({"results": [{"timestamp": stale, "success": False}]}).encode()
    monkeypatch.setattr(verify, "_get", fake)
    result = verify.check_gatus(endpoint, "http://gatus")
    assert result["state"] == "unknown" and result["verdict"] == "UNVERIFIED"

    monkeypatch.setattr(verify, "_get", lambda _url, timeout=0: (200, b'{"results":[]}'))
    result = verify.check_gatus(endpoint, "http://gatus")
    assert result["state"] == "unknown" and result["verdict"] == "NOT_RUN"

    monkeypatch.setattr(verify, "_get", lambda _url, timeout=0: (403, b""))
    result = verify.check_gatus(endpoint, "http://gatus")
    assert result["state"] == "unknown" and result["verdict"] == "DENIED"

    now = datetime.now(timezone.utc).isoformat()
    denied = {"results": [{"timestamp": now, "success": False,
                           "error": "HTTP 401 sensitive=NEVER_LOG"}]}
    monkeypatch.setattr(
        verify, "_get", lambda _url, timeout=0: (200, json.dumps(denied).encode()))
    result = verify.check_gatus(endpoint, "http://gatus")
    assert result["state"] == "unknown" and result["verdict"] == "DENIED"
    assert "NEVER_LOG" not in str(result)


def test_fresh_functional_gatus_failure_stays_failed(monkeypatch) -> None:
    endpoint = {"group": "monitor", "name": "HTTP"}
    failed = {"results": [{"timestamp": datetime.now(timezone.utc).isoformat(),
                            "success": False, "error": "connection refused"}]}
    monkeypatch.setattr(
        verify, "_get", lambda _url, timeout=0: (200, json.dumps(failed).encode()))
    result = verify.check_gatus(endpoint, "http://gatus")
    assert result["state"] == "fail" and result["verdict"] == "FAIL"
    assert result["reason"] == "tcp_refused"


def test_v2_operator_inventory_source_is_revision_checked(monkeypatch, tmp_path) -> None:
    assert verify.SERVICES.name == "operator-inventory.json"
    assert verify.ENTITIES.name == "entities.json"
    assert "gatus" in verify._services()

    inventory = {
        "schemaVersion": 2, "model": "backstage-operator-inventory",
        "catalogRevision": "sha256:" + "a" * 64, "services": [{"id": "test"}],
    }
    source = tmp_path / "operator-inventory.json"
    entities = tmp_path / "entities.json"
    source.write_text(json.dumps(inventory), encoding="utf-8")
    entities.write_text(json.dumps({
        "catalogRevision": "sha256:" + "b" * 64
    }), encoding="utf-8")
    monkeypatch.setattr(verify, "SERVICES", source)
    monkeypatch.setattr(verify, "ENTITIES", entities)
    with pytest.raises(ValueError, match="revision mismatch"):
        verify._services()


def test_http_direct_evidence_refuses_auth_and_edge_redirects(monkeypatch) -> None:
    service = {"monitoring": {"type": "http", "target": "https://private.example/health"}}
    for status, state, verdict in (
        (200, "ok", "PASS"),
        (302, "unknown", "UNVERIFIED"),
        (401, "unknown", "DENIED"),
        (403, "unknown", "DENIED"),
        (503, "fail", "FAIL"),
    ):
        monkeypatch.setattr(verify, "_get", lambda _url, timeout=0: (status, b""))
        result = verify.check_direct(service)
        assert (result["state"], result["verdict"]) == (state, verdict)

    assert verify.NoRedirect().redirect_request(None, None, 302, "", {}, "https://external") is None


def test_script_is_read_only() -> None:
    source = (ROOT / "scripts/truenas/verify-service-observability.py").read_text(encoding="utf-8")
    for forbidden in ("midclt", "docker ", "subprocess", "method=\"POST\"", "app.start"):
        assert forbidden not in source
