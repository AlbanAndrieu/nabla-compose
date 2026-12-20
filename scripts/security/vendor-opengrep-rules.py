#!/usr/bin/env python3
"""Régénère config/security/opengrep/rules.yml depuis un clone local d'opengrep-rules.

Reproductible et hors ligne : le clone doit être exactement au commit épinglé
dans config/security/opengrep-pins.json. Seules les règles `metadata.category:
security` et `severity: ERROR` des répertoires retenus sont gardées (le cron
n'importe que le niveau SARIF `error` : scanner le reste ne servirait à rien) ; les identifiants prennent le
chemin du répertoire en préfixe (comme le registre), pour éviter les collisions
entre langages. Aucune règle n'est récupérée à distance à l'exécution du cron.

  uv run python scripts/security/vendor-opengrep-rules.py --source /chemin/opengrep-rules --check
  uv run python scripts/security/vendor-opengrep-rules.py --source /chemin/opengrep-rules --write
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[2]
PINS = ROOT / "config/security/opengrep-pins.json"
SELECTION = ("python", "javascript", "typescript", "dockerfile", "bash", "yaml/github-actions", "generic/secrets")
# Leur motif littéral (en-tête de clé privée, URL d'exemple de webhook Slack) déclenche
# les hooks detect-private-key et Betterleaks de ce dépôt ; ces secrets restent couverts
# par ces mêmes hooks dans chaque dépôt scanné.
EXCLUDED = frozenset({"generic.secrets.security.detected-private-key",
                      "generic.secrets.security.detected-pgp-private-key-block",
                      "generic.secrets.security.detected-slack-webhook"})
HEADER = (
    "# Généré par scripts/security/vendor-opengrep-rules.py ; ne pas éditer à la main.\n"
    "# Source : {source} @ {commit}\n"
    "# Licence : LGPL 2.1 + Commons Clause (semgrep-rules), voir LICENSE à côté de ce fichier.\n"
)


def collect(source: Path) -> list[dict]:
    rules: dict[str, dict] = {}
    for top in SELECTION:
        for path in sorted((source / top).rglob("*")):
            # Les cibles de test des règles YAML s'appellent *.test.yaml : ce sont des fixtures.
            if path.suffix not in (".yaml", ".yml") or ".test." in path.name or not path.is_file():
                continue
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(document, dict) or not isinstance(document.get("rules"), list):
                continue
            prefix = ".".join(path.parent.relative_to(source).parts)
            for rule in document["rules"]:
                metadata = rule.get("metadata") if isinstance(rule, dict) else None
                if (not isinstance(metadata, dict) or metadata.get("category") != "security"
                        or rule.get("severity") != "ERROR"):
                    continue
                ident = f"{prefix}.{rule['id']}"
                if ident in EXCLUDED:
                    continue
                if ident in rules:
                    raise ValueError(f"duplicate rule id {ident}")
                rules[ident] = {**rule, "id": ident}
    if not rules:
        raise ValueError("no security rule selected")
    return [rules[key] for key in sorted(rules)]


def render(source: Path, pins: dict) -> tuple[bytes, int]:
    commit = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if commit != pins["rules"]["commit"]:
        raise SystemExit(f"REJECTED: clone at {commit}, pinned {pins['rules']['commit']}")
    if subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip():
        raise SystemExit("REJECTED: rules clone is dirty")
    rules = collect(source)
    body = yaml.safe_dump({"rules": rules}, sort_keys=True, allow_unicode=False, width=120)
    return (HEADER.format(source=pins["rules"]["source"], commit=commit) + body).encode(), len(rules)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    data, count = render(args.source.resolve(), pins)
    target = ROOT / pins["rules"]["path"]
    digest = hashlib.sha256(data).hexdigest()
    if args.write:
        target.write_bytes(data)
        pins["rules"]["sha256"] = digest
        PINS.write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
    elif not target.is_file() or target.read_bytes() != data or pins["rules"]["sha256"] != digest:
        print(f"DRIFT: {target.relative_to(ROOT)} differs from the pinned corpus (expected {digest})")
        return 1
    print(f"OK: {count} rules sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
