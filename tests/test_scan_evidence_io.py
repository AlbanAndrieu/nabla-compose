"""Private CTEM evidence I/O contracts; synthetic inputs and no network."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/scan_evidence_io.py"
SPEC = importlib.util.spec_from_file_location("ctem_evidence_io", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ScanEvidenceIoTests(unittest.TestCase):
    def test_owner_only_json_and_duplicate_key_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "manifest.json"
            source.write_text('{"run": "synthetic"}', encoding="utf-8")
            source.chmod(0o600)
            self.assertEqual(MODULE.read_private_json(source, 4096),
                             {"run": "synthetic"})
            source.write_text('{"run": 1, "run": 2}', encoding="utf-8")
            with self.assertRaises(ValueError):
                MODULE.read_private_json(source, 4096)

    def test_rejects_world_readable_symlinks_nonregular_and_oversize(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "private.json"
            source.write_bytes(b'{"synthetic":true}')
            with self.assertRaises(ValueError):
                MODULE.read_private_bytes(source, 1024)
            source.chmod(0o600)
            with self.assertRaises(ValueError):
                MODULE.read_private_bytes(source, 8)
            shortcut = Path(folder) / "shortcut"
            shortcut.symlink_to(source)
            with self.assertRaises(OSError):
                MODULE.read_private_bytes(shortcut, 1024)
            with self.assertRaises(ValueError):
                MODULE.read_private_bytes(Path(folder), 1024)

    def test_exclusive_private_output_never_replaces_existing_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "report.json"
            payload = json.dumps({"status": "NOT_VERIFIED"}).encode("utf-8")
            MODULE.write_private_bytes(output, payload, 4096)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(output.read_bytes(), payload)
            with self.assertRaises(FileExistsError):
                MODULE.write_private_bytes(output, b"tampered", 4096)
            self.assertEqual(output.read_bytes(), payload)
            shortcut = Path(folder) / "link"
            shortcut.symlink_to(output)
            with self.assertRaises(FileExistsError):
                MODULE.write_private_bytes(shortcut, b"tampered", 4096)
            self.assertEqual(output.read_bytes(), payload)

    def test_refuses_unbounded_or_empty_output_without_creating_file(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "out.json"
            for payload in (b"", b"x" * 11):
                with self.assertRaises(ValueError):
                    MODULE.write_private_bytes(target, payload, 10)
                self.assertFalse(target.exists())

    def test_failed_flush_removes_only_new_incomplete_output(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "out.json"
            with patch("nabla_ops.private_io.os.fsync", side_effect=OSError("test")):
                with self.assertRaises(OSError):
                    MODULE.write_private_bytes(target, b"synthetic", 4096)
            self.assertFalse(target.exists())

    def test_ctem_wrapper_rejects_hardlinks_and_preserves_bounds(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "manifest.json"
            MODULE.write_private_bytes(source, b"{}", 32)
            os.link(source, Path(folder) / "alias")
            with self.assertRaises(ValueError):
                MODULE.read_private_bytes(source, 32)
            for limit in (True, 16 * 1024 * 1024 + 1):
                with self.assertRaises(ValueError):
                    MODULE.write_private_bytes(Path(folder) / "new", b"{}", limit)
            self.assertFalse((Path(folder) / "new").exists())

    def test_real_adapters_use_the_same_boundary(self):
        for script in ("correlate-scan-edge-events.py", "normalize-traefik-scan-logs.py"):
            code = (ROOT / "scripts/security" / script).read_text(encoding="utf-8")
            self.assertIn('scan_evidence_io.py', code)
            self.assertIn('EVIDENCE_IO["write_private_bytes"]', code)
            self.assertNotIn('with open(args.output, "x"', code)


if __name__ == "__main__":
    unittest.main()
