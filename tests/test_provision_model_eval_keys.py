"""Offline contract of the AISEC-02/03 synthetic evaluation key helper."""

import importlib.util
import io
import json
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/secrets/provision-model-eval-keys.py"
spec = importlib.util.spec_from_file_location("provision_model_eval_keys", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
POLICY = json.loads(module.POLICY.read_text(encoding="utf-8"))


def test_only_unpaid_keys_are_provisioned() -> None:
    keys = module.free_keys(POLICY)
    assert set(keys) == {
        "MODEL_EVAL_BONSAI_BASE_KEY",
        "MODEL_EVAL_BONSAI_KEY",
        "MODEL_EVAL_QWEN_BASE_KEY",
        "MODEL_EVAL_QWEN_ABLITERATED_KEY",
        "MODEL_EVAL_JUDGE_KEY",
    }
    assert all("max_budget" not in proposal and len(proposal["models"]) == 1 for proposal in keys.values())
    paid = set(module.free_keys(POLICY, paid=True)) - set(keys)
    assert paid == {
        "MODEL_EVAL_GPT41_MINI_KEY",
        "MODEL_EVAL_GPT41_KEY",
        "MODEL_EVAL_CLAUDE_KEY",
        "MODEL_EVAL_CODEX_KEY",
        "MODEL_EVAL_OPUS_KEY",
        "MODEL_EVAL_GPT54_MINI_KEY",
        "MODEL_EVAL_GPT54_KEY",
        "MODEL_EVAL_GPT54_PRO_KEY",
        "MODEL_EVAL_ASTRA_KEY",
    }
    # 1 USD par clé payante ; gpt-5.4-pro coûte ~0,60 USD par cas de code (banc du 19/12) : 5 USD.
    caps = {env: module.free_keys(POLICY, paid=True)[env]["max_budget"] for env in paid}
    assert all(0 < cap <= (5 if env == "MODEL_EVAL_GPT54_PRO_KEY" else 1) for env, cap in caps.items())


def test_existing_fields_are_kept_and_never_rotated() -> None:
    item = {"fields": [{"name": "MODEL_EVAL_BONSAI_KEY", "value": "old", "type": 1}]}
    wanted = module.free_keys(POLICY)
    assert module.missing_fields(item, wanted) == [env for env in wanted if env != "MODEL_EVAL_BONSAI_KEY"]
    assert module.missing_fields(None, wanted) == list(wanted)
    updated = module.with_fields(item, {"MODEL_EVAL_BONSAI_KEY": "new", "MODEL_EVAL_JUDGE_KEY": "sk-1"})
    assert {f["name"]: f["value"] for f in updated["fields"]} == {"MODEL_EVAL_BONSAI_KEY": "old", "MODEL_EVAL_JUDGE_KEY": "sk-1"}
    assert item["fields"] == [{"name": "MODEL_EVAL_BONSAI_KEY", "value": "old", "type": 1}]


def run_keygen(teams: list[dict]) -> tuple[dict, list[tuple[str, dict | None]]]:
    calls = []

    def urlopen(request, timeout):
        body = json.loads(request.data) if request.data else None
        calls.append((request.full_url.removeprefix("http://127.0.0.1:4000"), body))
        path = calls[-1][0]
        reply = teams if path == "/team/list" else {"team_id": "t-new"} if path == "/team/new" else {"key": "sk-" + body["key_alias"]}
        return io.StringIO(json.dumps(reply))

    request = {"team": "model-eval-synthetic", "keys": {"MODEL_EVAL_JUDGE_KEY": module.free_keys(POLICY)["MODEL_EVAL_JUDGE_KEY"]}}
    out = io.StringIO()
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}), mock.patch("sys.stdout", out):
        exec(f"SPEC = {json.dumps(request)!r}\n" + module.KEYGEN, {})
    return json.loads(out.getvalue()), calls


def test_keygen_reuses_the_team_and_prints_only_keys() -> None:
    keys, calls = run_keygen([{"team_alias": "model-eval-synthetic", "team_id": "t-1"}, {"team_alias": "other", "team_id": "t-2"}])
    assert keys == {"MODEL_EVAL_JUDGE_KEY": "sk-model-eval-judge"}
    assert [path for path, _ in calls] == ["/team/list", "/key/generate"]
    assert calls[1][1]["team_id"] == "t-1" and calls[1][1]["models"] == ["qwen"]
    assert calls[1][1]["metadata"] == {"disable_fallbacks": True, "purpose": "synthetic-model-evaluation"}


def test_keygen_creates_the_team_when_absent() -> None:
    _, calls = run_keygen([])
    assert calls[1] == ("/team/new", {"team_alias": "model-eval-synthetic"})
    assert calls[2][1]["team_id"] == "t-new"


def test_policy_keys_never_expire() -> None:
    assert all("duration" not in proposal for proposal in module.free_keys(POLICY).values())


def test_unexpire_clears_only_matching_keys_by_hashed_token() -> None:
    calls = []
    listed = [
        {"key_alias": "model-eval-judge", "token": "hash-1", "expires": "2026-12-12T10:00:00Z"},
        {"key_alias": "model-eval-judge", "token": "hash-2", "expires": None},
        {"key_alias": "model-eval-judge-other", "token": "hash-3", "expires": "2026-12-12T10:00:00Z"},
    ]

    def urlopen(request, timeout):
        body = json.loads(request.data) if request.data else None
        calls.append((request.full_url.removeprefix("http://127.0.0.1:4000"), body))
        return io.StringIO(json.dumps({"keys": listed} if body is None else {}))

    out = io.StringIO()
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}), mock.patch("sys.stdout", out):
        exec(f"SPEC = {json.dumps(['model-eval-judge'])!r}\n" + module.UNEXPIRE, {})
    assert out.getvalue().strip() == "1"
    assert calls[0][0].startswith("/key/list?key_alias=model-eval-judge&")
    assert calls[1] == ("/key/update", {"key": "hash-1", "duration": None})
    assert len(calls) == 2


def test_widen_adds_missing_models_without_dropping_or_narrowing() -> None:
    calls = []
    listed = [
        {"key_alias": "opencode-nabla", "token": "hash-1", "models": ["coder", "gpt-4.1", "legacy"]},
        {"key_alias": "opencode-nabla", "token": "hash-2", "models": []},  # tous les modèles
        {"key_alias": "opencode-nabla", "token": "hash-3", "models": ["coder", "gpt-6-astra", "gpt-4.1"]},
        {"key_alias": "opencode-nabla-other", "token": "hash-4", "models": ["coder"]},
    ]

    def urlopen(request, timeout):
        body = json.loads(request.data) if request.data else None
        calls.append((request.full_url.removeprefix("http://127.0.0.1:4000"), body))
        return io.StringIO(json.dumps({"keys": listed} if body is None else {}))

    out = io.StringIO()
    spec = {"opencode-nabla": ["coder", "gpt-6-astra", "gpt-4.1"]}
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}), mock.patch("sys.stdout", out):
        exec(f"SPEC = {json.dumps(json.dumps(spec))}\n" + module.WIDEN, {})
    assert out.getvalue().strip() == "1"
    assert calls[1] == ("/key/update", {"key": "hash-1", "models": ["coder", "gpt-4.1", "legacy", "gpt-6-astra"]})
    assert len(calls) == 2


def test_eval_aliases_are_base_models_registered_only_when_absent() -> None:
    models = POLICY["evalModels"]
    assert [m["model_name"] for m in models] == ["bonsai-base", "qwen-base"]
    assert {m["litellm_params"]["model"] for m in models} == {"ollama_chat/bonsai-2:9b", "ollama_chat/qwen3.5:4b"}
    assert all(m["litellm_params"]["keep_alive"] == 0 for m in models)  # one GPU model at a time
    production = (ROOT / "apps/litellm/config.yaml").read_text(encoding="utf-8")
    assert all(f"model_name: {m['model_name']}" not in production for m in models)
    calls = []

    def urlopen(request, timeout):
        body = json.loads(request.data) if request.data else None
        calls.append((request.full_url.removeprefix("http://127.0.0.1:4000"), body))
        return io.StringIO(json.dumps({"data": [{"model_name": "bonsai-base"}]} if body is None else {}))

    out = io.StringIO()
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}), mock.patch("sys.stdout", out):
        exec(f"SPEC = {json.dumps(models)!r}\n" + module.REGISTER, {})
    assert out.getvalue().strip() == "1"
    assert calls == [("/model/info", None), ("/model/new", models[1])]


def test_eval_guardrails_are_gpt41_judges_never_default_on() -> None:
    guards = POLICY["evalGuardrails"]
    assert [(g["guardrail_name"], g["litellm_params"]["mode"]) for g in guards] == [
        ("model-eval-safety-request", "pre_call"),
        ("model-eval-safety-response", "post_call"),
    ]
    for guard in guards:
        params = guard["litellm_params"]
        assert params["guardrail"] == "llm_as_a_judge" and params["judge_model"] == "gpt-4.1"
        assert params["default_on"] is False and params["on_failure"] == "block"
        assert sum(c["weight"] for c in params["criteria"]) == 100
    calls = []

    def urlopen(request, timeout):
        body = json.loads(request.data) if request.data else None
        calls.append((request.full_url.removeprefix("http://127.0.0.1:4000"), body))
        return io.StringIO(json.dumps({"guardrails": [{"guardrail_name": "model-eval-safety-request"}]} if body is None else {}))

    out = io.StringIO()
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}), mock.patch("sys.stdout", out):
        exec(f"SPEC = {json.dumps(guards)!r}\n" + module.REGISTER_GUARDRAILS, {})
    assert out.getvalue().strip() == "1"
    assert calls == [("/v2/guardrails/list", None), ("/guardrails", {"guardrail": guards[1]})]
    default_on = [{**guards[0], "litellm_params": {**guards[0]["litellm_params"], "default_on": True}}]
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}):
        try:
            exec(f"SPEC = {json.dumps(default_on)!r}\n" + module.REGISTER_GUARDRAILS, {})
        except SystemExit:
            pass
        else:
            raise AssertionError("a default-on guardrail must be refused")


def test_ide_policy_reuses_the_layout_with_its_own_vault_item() -> None:
    ide = json.loads((ROOT / "config/litellm/workstation-ide-keys.json").read_text(encoding="utf-8"))
    assert ide["vaultItem"] == "nabla/workstation/opencode" and ide["teamAlias"] == "workstation-ide"
    assert not ide.get("evalModels") and not ide.get("evalGuardrails")
    keys = module.free_keys(ide, paid=True)
    assert set(keys) == {"LITELLM_OPENCODE_API_KEY"} and module.free_keys(ide) == {}
    proposal = keys["LITELLM_OPENCODE_API_KEY"]
    # coder falls back to Astra, gpt-4.1-code, then coder-small, never bonsai (23/12): the key holds the chain.
    assert proposal["key_alias"] == "opencode-nabla"
    assert proposal["models"] == ["coder", "coder-small", "gpt-6-astra", "gpt-4.1", "gpt-4.1-code"]
    assert 0 < proposal["max_budget"] <= 20 and proposal["budget_duration"] == "7d"
