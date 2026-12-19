"""`with-vercel-token.sh` : le jeton atteint la commande fille par l'environnement seulement.

Un faux `bw` en tête de PATH remplace Vaultwarden : aucun secret réel, aucun réseau.
"""

import json
import os
import stat
import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/infra/with-vercel-token.sh"
SECRET = "not-a-real-vercel-token"


def _fake_bw(tmp_path: Path, fields: list[dict]) -> dict:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    bw = bindir / "bw"
    bw.write_text(
        textwrap.dedent(
            f"""\
            #!/usr/bin/env bash
            echo "$*" >> {tmp_path}/bw-argv
            printf '%s' '{json.dumps({"fields": fields})}'
            """
        )
    )
    bw.chmod(bw.stat().st_mode | stat.S_IEXEC)
    return {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}"}


def _run(env: dict, *command: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(SCRIPT), *command], env=env, capture_output=True, text=True, check=False
    )


def test_token_reaches_child_environment_only(tmp_path):
    env = _fake_bw(tmp_path, [{"name": "VERCEL_TOKEN", "value": SECRET}])
    result = _run(env, "sh", "-c", 'test "$VERCEL_API_TOKEN" = "' + SECRET + '" && echo ok')
    assert result.returncode == 0 and result.stdout.strip() == "ok"
    # Ni dans les arguments de bw, ni dans la sortie d'erreur.
    assert SECRET not in (tmp_path / "bw-argv").read_text()
    assert SECRET not in result.stderr


def test_missing_field_fails_closed_without_running_the_command(tmp_path):
    env = _fake_bw(tmp_path, [{"name": "AUTRE", "value": "x"}])
    marker = tmp_path / "ran"
    result = _run(env, "touch", str(marker))
    assert result.returncode == 1
    assert not marker.exists()
    assert "introuvable" in result.stderr


def test_usage_without_command_is_refused(tmp_path):
    result = _run(_fake_bw(tmp_path, []))
    assert result.returncode == 2
