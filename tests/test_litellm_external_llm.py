"""Interrupteur des LLM externes de LiteLLM (GPU conservé) et alertes sur tous ses plafonds."""

import copy
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "apps/litellm/config.yaml"
CONFIG = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
SPEC = importlib.util.spec_from_file_location("external_llm_filter", ROOT / "apps/litellm/external-llm-filter.py")
FILTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FILTER)
GPU = "http://172.17.0.57:11434"
# Routes du LiteLLM workstation qui restent sur son GPU (ollama) ; les autres y partent vers Azure.
WORKSTATION_LOCAL = {"openai/qwen", "openai/embedding"}


def runs_on_gpu(route: dict) -> bool:
    params = route["litellm_params"]
    model, base = params["model"], str(params.get("api_base", ""))
    if model.startswith(("ollama/", "ollama_chat/")):
        return base.strip('"') == GPU
    if base == "os.environ/LITELLM_WORKSTATION_API_BASE":
        return model in WORKSTATION_LOCAL
    return model == "auto_router/complexity_router"


def test_only_gpu_routes_are_marked_local():
    # Une route non marquée est coupée : une nouvelle route payante l'est donc par défaut.
    for route in CONFIG["model_list"]:
        marked = bool((route.get("model_info") or {}).get("nabla_local"))
        assert marked == runs_on_gpu(route), route["model_name"]


def test_off_keeps_gpu_routes_with_consistent_chains():
    config = copy.deepcopy(CONFIG)
    removed = FILTER.local_only(config)
    assert {"claude-sonnet-5-5", "coder", "hermes-opus-5-5", "gpt-4.1", "gpt-5.3-codex"} <= set(removed)
    names = {r["model_name"] for r in config["model_list"]}
    assert {"bonsai", "embedding", "workstation-qwen", "fastapi-qwen", "auto"} <= names
    for route in config["model_list"]:
        params = route["litellm_params"]
        assert not params["model"].startswith(("anthropic/", "azure/")), route["model_name"]
        assert "api.openai.com" not in str(params.get("api_base", "")), route["model_name"]
        assert set(params.get("complexity_router_config", {}).get("tiers", {}).values()) <= names
    settings = config["litellm_settings"]
    for key in ("fallbacks", "content_policy_fallbacks"):
        for item in settings.get(key, []):
            for group, targets in item.items():
                assert group in names and set(targets) <= names, (key, group)
    assert set(settings["default_fallbacks"]) <= names
    for target in config["router_settings"]["model_group_alias"].values():
        assert target["model"] in names


def run_filter(tmp_path, mode):
    out, switch = tmp_path / "litellm-config.yaml", tmp_path / "external-llm"
    switch.unlink(missing_ok=True)
    if mode is not None:
        switch.write_text(mode, encoding="utf-8")
    script = ROOT / "apps/litellm/external-llm-filter.py"
    result = subprocess.run([sys.executable, str(script), str(CONFIG_PATH), str(out), str(switch)], capture_output=True, text=True, check=False)
    return result, out


def test_on_or_unset_loads_config_yaml_unchanged(tmp_path):
    for mode in (None, "on", " ON\n"):
        result, out = run_filter(tmp_path, mode)
        assert result.returncode == 0, result.stderr
        head, body = out.read_text(encoding="utf-8").split("\n", 1)
        assert head == "# nabla-external-llm on: config inchangée"
        assert body == CONFIG_PATH.read_text(encoding="utf-8")


def test_off_writes_a_loadable_config_and_states_it(tmp_path):
    result, out = run_filter(tmp_path, "off")
    assert result.returncode == 0, result.stderr
    head = out.read_text(encoding="utf-8").split("\n", 1)[0]
    assert head.startswith("# nabla-external-llm off: ") and "claude-sonnet-5-5" in head
    names = {r["model_name"] for r in yaml.safe_load(out.read_text(encoding="utf-8"))["model_list"]}
    assert "bonsai" in names and "coder" not in names


def test_typo_stops_litellm_instead_of_guessing(tmp_path):
    result, out = run_filter(tmp_path, "of")
    assert result.returncode == 2 and not out.exists()


def test_compose_starts_litellm_on_the_filtered_config():
    service = yaml.safe_load((ROOT / "apps/litellm/compose.yml").read_text(encoding="utf-8"))["services"]["litellm"]
    assert "./external-llm-filter.py:/app/nabla/external-llm-filter.py:ro" in service["volumes"]
    # Hors /mnt/cpool/secrets : seul le CA PostgreSQL peut y être monté (audit_consumers.py).
    assert "/mnt/cpool/litellm/switch:/app/nabla/switch:ro" in service["volumes"]
    script = service["entrypoint"][2]
    assert script.startswith("python3 /app/nabla/external-llm-filter.py /app/config.yaml /tmp/litellm-config.yaml /app/nabla/switch/external-llm && ")
    # Entrypoint de l'image épinglée (v1.112.2 et v1.114.2 : plus de docker/prod_entrypoint.sh) : à revérifier à chaque montée d'image.
    assert script.endswith('exec /app/docker-entrypoint.sh "$$@"')
    assert service["command"][:2] == ["--config", "/tmp/litellm-config.yaml"]


def test_every_route_cap_has_a_budget_alert():
    rules = yaml.safe_load((ROOT / "apps/prometheus/rules/litellm-budget.rules.yml").read_text(encoding="utf-8"))
    rules = [r for g in rules["groups"] for r in g["rules"]]
    caps = {r["labels"]["requested_model"]: r["expr"] for r in rules if r.get("record") == "litellm:route_max_budget_usd:7d"}
    expected = {}
    for route in CONFIG["model_list"]:
        params = route["litellm_params"]
        if "max_budget" in params:
            assert params["budget_duration"] == "7d", route["model_name"]
            expected[route["model_name"]] = f"vector({params['max_budget']})"
    assert caps == expected
    alerts = {r["alert"] for r in rules if "alert" in r}
    assert {"LiteLLMKeyBudgetLow", "LiteLLMKeyBudgetExhausted", "LiteLLMRouteBudgetLow", "LiteLLMRouteBudgetExhausted"} <= alerts
    scrape = (ROOT / "apps/prometheus/prometheus.yml").read_text(encoding="utf-8")
    assert "spend_metric_total)" in scrape


def test_switch_rejects_anything_but_check_off_on():
    script = ROOT / "scripts/truenas/litellm-external-llm.sh"
    for args in ([], ["stop"], ["off", "on"]):
        result = subprocess.run(["bash", str(script), *args], capture_output=True, text=True, check=False)
        assert result.returncode == 2 and "check|off|on" in result.stderr, args


def test_budget_rules_follow_litellm_config():
    # Un plafond changé dans config.yaml suffit : le générateur (hook pre-commit) recopie la valeur.
    spec = importlib.util.spec_from_file_location("sync_budget", ROOT / "scripts/quality/sync-litellm-budget-rules.py")
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    rules_text = sync.RULES.read_text(encoding="utf-8")
    assert sync.render(rules_text, CONFIG_PATH.read_text(encoding="utf-8")) == rules_text
    changed = copy.deepcopy(CONFIG)
    route = next(r for r in changed["model_list"] if r["model_name"] == "coder")
    route["litellm_params"]["max_budget"] = 31
    assert "expr: vector(31)\n        labels:\n          requested_model: coder\n" in sync.render(rules_text, yaml.safe_dump(changed))
    route["litellm_params"]["budget_duration"] = "30d"
    with pytest.raises(SystemExit):
        sync.render(rules_text, yaml.safe_dump(changed))
