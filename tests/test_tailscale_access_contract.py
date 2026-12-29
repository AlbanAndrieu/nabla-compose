"""Tailscale : passerelle sans privilège, deux machines seulement, aucune clé dans Git."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_gateway_is_unprivileged_and_publishes_nothing() -> None:
    app = yaml.safe_load((ROOT / "apps/tailscale/compose.yml").read_text(encoding="utf-8"))["services"]["tailscale"]
    environment = app["environment"]

    assert app["user"] == "568:568" and app["read_only"] is True and app["cap_drop"] == ["ALL"]
    assert not {"cap_add", "devices", "ports", "network_mode", "privileged"} & set(app)
    assert environment["TS_USERSPACE"] == "true"
    assert environment["TS_ROUTES"].split(",") == ["172.17.0.24/32", "172.17.0.57/32"]
    assert "TS_AUTHKEY" not in environment and "env_file" not in app


def test_app_stays_stopped_until_the_owner_starts_it() -> None:
    apps = yaml.safe_load((ROOT / "config/truenas/custom-apps.yml").read_text(encoding="utf-8"))["apps"]
    assert next(app for app in apps if app["name"] == "tailscale")["state"] == "stopped"


def test_policy_holds_no_credential_or_mail_address() -> None:
    tofu = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "terraform/tailscale").glob("*.tofu"))

    assert "tskey-" not in tofu and not re.search(r"^\s*(oauth_client_\w+|api_key)\s*=", tofu, re.MULTILINE)
    assert not re.search(r"[\w.]+@[\w.]+", tofu)
