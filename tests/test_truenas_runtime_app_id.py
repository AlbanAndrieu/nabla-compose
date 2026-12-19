"""H17 (19/12/2026) : une App TrueNAS arrêtée n'expose plus de conteneur.

Sans appId, le rapprochement par containerService échoue et le service passe
declared_only au lieu de STOPPED. Les Apps relevées par app.query le 19/12
gardent donc leur identité TrueNAS exacte dans chaque liaison truenas-app.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
# Dossier apps/<dossier> -> id de l'App TrueNAS (app.query du 19/12).
# homeassistant n'y figure plus : le composant est porté par la VM haos (H19),
# l'App home-assistant arrêtée ne sert qu'au retour arrière.
STOPPED_APPS = {
    "akvorado": "akvorado",
    "clamav": "clamav",
    "clickhouse": "clickhouse",
    "langfuse": "langfuse",
    "lidarr": "lidarr",
    "mongo": "mongo",
    "ollama": "ollama",
    "sentry": "sentry",
    "sentry-clickhouse": "sentry-clickhouse",
}


def _bindings(folder: str) -> list[dict]:
    compose = yaml.safe_load((ROOT / "apps" / folder / "compose.yml").read_text(encoding="utf-8"))
    runtimes = [((svc or {}).get("x-nabla") or {}).get("runtime") or {} for svc in compose["services"].values()]
    return [r for r in runtimes if r.get("provider") == "truenas-app"]


@pytest.mark.parametrize(("folder", "app_id"), sorted(STOPPED_APPS.items()))
def test_stopped_truenas_apps_keep_their_exact_app_id(folder: str, app_id: str) -> None:
    bindings = _bindings(folder)
    assert bindings, folder
    assert {b.get("appId") for b in bindings} == {app_id}
