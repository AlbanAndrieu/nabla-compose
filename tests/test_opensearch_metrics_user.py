"""Contrat hors ligne du compte de supervision OpenSearch (aucun réseau, aucun secret réel)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "provision_opensearch_metrics_user", ROOT / "scripts/truenas/provision-opensearch-metrics-user.py"
)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)
FAKE = "fixture-value-not-a-credential"


class FakeOpenSearch:
    """Simule l'API de sécurité : le rôle donne exactement ce que MOD.ROLE_BODY accorde."""

    def __init__(self, *, metrics_can_search: bool = False) -> None:
        self.objects: set[str] = set()
        self.calls: list[tuple[str, str, str]] = []
        self.metrics_can_search = metrics_can_search

    def __call__(self, method: str, path: str, auth: tuple[str, str], body: dict | None) -> int:
        self.calls.append((method, path, auth[0]))
        if auth[0] == "admin":
            if method == "PUT":
                self.objects.add(path)
                return 201
            return 200 if path in self.objects else 404
        if not any(p.endswith("internalusers/" + MOD.USER) for p in self.objects):
            return 401
        if path == "/_search?size=0":
            return 200 if self.metrics_can_search else 403
        return 403 if "_plugins/_security" in path else 200


def test_role_is_least_privilege() -> None:
    assert MOD.ROLE_BODY["cluster_permissions"] == ["cluster_monitor"]
    actions = [a for p in MOD.ROLE_BODY["index_permissions"] for a in p["allowed_actions"]]
    assert all(a == "indices_monitor" or a.startswith("indices:admin/aliases/get") for a in actions)
    assert not any(w in json.dumps(MOD.ROLE_BODY) for w in ("write", "data/read", "all_access", "crud"))


def test_check_on_empty_cluster_fails_without_mutation() -> None:
    fake = FakeOpenSearch()
    problems = MOD.provision(fake, ("admin", FAKE), (MOD.USER, FAKE), apply=False)
    assert problems
    assert not [c for c in fake.calls if c[0] != "GET"]


def test_apply_creates_role_user_mapping_then_proves(capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeOpenSearch()
    assert MOD.provision(fake, ("admin", FAKE), (MOD.USER, FAKE), apply=True) == []
    puts = [c[1].rsplit("/", 2)[-2] for c in fake.calls if c[0] == "PUT"]
    assert puts == ["roles", "internalusers", "rolesmapping"]
    assert FAKE not in capsys.readouterr().out


def test_metrics_account_able_to_search_is_a_failure() -> None:
    fake = FakeOpenSearch(metrics_can_search=True)
    problems = MOD.provision(fake, ("admin", FAKE), (MOD.USER, FAKE), apply=True)
    assert problems == ["GET /_search?size=0 -> HTTP 200, attendu 403"]


@pytest.mark.parametrize(
    ("content", "mode"),
    [("ES_PASSWORD=x\n", 0o644), ("ES_PASSWORD=\n", 0o600), ("ES_PASSWORD=a\nES_PASSWORD=b\n", 0o600)],
)
def test_secret_file_rejected_without_leaking(tmp_path: Path, content: str, mode: int) -> None:
    path = tmp_path / ".env.secrets"
    path.write_text(content, encoding="utf-8")
    path.chmod(mode)
    with pytest.raises(ValueError) as exc:
        MOD.read_secret(path, "ES_PASSWORD", require_root_owner=False)
    assert "=x" not in str(exc.value) and "=a" not in str(exc.value)


def test_secret_file_read(tmp_path: Path) -> None:
    path = tmp_path / ".env.secrets"
    path.write_text(f"OTHER=1\nES_PASSWORD={FAKE}\n", encoding="utf-8")
    path.chmod(0o600)
    assert MOD.read_secret(path, "ES_PASSWORD", require_root_owner=False) == FAKE


def test_admin_secret_falls_back_to_canonical_env(tmp_path: Path) -> None:
    secrets, env = tmp_path / ".env.secrets", tmp_path / ".env"
    with pytest.raises(ValueError):
        MOD.first_present((secrets, env))
    env.write_text("OPENSEARCH_PASSWORD=x\n", encoding="utf-8")
    assert MOD.first_present((secrets, env)) == env
    secrets.write_text("OPENSEARCH_PASSWORD=y\n", encoding="utf-8")
    assert MOD.first_present((secrets, env)) == secrets
