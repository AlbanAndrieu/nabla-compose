"""Owner weekly caps (05/12) on the paid code routes, enforced by the LiteLLM router."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "apps/litellm/config.yaml").read_text(encoding="utf-8"))
ROUTES = {d["model_name"]: d for d in CONFIG["model_list"]}


def test_paid_code_routes_have_weekly_caps():
    for name, cap in (("claude-sonnet-5-5", 50), ("gpt-5.3-codex-plus", 20), ("gpt-6-astra", 90), ("coder", 30), ("codex-chatgpt", 50)):
        params = ROUTES[name]["litellm_params"]
        assert (params.get("max_budget"), params.get("budget_duration")) == (cap, "7d"), name


def test_capped_routes_fall_back_to_a_cheaper_route():
    # Over budget, the router drops the deployment: the next group in the chain must exist.
    chains = {k: v for item in CONFIG["litellm_settings"]["fallbacks"] for k, v in item.items()}
    assert chains["gpt-5.3-codex-plus"][0] == "gpt-6-astra"
    assert chains["claude-sonnet-5-5"] == ["gpt-6-astra", "gpt-4.1-code"]
    assert chains["gpt-6-astra"] == ["gpt-4.1-code"]


def test_budget_counters_survive_restarts():
    assert CONFIG["router_settings"]["redis_url"] == "os.environ/REDIS_URL"
    # Suite d'un raisonnement chiffré sur le déploiement émetteur (passe OpenHands du 23/12).
    assert "encrypted_content_affinity" in CONFIG["router_settings"]["optional_pre_call_checks"]


def test_claude_marks_its_prompt_cache_points():
    # Without cache_control, Anthropic bills every agent turn's full context (05/12: 1.5 M tokens, 0 cached).
    points = ROUTES["claude-sonnet-5-5"]["litellm_params"]["cache_control_injection_points"]
    assert {"location": "message", "role": "system"} in points
    assert {"location": "message", "index": -1} in points
