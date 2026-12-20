"""Tests hors ligne du provisionnement Cloudflare Access de Strix."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import stat

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "cloudflare" / "provision-strix-service-auth.py"
SPEC = importlib.util.spec_from_file_location("provision_strix_service_auth", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

TOKEN_ID = "22222222-2222-2222-2222-222222222222"


def test_policy_only_admits_the_strix_token() -> None:
    body = MODULE.policy_body(TOKEN_ID)
    # La policy produite passe la validation du script d'attachement.
    assert MODULE._attach.validate_policy(body) is None
    assert MODULE.policy_matches(body, TOKEN_ID)


def test_policy_widened_or_other_token_is_refused() -> None:
    widened = {**MODULE.policy_body(TOKEN_ID), "include": [{"any_valid_service_token": {}}]}
    assert not MODULE.policy_matches(widened, TOKEN_ID)
    assert not MODULE.policy_matches(MODULE.policy_body("other"), TOKEN_ID)
    identity = {**MODULE.policy_body(TOKEN_ID), "decision": "allow"}
    assert not MODULE.policy_matches(identity, TOKEN_ID)


def test_secret_file_is_private(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    MODULE.write_secret({"client_id": "id.access", "client_secret": "s3cret"})
    path = MODULE.secret_path()
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(path.parent).st_mode) == 0o700
    assert "CF-Access-Client-Secret=s3cret" in path.read_text(encoding="utf-8")


def test_global_key_auth_only_when_email_is_set(monkeypatch) -> None:
    monkeypatch.delenv("CLOUDFLARE_EMAIL", raising=False)
    assert MODULE._attach._auth_headers("t") == {"Authorization": "Bearer t"}
    monkeypatch.setenv("CLOUDFLARE_EMAIL", "owner@example.invalid")
    assert MODULE._attach._auth_headers("k") == {"X-Auth-Email": "owner@example.invalid", "X-Auth-Key": "k"}
