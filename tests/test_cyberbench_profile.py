"""Profil CyberBench inerte : aucun appel réseau ni création de clé."""
import copy
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cyberbench_profile", ROOT / "scripts/cyberbench/profile.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
PROFILE = json.loads((ROOT / "config/litellm/cyberbench-profile.example.json").read_text())


def test_profile_is_disabled_scoped_and_not_in_production():
    MODULE.validate(PROFILE)
    live = yaml.safe_load((ROOT / "apps/litellm/config.yaml").read_text())
    aliases = {route["model_name"] for route in PROFILE["model_list"]}
    assert aliases.isdisjoint(route["model_name"] for route in live["model_list"])
    keys = json.loads((ROOT / "config/litellm/app-keys.json").read_text())["keys"]
    assert all(aliases.isdisjoint(key["models"]) for key in keys)
    assert MODULE.admission(PROFILE) == "NOT_RUN:PROFIL_DESACTIVE"


@pytest.mark.parametrize("mutation", [
    lambda p: p.update(enabled=True),
    lambda p: p["key"].update(models=["coder"]),
    lambda p: p["key"].update(max_parallel_requests=2),
    lambda p: p["key"].update(max_budget=float("nan")),
    lambda p: p["key"].update(rpm_limit=0),
    lambda p: p["limits"].update(max_runs=0),
    lambda p: p["limits"].update(max_tokens=True),
    lambda p: p["model_list"][0]["litellm_params"].update(api_base="https://api.openai.com/v1"),
    lambda p: p["model_list"][0]["litellm_params"].update(api_key="os.environ/LITELLM_IDE_API_KEY"),
    lambda p: p["model_list"][0]["litellm_params"].update(extra_body={"disable_fallbacks": False}),
    lambda p: p["litellm_settings"].update(default_fallbacks=["coder"]),
    lambda p: p["litellm_settings"].update(fallbacks=[{"mist-8b": ["gpt-6-astra"]}]),
    lambda p: p["model_list"][0].update(model_name="other"),
])
def test_invalid_profiles_are_refused(mutation):
    profile = copy.deepcopy(PROFILE)
    mutation(profile)
    with pytest.raises(ValueError):
        MODULE.validate(profile)
