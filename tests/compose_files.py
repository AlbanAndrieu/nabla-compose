"""Fichiers Compose des Apps, limités à ceux que suit le dépôt.

Un sous-module initialisé en local (apps/reactive, apps/openclaw) apporte son propre
compose.yml : il n'est ni déployé ni vu par la CI, et faisait échouer la porte locale.
"""

from __future__ import annotations

from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def tracked_compose_files() -> list[Path]:
    names = subprocess.run(["git", "ls-files", "-z", "--", "apps/*/compose.yml"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.split("\0")
    return sorted(ROOT / name for name in names if name.count("/") == 2)
