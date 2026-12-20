"""Réglages LiteLLM 1.114 repris de la Workstation (20/12/2026)."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "apps/litellm/config.yaml").read_text(encoding="utf-8"))
# Qwen de la Workstation : chargement du modèle local lent, pas de délai de premier jeton.
NO_TTFT = {"workstation-qwen", "fastapi-qwen"}


def remote_chat_routes():
    for route in CONFIG["model_list"]:
        params = route.get("litellm_params") or {}
        model = str(params.get("model", ""))
        if (route.get("model_info") or {}).get("mode") == "chat" and not model.startswith(("ollama", "auto_router")):
            yield route["model_name"], params


def test_every_remote_chat_route_bounds_its_first_token():
    # #55735 : un flux muet (relais Claude sans réponse le 20/12) bascule sur le repli au lieu d'attendre request_timeout.
    missing, inverted = [], []
    for name, params in remote_chat_routes():
        if name in NO_TTFT:
            continue
        ttft = params.get("stream_ttft_timeout")
        if not ttft:
            missing.append(name)
        elif ttft >= params.get("request_timeout", 600):
            inverted.append(name)
    assert not missing, f"stream_ttft_timeout absent : {missing}"
    assert not inverted, f"stream_ttft_timeout >= request_timeout : {inverted}"


def test_spend_stays_on_the_spend_logs_ledger():
    # #58604 : sans le drapeau, budgets, alertes et pr-scorecard perdent les requêtes du proxy Python.
    assert CONFIG["general_settings"]["use_spend_logs_ledger"] is True


def test_image_is_the_pinned_workstation_release():
    service = yaml.safe_load((ROOT / "apps/litellm/compose.yml").read_text(encoding="utf-8"))["services"]["litellm"]
    assert service["image"] == ("ghcr.io/berriai/litellm:v1.114.2@sha256:"
                                "bbd6a42197374609fba9da8ca2e4a48d96cae2c60662d94ecd4627fe3481bec3")
