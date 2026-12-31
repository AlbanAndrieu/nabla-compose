#!/usr/bin/env python3
"""Valider le profil de préparation CB-02 sans réseau, secret ni activation."""

import argparse
import json
from pathlib import Path

ALIASES = {"mist-8b", "foundation-sec-instruct", "foundation-sec-reasoning"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def bounded(value, maximum):
    return type(value) is int and 0 < value <= maximum


def validate(profile):
    require(profile.get("version") == 1 and profile.get("enabled") is False,
            "Profil de préparation uniquement : activation refusée")
    require(profile.get("status") == "proposed-not-provisioned", "Statut non reçu requis")
    routes = profile.get("routes", [])
    require(len(routes) == 3 and {r.get("model_name") for r in routes} == ALIASES,
            "Trois alias 8B explicites requis")
    for route in routes:
        params = route["litellm_params"]
        require(params == {
            "model": "openai/" + route["model_name"],
            "api_base": "os.environ/LITELLM_WORKSTATION_API_BASE",
            "api_key": "os.environ/CYBERBENCH_WORKSTATION_API_KEY",
            "max_tokens": 512, "timeout": 60, "extra_body": {"disable_fallbacks": True},
        }, "Route locale bornée sans fallback requise")
        info = route["model_info"]
        require(info == {"parameters_billion": 8, "capacity_receipt": None,
                         "license_receipt": None, "revision_receipt": None},
                "Modèle 8B proposé, aucune réception implicite")
    key = profile["key"]
    require(key == {
        "key_alias": "cyberbench-local-test", "models": key.get("models"),
        "rpm_limit": 2, "tpm_limit": 4096, "max_parallel_requests": 1,
        "max_budget": 1, "budget_duration": "7d",
        "metadata": {"disable_fallbacks": True, "purpose": "cyberbench-synthetic-only"},
    } and len(key.get("models", [])) == 3 and set(key["models"]) == ALIASES,
        "Clé de test dédiée, scope exact et quotas requis")
    limits = profile["limits"]
    require(set(limits) == {"max_runs", "context_tokens", "max_loaded_models"}
            and bounded(limits["max_runs"], 3) and bounded(limits["context_tokens"], 2048)
            and type(limits["max_loaded_models"]) is int and limits["max_loaded_models"] == 1,
            "Nombre de runs/contexte/concurrence hors limites")
    settings = profile["litellm_settings"]
    require(settings == {"fallbacks": settings.get("fallbacks"), "default_fallbacks": [],
                         "num_retries": 0, "disable_message_logging": True},
            "Aucun fallback global, retry ou contenu journalisé")
    require(len(settings["fallbacks"]) == 3
            and {k: v for row in settings["fallbacks"] for k, v in row.items()}
            == {alias: [] for alias in ALIASES}, "Chaînes de fallback vides requises")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    args = parser.parse_args(argv)
    try:
        validate(json.loads(args.profile.read_text(encoding="utf-8")))
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f"REFUS : {error}")
        return 2
    print("Profil désactivé conforme ; capacité, licence, clé et runtime NOT_RUN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
