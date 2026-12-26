"""Contract: private report leaves and traverse-only shared ancestors."""

import os
from pathlib import Path
import runpy
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class ReportDirectoryTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "scripts/security/prepare-nabla-ops-reports.py"
        self.namespace = runpy.run_path(str(path))
        self.validate = self.namespace["_validate_dir_mode"]

    def test_all_declared_modes_pass_validation(self):
        calls = []

        def validate_dir(path, uid, gid, mode, *, traversal_only=False):
            self.validate(mode, traversal_only=traversal_only)
            calls.append((path.name, uid, gid, mode, traversal_only))

        prepare = self.namespace["prepare_all"]
        with patch.dict(prepare.__globals__, {"prepare_dir": validate_dir}), patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=1000, pw_gid=1000)):
            prepare()

        self.assertIn(("reports", 0, 0, 0o711, True), calls)
        self.assertIn(("fastapi-audit", 0, 999, 0o750, False), calls)
        self.assertIn(("fastapi-ctem", 0, 999, 0o750, False), calls)
        self.assertIn(("scans", 1000, 1000, 0o700, False), calls)

    def test_report_leaves_never_allow_public_read_or_group_write(self):
        for mode in (0o711, 0o755, 0o770, 0o777):
            with self.subTest(mode=oct(mode)), self.assertRaises(ValueError):
                self.validate(mode)
        with self.assertRaises(ValueError):
            self.validate(0o755, traversal_only=True)

    def test_create_and_reopen_with_exact_directory_mode(self):
        prepare = self.namespace["prepare_dir"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for mode in (0o700, 0o750, 0o711):
                path = root / str(mode)
                kwargs = {"traversal_only": mode == 0o711}
                prepare(path, os.getuid(), os.getgid(), mode, **kwargs)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode)
                prepare(path, os.getuid(), os.getgid(), mode, **kwargs)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode)

    def test_does_not_follow_leaf_or_ancestor_symlink(self):
        prepare = self.namespace["prepare_dir"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = root / "target"
            target.mkdir(mode=0o700)
            linked = root / "link"
            linked.symlink_to(target, target_is_directory=True)
            for path in (linked, linked / "child"):
                with self.subTest(path=path), self.assertRaises((OSError, ValueError)):
                    prepare(path, os.getuid(), os.getgid(), 0o750)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o700)
            self.assertFalse((target / "child").exists())

    def test_replacement_during_preparation_does_not_change_symlink_target(self):
        prepare = self.namespace["prepare_dir"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target, original, detached = (root / name for name in ("target", "original", "detached"))
            target.mkdir(mode=0o700)
            chown = os.fchown

            def replace_then_chown(fd, uid, gid):
                original.rename(detached)
                original.symlink_to(target, target_is_directory=True)
                chown(fd, uid, gid)

            with patch("os.fchown", side_effect=replace_then_chown), self.assertRaises(ValueError):
                prepare(original, os.getuid(), os.getgid(), 0o750)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(detached.stat().st_mode), 0o750)

    def test_regular_file_and_nonempty_mismatched_directory_are_refused(self):
        prepare = self.namespace["prepare_dir"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            file = root / "report"
            file.write_text("private", encoding="utf-8")
            original_mode = stat.S_IMODE(file.stat().st_mode)
            with self.assertRaises((OSError, ValueError)):
                prepare(file, os.getuid(), os.getgid(), 0o700)
            self.assertEqual(stat.S_IMODE(file.stat().st_mode), original_mode)
            directory = root / "existing"
            directory.mkdir(mode=0o700)
            (directory / "report").write_text("private", encoding="utf-8")
            with self.assertRaises(ValueError):
                prepare(directory, os.getuid(), os.getgid(), 0o750)
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
