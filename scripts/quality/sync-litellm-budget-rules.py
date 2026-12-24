#!/usr/bin/env python3
"""Recopie les plafonds des routes LiteLLM dans les règles Prometheus.

`apps/litellm/config.yaml` est la seule source : chaque route qui porte
`max_budget` (fenêtre `budget_duration: 7d`) devient un enregistrement
`litellm:route_max_budget_usd:7d` entre les marqueurs BEGIN/END de
`apps/prometheus/rules/litellm-budget.rules.yml`. Sans option, le fichier de
règles est réécrit ; `--check` échoue (code 1) s'il n'est pas à jour.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "apps/litellm/config.yaml"
RULES = ROOT / "apps/prometheus/rules/litellm-budget.rules.yml"
BEGIN = "      # BEGIN généré par scripts/quality/sync-litellm-budget-rules.py depuis apps/litellm/config.yaml : ne pas éditer\n"
END = "      # END généré\n"


def caps(config_text: str) -> list[tuple[str, int | float]]:
    """Plafonds (route, USD) dans l'ordre de config.yaml."""
    out = []
    for route in yaml.safe_load(config_text)["model_list"]:
        params = route.get("litellm_params") or {}
        if "max_budget" not in params:
            continue
        # L'enregistrement et les alertes raisonnent sur 7 jours glissants.
        if params.get("budget_duration") != "7d":
            raise SystemExit(f"{route['model_name']}: budget_duration doit valoir 7d (lu : {params.get('budget_duration')!r})")
        out.append((route["model_name"], params["max_budget"]))
    return out


def render(rules_text: str, config_text: str) -> str:
    head, sep, rest = rules_text.partition(BEGIN)
    _, sep2, tail = rest.partition(END)
    if not sep or not sep2:
        raise SystemExit(f"{RULES.relative_to(ROOT)}: marqueurs BEGIN/END absents")
    block = "".join(
        f"      - record: litellm:route_max_budget_usd:7d\n        expr: vector({usd})\n        labels:\n          requested_model: {name}\n"
        for name, usd in caps(config_text)
    )
    return head + BEGIN + block + END + tail


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="échoue si les règles ne sont pas à jour")
    args = parser.parse_args()
    current = RULES.read_text(encoding="utf-8")
    wanted = render(current, CONFIG.read_text(encoding="utf-8"))
    if wanted == current:
        return 0
    if args.check:
        print(f"{RULES.relative_to(ROOT)} n'est pas à jour : python3 {Path(__file__).relative_to(ROOT)}", file=sys.stderr)
        return 1
    RULES.write_text(wanted, encoding="utf-8")
    print(f"{RULES.relative_to(ROOT)} mis à jour depuis {CONFIG.relative_to(ROOT)}")
    return 1  # pre-commit : un fichier modifié fait échouer le hook, comme les autres correcteurs


if __name__ == "__main__":
    sys.exit(main())
