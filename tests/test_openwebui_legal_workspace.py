"""Offline contract of the Open WebUI legal workspace and its LiteLLM routes."""

import importlib.util
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("legal_workspace", ROOT / "scripts/openwebui/reconcile-legal-workspace.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class FakeApi:
    def __init__(self, current):
        self.current, self.calls = current, []

    def call(self, method, path, body=None, **_):
        self.calls.append((method, path.split("?")[0]))
        if method == "GET":
            if self.current is None:
                raise RuntimeError("404")
            return self.current
        return {}


def test_legal_group_is_gpt41_with_only_the_local_qwen_fallback() -> None:
    config = yaml.safe_load((ROOT / "apps/litellm/config.yaml").read_text(encoding="utf-8"))
    routes = {m["model_name"]: m["litellm_params"] for m in config["model_list"]}
    assert routes["legal"]["model"] == routes["gpt-4.1"]["model"] == "openai/gpt-4.1"
    assert routes["legal-local"]["model"] == "ollama_chat/qwen3.5:4b"
    fallbacks = {k: v for entry in config["litellm_settings"]["fallbacks"] for k, v in entry.items()}
    assert fallbacks["legal"] == ["legal-local"] and fallbacks["legal-local"] == []
    assert fallbacks["gpt-4.1"] == ["gpt-4.1-mini", "bonsai"]  # other gpt-4.1 callers unchanged
    keys = {k["alias"]: k["models"] for k in json.loads((ROOT / "config/litellm/app-keys.json").read_text(encoding="utf-8"))["keys"]}
    assert {"legal", "legal-local"} <= set(keys["openwebui"])  # enforce_fallback_model_access


def test_model_is_owner_only_on_the_legal_group() -> None:
    wanted = module.payload()
    assert (wanted["base_model_id"], wanted["access_grants"], wanted["params"]["temperature"]) == ("legal", [], 0)
    assert "false premise" in wanted["params"]["system"] and "not legal advice" in wanted["params"]["system"]


def test_check_never_writes_and_apply_converges() -> None:
    missing = FakeApi(None)
    assert module.ensure_model(missing, apply=False) == "MISSING" and missing.calls == [("GET", "/api/v1/models/model")]
    assert module.ensure_model(FakeApi(None), apply=True) == "CREATED"
    drift = FakeApi({**module.payload(), "base_model_id": "bonsai"})
    assert module.ensure_model(drift, apply=False) == "DRIFT" and len(drift.calls) == 1
    assert module.ensure_model(drift, apply=True) == "UPDATED" and drift.calls[-1] == ("POST", "/api/v1/models/model/update")
    assert module.ensure_model(FakeApi(module.payload()), apply=True) == "OK"
