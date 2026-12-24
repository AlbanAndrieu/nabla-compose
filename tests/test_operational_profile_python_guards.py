"""All legacy Python CLI admission paths deny before the first operation."""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest
import unittest.mock as mock
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/truenas"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def denied():
    raise RuntimeError("synthetic managed state")
    yield  # pragma: no cover


class PythonGuardTests(unittest.TestCase):
    def test_denial_precedes_runtime_operation(self):
        cases = (
            ("redeploy-impacted-apps", ["--from", "HEAD", "--apply"], "run", 2),
            ("resume-stopped-talos-vms", ["--start"], "run", 2),
            ("resume-stopped-talos-vms", ["--stop"], "run", 2),
            ("deploy-homeassistant-os", ["--apply"], "apply", 1),
            ("deploy-homeassistant-os", ["--park"], "park", 1),
            ("prepare-talos-factory-worker", ["--apply"], "midclt", 2),
            ("reconcile-cron-jobs", ["--apply"], "apply", None),
            ("reconcile-night-window-cron", ["--apply"], "register_jobs", None),
            ("reconcile-fastapi-apprise-alert-cron", ["--apply"], "register_job", None),
            ("reconcile-postgresbackup-cron", ["--apply"], "reconcile_selected", None),
            ("reconcile-postgresbackup-cron", ["--enable"], "reconcile_selected", None),
            ("reconcile-defectdojo-artifact-cron", ["--apply"], "reconcile", None),
            ("reconcile-defectdojo-artifact-cron", ["--enable"], "reconcile", None),
        )
        for name, args, operation, status in cases:
            with self.subTest(script=name, args=args), redirect_stdout(StringIO()):
                module = load(name)
                if name == "resume-stopped-talos-vms":
                    args = [*args, "--acknowledge", module.ACK if args == ["--start"] else module.STOP_ACK]
                guard = mock.Mock(legacy_mutation=denied)
                with (
                    mock.patch.dict(sys.modules, {"operational_profile_state": guard}),
                    mock.patch.dict(os.environ, {"NABLA_RUNTIME_CHANGE_APPROVED": "yes", "NABLA_IMPACTED_REDEPLOY_APPROVED": "yes"}),
                    mock.patch.object(sys, "argv", [name, *args]),
                    mock.patch.object(os, "geteuid", return_value=0),
                    mock.patch.object(module, "CHECKOUT", ROOT, create=True),
                    mock.patch.object(module, "require_environment", create=True),
                    mock.patch("shutil.which", return_value="/synthetic/midclt"),
                    mock.patch.object(module, operation) as mutate,
                    redirect_stderr(StringIO()),
                ):
                    if status is None:
                        with self.assertRaisesRegex(RuntimeError, "synthetic managed state"):
                            module.main()
                    else:
                        self.assertEqual(module.main(), status)
                    mutate.assert_not_called()

    def test_manual_cron_disable_remains_available(self):
        for name, operation in (("reconcile-postgresbackup-cron", "reconcile_selected"),
                                ("reconcile-defectdojo-artifact-cron", "reconcile")):
            with self.subTest(name=name):
                module = load(name)
                with (
                    mock.patch.dict(sys.modules, {"operational_profile_state": mock.Mock(legacy_mutation=denied)}),
                    mock.patch.object(sys, "argv", [name, "--disable"]),
                    mock.patch.object(module, "require_environment"),
                    mock.patch.object(module, operation, return_value=0) as disable,
                ):
                    self.assertEqual(module.main(), 0)
                    disable.assert_called_once()
