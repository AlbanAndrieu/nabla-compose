"""catalog-info.yaml est la seule autorité de l'état opérationnel.

Remplace le contrôle de cohérence ajouté par #597 : le doublon x-nabla.status
ayant disparu, il ne doit plus réapparaître dans aucun fichier Compose suivi.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from nabla_ops.compose_paths import tracked_compose_paths  # noqa: E402


def test_no_compose_file_declares_x_nabla_status() -> None:
    offenders: list[str] = []
    for relative in tracked_compose_paths(ROOT):
        document = yaml.safe_load((ROOT / relative).read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            continue
        top = document.get("x-nabla") or {}
        for node in top.get("nodes") or []:
            if isinstance(node, dict) and "status" in node:
                offenders.append(f"{relative}:x-nabla.nodes[{node.get('id')}]")
        for name, body in (document.get("services") or {}).items():
            if isinstance(body, dict) and "status" in (body.get("x-nabla") or {}):
                offenders.append(f"{relative}:{name}")
    assert not offenders, offenders


def test_no_x_nabla_relation_copies_a_backstage_dependency() -> None:
    """spec.dependsOn est l'autorité : le générateur en dérive la relation."""
    import json
    import subprocess

    report = json.loads(subprocess.run(
        [sys.executable, str(ROOT / "scripts/audit-service-catalog-v2-parity.py"), "--json"],
        check=True, capture_output=True, text=True,
    ).stdout)
    assert report["compatibilityRelationDebt"] == []
