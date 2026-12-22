"""Owner decisions of 05/12: coder group for the IDEs, owner-only uncensored group."""

import importlib.util
import io
import json
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "apps/litellm/config.yaml").read_text(encoding="utf-8"))
ROUTES = {m["model_name"]: m for m in CONFIG["model_list"]}
FALLBACKS = {k: v for entry in CONFIG["litellm_settings"]["fallbacks"] for k, v in entry.items()}


def load(path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_coder_group_is_codex_then_astra_then_gpt41_then_small_model() -> None:
    coder, small = ROUTES["coder"], ROUTES["coder-small"]
    # Plus de crédit Anthropic (20/12) : le groupe IDE sert gpt-5.3-codex, comme le groupe du même nom.
    for key in ("model", "api_base", "api_key"):
        assert coder["litellm_params"][key] == ROUTES["gpt-5.3-codex"]["litellm_params"][key], key
    assert small["litellm_params"]["model"] == ROUTES["gpt-4.1-mini"]["litellm_params"]["model"]
    assert 0 < coder["litellm_params"]["max_budget"] <= 30 and coder["litellm_params"]["budget_duration"] == "7d"
    assert coder["model_info"].get("input_cost_per_token", 1) > 0  # jamais un prix nul : la dépense est comptée
    assert FALLBACKS["coder"] == ["gpt-6-astra", "gpt-4.1-code", "coder-small"] and FALLBACKS["coder-small"] == []
    assert {"code"} <= set(coder["model_info"]["access_groups"]) & set(small["model_info"]["access_groups"])


def test_uncensored_group_is_owner_only_and_never_on_public_keys() -> None:
    route = ROUTES["uncensored"]
    assert route["litellm_params"]["model"] == ROUTES["qwen-abliterated"]["litellm_params"]["model"]
    assert route["litellm_params"]["keep_alive"] == 0 and FALLBACKS["uncensored"] == []
    assert "access_groups" not in route["model_info"]  # no group-wide grant
    app_keys = json.loads((ROOT / "config/litellm/app-keys.json").read_text(encoding="utf-8"))["keys"]
    assert all("uncensored" not in k["models"] for k in app_keys)
    sample = json.loads((ROOT / "config/fastapi-sample/litellm-key-policy.json").read_text(encoding="utf-8"))
    assert "uncensored" not in sample["keys"]["truenas"]["models"]  # public /run key
    security = load("scripts/secrets/provision-model-security-eval.py", "security_eval")
    assert security.MODELS == ["qwen-abliterated", "uncensored"]


def test_security_key_widen_uses_the_shared_never_narrow_snippet() -> None:
    security = load("scripts/secrets/provision-model-security-eval.py", "security_eval_widen")
    seen = {}

    def run(argv, **kwargs):
        seen["input"] = kwargs["input"]
        return mock.Mock(stdout="widened\n")

    out = io.StringIO()
    with mock.patch.object(security, "run", run), mock.patch("sys.stdout", out):
        assert security.widen("truenas") == 0
    assert "fastapi-sample-model-security-eval" in seen["input"].splitlines()[0]
    assert "never narrow" in seen["input"] and "status=widened" in out.getvalue()


def test_budgetless_chatbot_customer_gets_the_policy_budget() -> None:
    budget = load("scripts/truenas/reconcile-site-support-budget.py", "site_budget")
    policy = budget.policy_check()
    bare = {"user_id": policy["endUserId"], "max_budget": None, "litellm_budget_table": None}
    set_ = {"user_id": policy["endUserId"], "litellm_budget_table": {"max_budget": 3, "budget_duration": "30d"}}
    assert budget.budgetless(bare) and not budget.budgetless(set_)
    assert budget.matches(set_, policy) and not budget.matches(bare, policy)
    other = {"user_id": policy["endUserId"], "litellm_budget_table": {"max_budget": 9, "budget_duration": "30d"}}
    assert not budget.budgetless(other)  # an existing budget is never overwritten
    guards = [{"guardrail_id": "i", "guardrail_name": g["guardrail_name"], "litellm_params": g["litellm_params"]}
              for g in policy["guardrails"]]
    infos = iter([bare, set_])
    calls = []

    def request(path, master, body=None, method=None):
        calls.append((path, body))
        if path == "/v2/guardrails/list":
            return 200, {"guardrails": guards}
        if path.startswith("/customer/info"):
            return 200, next(infos)
        return 200, {}

    with mock.patch.object(budget.lib, "container_environment", return_value={"LITELLM_MASTER_KEY": "m"}), \
            mock.patch.object(budget.lib, "request", request), mock.patch("sys.stdout", io.StringIO()):
        assert budget.main(["--apply"]) == 0
    paths = [path for path, _ in calls]
    assert paths.index("/budget/new") < paths.index("/customer/update")
    new = dict(calls)["/budget/new"]
    assert (new["max_budget"], new["budget_duration"]) == (3, "30d")
    assert dict(calls)["/customer/update"] == {"user_id": policy["endUserId"], "budget_id": new["budget_id"]}


def test_astra_precedes_gpt41_in_every_code_chain() -> None:
    """Décision du 19/12 : codex, codex-plus, Claude et coder épuisés passent par Astra avant gpt-4.1."""
    for group in ("gpt-5.3-codex", "gpt-5.3-codex-plus", "claude-sonnet-5-5", "coder"):
        chain = FALLBACKS[group]
        assert chain.index("gpt-6-astra") < chain.index("gpt-4.1-code"), group
    assert FALLBACKS["gpt-6-astra"] == ["gpt-4.1-code"]


def test_no_code_chain_ends_on_a_local_model() -> None:
    """23/12 (propriétaire) : le 22/12, Astra plafonnée sur la Workstation, 157 requêtes des passes
    OpenClaw sont tombées par gpt-4.1 et gpt-4.1-mini sur bonsai-2:9b local. Chaque palier d'une
    chaîne de code est un relais sans repli Workstation, et la chaîne s'arrête sans modèle local."""
    local = {"bonsai", "bonsai-think", "bonsai-uncensored", "qwen", "workstation-qwen", "qwen-abliterated"}
    for group in ("gpt-5.3-codex", "gpt-5.3-codex-plus", "claude-sonnet-5-5", "coder", "gpt-6-astra"):
        seen, todo = set(), [group]
        while todo:  # fermeture transitive : un palier peut avoir ses propres replis
            g = todo.pop()
            if g not in seen:
                seen.add(g)
                todo += FALLBACKS.get(g, CONFIG["litellm_settings"]["default_fallbacks"])
        assert not seen & local, (group, seen & local)
        for g in seen:
            params = ROUTES[g]["litellm_params"]
            if params.get("api_base") == "os.environ/LITELLM_WORKSTATION_API_BASE":
                assert params.get("extra_body") == {"disable_fallbacks": True}, g
    assert ROUTES["gpt-4.1-code"]["litellm_params"]["model"] == ROUTES["gpt-4.1"]["litellm_params"]["model"]
    assert ROUTES["gpt-4.1-code"]["model_info"]["access_groups"] == ["code"]


def test_astra_is_capped_below_the_shared_workstation_key() -> None:
    """Astra plafonné à 120 USD / 7 j (propriétaire, 21/12 ; 100 le 20/12) : la clé « ide » du relais
    (150 USD / 7 j, base de la Workstation, hors Git) garde 30 USD pour gpt-4.1, qui en dépense ~30 par semaine."""
    astra = ROUTES["gpt-6-astra"]
    params = astra["litellm_params"]
    assert params["max_budget"] <= 120 and params["budget_duration"] == "7d"
    assert params["api_base"] == ROUTES["gpt-4.1"]["litellm_params"]["api_base"]
    assert astra["model_info"]["input_cost_per_token"] > 0  # la dépense est comptée, donc le plafond s'applique
    assert astra["model_info"]["access_groups"] == ["code"]


def test_no_code_chain_relays_to_claude_without_credit() -> None:
    """20/12 : plus de crédit Anthropic ; aucune chaîne de code ni le groupe IDE ne passent par Claude."""
    for group in ("gpt-5.3-codex", "gpt-5.3-codex-plus", "coder"):
        assert "claude-sonnet-5-5" not in FALLBACKS[group], group
    assert not ROUTES["coder"]["litellm_params"]["model"].startswith("anthropic/")
