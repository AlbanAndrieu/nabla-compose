"""Exercise the shared reconciliation with real jq and fake middleware only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

import pytest

LIB = Path(__file__).resolve().parents[1] / "scripts/lib/truenas.sh"
EXISTING = '[{"id":"fixture","custom_app":true}]'


def invoke(query, compose, *, kind="include", extra="", query_code=0, job_code=0, yaml_wrapper=False):
    script = """
source "$1"
truenas_app_query_by_id() { printf '%s\\n' "$QUERY"; return "$QUERY_CODE"; }
truenas_job_compact() { printf '%s\\n' "$@"; return "$JOB_CODE"; }
if [[ "$YAML_WRAPPER" == 1 ]]; then
  truenas_reconcile_custom_yaml fixture "$COMPOSE"
else
  truenas_reconcile_custom_config fixture "$KIND" "$COMPOSE" "$EXTRA"
fi
"""
    env = {
        **os.environ,
        "QUERY": query,
        "QUERY_CODE": str(query_code),
        "JOB_CODE": str(job_code),
        "KIND": kind,
        "COMPOSE": str(compose),
        "EXTRA": extra,
        "YAML_WRAPPER": "1" if yaml_wrapper else "0",
    }
    return subprocess.run(
        ["bash", "-c", script, "bash", str(LIB)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


@pytest.fixture
def compose_file(tmp_path):
    path = tmp_path / "compose.yml"
    path.write_text("services: {}\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("kind", ["include", "yaml"])
@pytest.mark.parametrize("query", ["[]", EXISTING])
def test_create_update_payload(compose_file, kind, query):
    compose = compose_file if kind == "include" else "services: {}"
    result = invoke(query, compose, kind=kind)
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    rendered = f"include:\n  - {compose_file}" if kind == "include" else compose
    if query == "[]":
        assert lines[0] == "app.create"
        assert json.loads(lines[1]) == {
            "app_name": "fixture",
            "custom_app": True,
            "custom_compose_config_string": rendered,
        }
    else:
        assert lines[:2] == ["app.update", "fixture"]
        expected = (
            {"custom_compose_config": {"include": [str(compose_file)]}}
            if kind == "include"
            else {"custom_compose_config_string": rendered}
        )
        assert json.loads(lines[2]) == expected


@pytest.mark.parametrize("query", ["[]", EXISTING])
def test_redeploy_existing_only(compose_file, query):
    result = invoke(query, compose_file, extra="--redeploy-existing")
    assert result.returncode == 0, result.stderr
    assert ("app.redeploy" in result.stdout.splitlines()) == (query == EXISTING)


@pytest.mark.parametrize(
    "query",
    [
        "",
        "bad",
        "{}",
        "[]\n[]",
        '[{"id":"fixture","custom_app":false}]',
        '[{"id":"other","custom_app":true}]',
        '[{"id":"fixture","custom_app":true},{"id":"fixture","custom_app":true}]',
    ],
)
def test_invalid_query_never_mutates(compose_file, query):
    result = invoke(query, compose_file)
    assert result.returncode != 0
    assert not result.stdout


def test_query_failure_is_not_missing_app(compose_file):
    result = invoke("[]", compose_file, query_code=9)
    assert result.returncode != 0
    assert not result.stdout


def test_failed_update_never_redeploys(compose_file):
    result = invoke(EXISTING, compose_file, extra="--redeploy-existing", job_code=23)
    assert result.returncode == 23
    assert "app.redeploy" not in result.stdout


def test_symlink_compose_refused(compose_file, tmp_path):
    link = tmp_path / "link.yml"
    link.symlink_to(compose_file)
    result = invoke("[]", link)
    assert result.returncode != 0
    assert not result.stdout


@pytest.mark.parametrize("query", ["[]", EXISTING])
def test_scrutiny_yaml_wrapper_preserves_devices_without_implicit_redeploy(query):
    compose = "services:\n  scrutiny-collector:\n    devices:\n      - /dev/sda:/dev/sda"
    result = invoke(query, compose, kind="yaml", yaml_wrapper=True)
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    if query == "[]":
        assert len(lines) == 2
        assert lines[0] == "app.create"
        assert json.loads(lines[1]) == {
            "app_name": "fixture",
            "custom_app": True,
            "custom_compose_config_string": compose,
        }
    else:
        assert len(lines) == 3
        assert lines[:2] == ["app.update", "fixture"]
        assert json.loads(lines[2]) == {"custom_compose_config_string": compose}


@pytest.mark.parametrize("query", ["[]", EXISTING])
def test_structured_dsomm_compose_payload(query):
    compose = '{"services":{"dsomm":{"image":"fixture"}}}'
    result = invoke(query, compose, kind="json")
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    if query == "[]":
        assert lines[0] == "app.create"
        assert json.loads(lines[1]) == {
            "app_name": "fixture",
            "custom_app": True,
            "custom_compose_config_string": compose,
        }
    else:
        assert lines[:2] == ["app.update", "fixture"]
        assert json.loads(lines[2]) == {"custom_compose_config": json.loads(compose)}


@pytest.mark.parametrize("compose", ["bad", "[]", "{}\n{}"])
def test_structured_compose_rejects_invalid_input(compose):
    result = invoke(EXISTING, compose, kind="json")
    assert result.returncode != 0
    assert not result.stdout
