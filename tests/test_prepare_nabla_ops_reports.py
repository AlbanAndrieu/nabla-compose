"""Contract: private report leaves and traverse-only shared ancestors."""

from pathlib import Path
import runpy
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
        with patch.dict(prepare.__globals__, {"prepare_dir": validate_dir}), patch(
            "pwd.getpwnam", return_value=SimpleNamespace(pw_uid=1000, pw_gid=1000)
        ):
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


if __name__ == "__main__":
    unittest.main()
