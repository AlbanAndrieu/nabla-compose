"""Groupe IDE unique (propriétaire, 20/12) : OpenCode, OpenHands et bababou-bb10 partagent un périmètre.

La clé NABLA_FREE de gpt-5.3-codex (groupe `coder`) s'épuise vite : le routeur passe alors à
Astra. Avec `enforce_fallback_model_access`, une clé dont le périmètre ne couvre pas Astra saute
directement à gpt-4.1 ; c'était le cas d'OpenCode et d'OpenHands en service le 20/12.
"""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "apps/litellm/config.yaml").read_text(encoding="utf-8"))
FALLBACKS = {k: v for entry in CONFIG["litellm_settings"]["fallbacks"] for k, v in entry.items()}
IDE_SCOPE = ["coder", "coder-small", "gpt-6-astra", "gpt-4.1", "gpt-4.1-code"]


def ide_keys() -> dict[str, list[str]]:
    """Périmètre déclaré de chaque clé du groupe IDE, quel que soit son fichier de déclaration."""
    keys = {}
    for name in ("workstation-ide-keys.json", "bababou-agent-keys.json"):
        for key in json.loads((ROOT / "config/litellm" / name).read_text(encoding="utf-8"))["keys"]:
            keys[key["proposal"]["key_alias"]] = key["proposal"]["models"]
    for key in json.loads((ROOT / "config/litellm/app-keys.json").read_text(encoding="utf-8"))["keys"]:
        if key["alias"] == "openhands":
            keys["openhands"] = key["models"]
    return keys


def test_every_ide_key_declares_the_same_scope() -> None:
    assert ide_keys() == {alias: IDE_SCOPE for alias in ("opencode-nabla", "openhands", "bababou-bb10")}


def test_the_scope_covers_the_whole_coder_chain_with_astra_first() -> None:
    # Codex NABLA_FREE épuisé : Astra d'abord, puis gpt-4.1-code, puis le petit modèle, jamais bonsai (23/12).
    assert FALLBACKS["coder"][0] == "gpt-6-astra"
    assert set(FALLBACKS["coder"]) | set(FALLBACKS["coder-small"]) | {"coder"} <= set(IDE_SCOPE)
