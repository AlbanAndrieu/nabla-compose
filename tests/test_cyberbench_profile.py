"""Contrat hors ligne du profil CyberBench, jamais chargé par LiteLLM."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cyberbench_profile", ROOT / "scripts/testing/cyberbench-profile.py")
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
PROFILE = ROOT / "config/litellm/cyberbench-policy.example.json"


def test_profile_disabled_scoped_and_local():
    profile = json.loads(PROFILE.read_text())
    MODULE.validate(profile)
    assert profile["enabled"] is False
    assert set(profile["key"]["models"]) == {"mist-8b", "foundation-sec-instruct", "foundation-sec-reasoning"}
    assert not set(profile["key"]["models"]) & {"coder", "support"}
    assert "cyberbench-policy" not in (ROOT / "apps/litellm/config.yaml").read_text()


@pytest.mark.parametrize("mutation", [
    lambda p: p.update(enabled=True),
    lambda p: p["key"]["models"].append("coder"),
    lambda p: p["routes"][0]["litellm_params"].update(api_base="https://api.openai.com/v1"),
    lambda p: p["routes"][0]["litellm_params"].update(model="openai/gpt-6-astra"),
    lambda p: p["routes"][0]["litellm_params"]["extra_body"].update(disable_fallbacks=False),
    lambda p: p["limits"].update(max_runs=0),
    lambda p: p["limits"].update(max_runs=True),
    lambda p: p["key"].update(max_parallel_requests=2),
    lambda p: p["key"].update(max_budget=0),
    lambda p: p["litellm_settings"].update(default_fallbacks=["coder"]),
    lambda p: p["routes"][0]["model_info"].update(parameters_billion=27),
])
def test_invalid_profile_is_refused(mutation):
    profile = copy.deepcopy(json.loads(PROFILE.read_text()))
    mutation(profile)
    with pytest.raises(ValueError):
        MODULE.validate(profile)


def test_check_never_claims_runtime_acceptance(capsys):
    assert MODULE.main([str(PROFILE)]) == 0
    output = capsys.readouterr().out
    assert "NOT_RUN" in output and "désactivé" in output
