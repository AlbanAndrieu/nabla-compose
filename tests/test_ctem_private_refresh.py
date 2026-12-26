"""Rafraîchissement CTEM privé sous ACL NFSv4 héritées (TrueNAS, 20/12/2026)."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "refresh_ctem", ROOT / "scripts/security/refresh-ctem-private-evidence.py")
refresh = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(refresh)


class PrivateRefreshTests(unittest.TestCase):
    def test_github_output_is_made_private_before_the_dashboard_reads_it(self) -> None:
        seen: dict[str, int] = {}
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "ctem-evidence"

            def execute(args, *, capture=False):
                step = Path(args[1]).name
                if step == "report-github-controls.py":
                    out = Path(args[args.index("--output-dir") + 1]) / "security-controls.json"
                    out.write_text("{}")
                    os.chmod(out, 0o770)  # ce que donnent les ACL héritées du dataset
                if step == "ctem-private-dashboard.py":
                    github = Path(args[args.index("--github-json") + 1])
                    seen["mode"] = stat.S_IMODE(github.stat().st_mode)
                return json.dumps({}).encode() if capture else b""

            # Vrais fichiers (pas de lien) : run() refuse des dépendances absentes.
            tools = Path(directory) / "tools"
            tools.mkdir()
            commands = {}
            for key, path in refresh.COMMANDS.items():
                commands[key] = tools / path.name
                commands[key].write_text("")
            with mock.patch.object(refresh, "DEST", dest), \
                    mock.patch.object(refresh, "ROOT", Path(directory)), \
                    mock.patch.object(refresh, "COMMANDS", commands), \
                    mock.patch.object(refresh.os, "geteuid", return_value=0), \
                    mock.patch.object(refresh.os, "umask"), \
                    mock.patch.object(refresh, "require_private_dir"), \
                    mock.patch.object(refresh, "prepare_layout"), \
                    mock.patch.object(refresh, "publish_fastapi_report"), \
                    mock.patch.object(refresh, "execute", side_effect=execute), \
                    mock.patch.object(refresh.os, "replace"):
                dest.mkdir(mode=0o700)
                refresh.run()
        self.assertEqual(seen["mode"], 0o600)

    def test_new_output_directory_is_forced_to_0700(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "new"
            real_mkdir = Path.mkdir

            def lax_mkdir(self, mode=0o777, parents=False, exist_ok=False):
                real_mkdir(self, mode=0o770, parents=parents, exist_ok=exist_ok)
                os.chmod(self, 0o770)  # le mode demandé est ignoré par l'héritage d'ACL

            with mock.patch.object(Path, "mkdir", lax_mkdir), \
                    mock.patch.object(refresh.Path, "lstat",
                                      lambda self: mock.Mock(st_mode=os.stat(self).st_mode, st_uid=0)):
                refresh.require_private_dir(target)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
