"""L'extension CrowdSec de Traefik se charge sans Internet (panne du 30/12/2026)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/install-traefik-bouncer-plugin.sh"


def test_traefik_never_downloads_a_plugin_at_startup() -> None:
    compose = yaml.safe_load((ROOT / "apps/traefik/compose.yml").read_text(encoding="utf-8"))
    traefik = compose["services"]["traefik"]
    assert not [arg for arg in traefik["command"] if arg.startswith("--experimental.plugins.")]
    module = next(arg for arg in traefik["command"] if arg.startswith("--experimental.localplugins.bouncer.modulename="))
    script = SCRIPT.read_text(encoding="utf-8")
    assert f"MODULE={module.split('=', 1)[1]}\n" in script
    assert "/mnt/cpool/traefik/plugins-local:/plugins-local:ro" in traefik["volumes"]


def test_an_archive_with_another_checksum_is_not_installed(tmp_path: Path) -> None:
    archive = tmp_path / "plugin.tgz"
    archive.write_bytes(b"autre contenu")
    root = tmp_path / "plugins"
    env = {**os.environ, "TRAEFIK_PLUGINS_ROOT": str(root), "TRAEFIK_PLUGIN_URL": archive.as_uri()}
    apply = subprocess.run(["bash", str(SCRIPT), "apply"], env=env, capture_output=True, text=True, check=False)
    assert apply.returncode != 0
    assert not list(root.rglob(".traefik.yml")) and not list(root.glob("tmp.*"))
    assert subprocess.run(["bash", str(SCRIPT), "check"], env=env, capture_output=True, check=False).returncode == 1
