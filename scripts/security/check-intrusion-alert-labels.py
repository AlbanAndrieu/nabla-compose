#!/usr/bin/env python3
"""Contrôle hors ligne des libellés obligatoires des alertes de sécurité.

OpenSpec define-intrusion-alerting, tâche 2.1 : toute règle `scope: security`
(Prometheus, ruler Loki TrueNAS, ruler Loki Kubara) porte
- `intrusion_state` parmi TENTATIVE, INTRUSION_PROBABLE, VISIBILITE_PERDUE ;
  INTRUSION_CONFIRMEE est une qualification humaine, jamais automatique ;
- `asset` non vide, l'actif que la notification groupe et nomme ;
- l'annotation `runbook_url` (fiche de réponse) dès que l'état est
  INTRUSION_PROBABLE, seule alerte immédiate.
La règle elle-même est `alertname`, toujours présent. Sortie : une ligne par écart, code 1.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
AUTOMATIC_STATES = {"TENTATIVE", "INTRUSION_PROBABLE", "VISIBILITE_PERDUE"}


def rule_groups(path: Path) -> list[dict]:
    """Groupes d'un fichier de règles, ou d'un ConfigMap de règles Loki (clé data)."""
    groups = []
    for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
        if not isinstance(doc, dict):
            continue
        if doc.get("kind") == "ConfigMap":
            for text in (doc.get("data") or {}).values():
                groups += (yaml.safe_load(text) or {}).get("groups") or []
        else:
            groups += doc.get("groups") or []
    return groups


def rule_files(root: Path = ROOT) -> list[Path]:
    return sorted([
        *(root / "apps/prometheus/rules").glob("*.rules.yml"),
        *(root / "apps/grafana/config/loki-rules").glob("*.yml"),
        *root.glob("kubernetes/*/loki-rules.yaml"),
    ])


def violations(rule: dict) -> list[str]:
    labels = rule.get("labels") or {}
    if "alert" not in rule or labels.get("scope") != "security":
        return []
    name, state, errors = rule["alert"], labels.get("intrusion_state"), []
    if state not in AUTOMATIC_STATES:
        errors.append(f"{name}: intrusion_state {state!r} hors de {sorted(AUTOMATIC_STATES)}")
    if not str(labels.get("asset") or "").strip():
        errors.append(f"{name}: asset manquant")
    if state == "INTRUSION_PROBABLE" and not (rule.get("annotations") or {}).get("runbook_url"):
        errors.append(f"{name}: INTRUSION_PROBABLE sans annotation runbook_url")
    return errors


def check(paths: list[Path]) -> list[str]:
    return [f"{p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}: {e}"
            for p in paths for g in rule_groups(p) for r in g.get("rules") or [] for e in violations(r)]


def main() -> int:
    errors = check(rule_files())
    print("\n".join(errors) or "✅ libellés des alertes de sécurité conformes")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
