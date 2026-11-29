"""Offline contracts for Apprise's private Slack bridge and TrueNAS cron."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/reconcile-fastapi-apprise-alert-cron.py"
_spec = importlib.util.spec_from_file_location("apprise_cron_contract", SCRIPT)
assert _spec and _spec.loader
cron = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cron)


def test_cron_is_opt_in_local_and_bounded() -> None:
    assert cron.SPEC["description"] == "nabla-fastapi-apprise-health-refresh"
    assert cron.SPEC["schedule"]["minute"] == "*/5"
    assert cron.SPEC["command"].endswith(" --run")
    assert "/mnt/cpool/compose/nabla-compose/" in cron.COMMAND
    assert "slack://" not in cron.COMMAND
    assert "http://" not in cron.COMMAND
    assert cron._NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://example.net") is None


def test_cron_check_does_not_call_true_nas() -> None:
    result = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True, timeout=5)
    assert result.returncode == 0
    assert "CHECK" in result.stdout


def test_private_apprise_loads_slack_from_secret_file_only() -> None:
    doc = yaml.safe_load((ROOT / "apps/apprise/compose.yml").read_text(encoding="utf-8"))
    svc = doc["services"]["apprise"]
    assert svc["env_file"] == [{
        "path": "/mnt/cpool/secrets/runtime/apprise/.env.secrets",
        "required": False,
    }]
    assert "APPRISE_STATELESS_URLS" not in svc["environment"]
    assert svc["ports"][0]["host_ip"] == "172.17.0.24"
    assert "traefik" not in str(svc["labels"]).lower()


def test_fastapi_receives_only_private_apprise_endpoint() -> None:
    doc = yaml.safe_load((ROOT / "apps/sample/compose.yml").read_text(encoding="utf-8"))
    svc = doc["services"]["fastapi-sample"]
    assert svc["environment"]["FASTAPI_APPRISE_NOTIFY_URL"] == "http://apprise:8000/notify"
    assert "FASTAPI_APPRISE_NOTIFY_ENABLED" not in svc["environment"]
    assert "APPRISE_STATELESS_URLS" not in svc["environment"]
