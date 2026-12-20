#!/usr/bin/env python3
"""Coupe les LLM externes de LiteLLM au démarrage du conteneur quand l'interrupteur est sur off.

Appelé par l'entrypoint (apps/litellm/compose.yml) avant LiteLLM : écrit la config que
LiteLLM charge. Usage : external-llm-filter.py SOURCE DESTINATION FICHIER_INTERRUPTEUR.
« off » garde les seules routes `model_info.nabla_local: true` (GPU de la workstation),
retire les autres des chaînes de fallback et ramène les paliers du routeur `auto` sur son
modèle par défaut. « on » ou fichier absent : copie conforme.
Interrupteur : scripts/truenas/litellm-external-llm.sh check|off|on.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml

FALLBACK_KEYS = ("fallbacks", "content_policy_fallbacks", "context_window_fallbacks")


def add_strix_pentest(config: dict) -> None:
    """Add the dedicated, externally billed route only after explicit opt-in."""
    if not os.environ.get("LITELLM_STRIX_WORKSTATION_API_KEY", "").strip():
        raise ValueError("Strix upstream credential is missing")
    if any(route["model_name"] == "pentest" for route in config["model_list"]):
        raise ValueError("Strix pentest model already exists")
    if "pentest" in (config.get("router_settings", {}).get("model_group_alias") or {}):
        raise ValueError("Strix pentest alias already exists")
    config["model_list"].append(
        {
            "model_name": "pentest",
            "litellm_params": {
                "model": "openai/gpt-5.6",
                "api_base": "os.environ/LITELLM_WORKSTATION_API_BASE",
                "api_key": "os.environ/LITELLM_STRIX_WORKSTATION_API_KEY",
                "request_timeout": 300,
                "stream_ttft_timeout": 90,
            },
            "model_info": {"mode": "chat", "supports_function_calling": True},
        }
    )
    settings = config.setdefault("litellm_settings", {})
    for key in FALLBACK_KEYS:
        entries = settings.setdefault(key, [])
        if any("pentest" in entry or any("pentest" in targets for targets in entry.values()) for entry in entries):
            raise ValueError("Unexpected Strix fallback")
        entries.append({"pentest": []})
    if "pentest" in settings.get("default_fallbacks", []):
        raise ValueError("Unexpected Strix default fallback")


def local_only(config: dict) -> list[str]:
    """Retire de `config` (en place) les routes externes ; renvoie leurs noms."""
    removed = sorted({r["model_name"] for r in config["model_list"] if not (r.get("model_info") or {}).get("nabla_local")})
    config["model_list"] = [r for r in config["model_list"] if r["model_name"] not in removed]
    names = {r["model_name"] for r in config["model_list"]}
    settings = config.get("litellm_settings") or {}
    for key in FALLBACK_KEYS:
        if key in settings:
            settings[key] = [{k: [t for t in v if t in names]} for item in settings[key] for k, v in item.items() if k in names]
    if "default_fallbacks" in settings:
        settings["default_fallbacks"] = [t for t in settings["default_fallbacks"] if t in names]
    for route in config["model_list"]:
        params = route["litellm_params"]
        if "complexity_router_config" in params:
            tiers = params["complexity_router_config"]["tiers"]
            default = params["complexity_router_default_model"]
            params["complexity_router_config"]["tiers"] = {tier: m if m in names else default for tier, m in tiers.items()}
    aliases = (config.get("router_settings") or {}).get("model_group_alias") or {}
    for alias, target in list(aliases.items()):
        if (target.get("model") if isinstance(target, dict) else target) not in names:
            del aliases[alias]
    return removed


def main(argv: list[str]) -> int:
    src, dst, switch = argv
    switch_path = Path(switch)
    mode = switch_path.read_text(encoding="utf-8").strip().lower() if switch_path.is_file() else "on"
    with open(src, encoding="utf-8") as handle:
        text = handle.read()
    if mode == "on":
        enabled = os.environ.get("LITELLM_STRIX_PENTEST_ENABLED", "NO")
        if enabled == "YES":
            config = yaml.safe_load(text)
            try:
                add_strix_pentest(config)
            except ValueError as exc:
                print(f"nabla-external-llm: {exc}", file=sys.stderr)
                return 2
            state = "on: Strix pentest activé"
            body = yaml.safe_dump(config, sort_keys=False, allow_unicode=True)
        elif enabled == "NO":
            state, body = "on: config inchangée", text
        else:
            print("nabla-external-llm: Strix opt-in must be YES or NO", file=sys.stderr)
            return 2
    elif mode == "off":
        config = yaml.safe_load(text)
        removed = local_only(config)
        state = f"off: {len(removed)} routes externes retirées ({', '.join(removed)})"
        body = yaml.safe_dump(config, sort_keys=False, allow_unicode=True)
    else:
        # Une faute de frappe ne doit ni rouvrir ni couper en silence : LiteLLM ne démarre pas.
        print(f"nabla-external-llm: {switch} contient {mode!r}, attendu on|off", file=sys.stderr)
        return 2
    with open(dst, "w", encoding="utf-8") as handle:
        # Première ligne relue par `litellm-external-llm.sh check`.
        handle.write(f"# nabla-external-llm {state}\n{body}")
    print(f"nabla-external-llm {state}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
