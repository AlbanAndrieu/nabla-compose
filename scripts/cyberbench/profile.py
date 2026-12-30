#!/usr/bin/env python3
"""Valider le profil CyberBench proposé, sans activation, secret ni réseau."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ALIASES = {"mist-8b", "foundation-sec-instruct", "foundation-sec-reasoning"}


def require(condition, reason):
    """Refuser avec un code fixe, sans exposer la configuration fournie."""
    if not condition:
        raise ValueError(reason)


def validate(profile):
    """Contrat de préparation uniquement ; ne vaut pas admission runtime."""
    require(profile.get("enabled") is False, "PROFIL_DOIT_RESTER_DESACTIVE")
    key = profile["key"]
    require(key["key_alias"] == "cyberbench-local-test", "CLE_NON_ISOLEE")
    require(set(key["models"]) == ALIASES, "SCOPE_INVALIDE")
    require(type(key["max_parallel_requests"]) is int and key["max_parallel_requests"] == 1, "CONCURRENCE_INVALIDE")
    budget = key["max_budget"]
    require(type(budget) in (int, float) and math.isfinite(budget) and 0 < budget <= 1, "BUDGET_INVALIDE")
    require(key["budget_duration"] == "7d", "BUDGET_INVALIDE")
    for name, maximum in (("rpm_limit", 6), ("tpm_limit", 12000)):
        value = key[name]
        require(type(value) is int and 0 < value <= maximum, "QUOTA_INVALIDE")
    for name, maximum in (("max_runs", 10), ("max_tokens", 512), ("context_tokens", 2048), ("timeout_seconds", 60)):
        value = profile["limits"][name]
        require(type(value) is int and 0 < value <= maximum, "LIMITE_INVALIDE")
    routes = profile["model_list"]
    require(len(routes) == len(ALIASES) and {r["model_name"] for r in routes} == ALIASES, "ALIAS_INVALIDE")
    for route in routes:
        params = route["litellm_params"]
        require(params == {
            "model": "openai/" + route["model_name"],
            "api_base": "os.environ/LITELLM_WORKSTATION_API_BASE",
            "api_key": "os.environ/CYBERBENCH_WORKSTATION_TEST_KEY",
            "max_tokens": profile["limits"]["max_tokens"],
            "timeout": profile["limits"]["timeout_seconds"],
            "extra_body": {"disable_fallbacks": True},
        }, "ROUTE_NON_LOCALE_OU_NON_BORNEE")
    settings = profile["litellm_settings"]
    require(settings == {"fallbacks": [{alias: []} for alias in sorted(ALIASES)],
                         "default_fallbacks": [], "num_retries": 0}, "FALLBACK_INTERDIT")


def admission(profile):
    """Aucune branche ne permet un lancement : la recette CB-03 reste requise."""
    validate(profile)
    return "NOT_RUN:PROFIL_DESACTIVE"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    args = parser.parse_args()
    try:
        result = admission(json.loads(args.profile.read_text(encoding="utf-8")))
    except (ValueError, KeyError, TypeError, OSError):
        print("PROFILE=FAIL")
        return 2
    print("PROFILE=PASS " + result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
