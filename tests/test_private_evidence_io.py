"""Offline contracts for reusable private evidence and HTTP transport."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nabla_ops.private_io import PrivateFileError, read_private_bytes, write_private_bytes  # noqa: E402
from nabla_ops.readonly_http import NoRedirect, read_authenticated  # noqa: E402


class PrivateEvidenceTests(unittest.TestCase):
    def test_roundtrip_exclusive_and_size_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "receipt"
            write_private_bytes(path, b"fixture", 7)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(read_private_bytes(path, 7), b"fixture")
            with self.assertRaises(FileExistsError):
                write_private_bytes(path, b"changed", 7)
            self.assertEqual(path.read_bytes(), b"fixture")
            with self.assertRaises(PrivateFileError):
                read_private_bytes(path, 6)
            with self.assertRaises(PrivateFileError):
                write_private_bytes(root / "oversize", b"fixture", 6)
            self.assertEqual(list(root.iterdir()), [path])

    def test_rejects_unsafe_inputs_and_existing_symlink_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "receipt"
            write_private_bytes(path, b"fixture", 7)
            path.chmod(0o640)
            with self.assertRaises(PrivateFileError):
                read_private_bytes(path, 7)
            path.chmod(0o600)
            symlink = root / "symlink"
            symlink.symlink_to(path)
            with self.assertRaises(OSError):
                read_private_bytes(symlink, 7)
            with self.assertRaises(FileExistsError):
                write_private_bytes(symlink, b"other", 7)
            hardlink = root / "hardlink"
            os.link(path, hardlink)
            with self.assertRaises(PrivateFileError):
                read_private_bytes(path, 7)
            fifo = root / "fifo"
            os.mkfifo(fifo, 0o600)
            with self.assertRaises(PrivateFileError):
                read_private_bytes(fifo, 7)
            self.assertEqual(path.read_bytes(), b"fixture")


class ReadonlyHTTPTests(unittest.TestCase):
    def test_approved_destination_and_standard_auth_handlers(self):
        url = "http://192.0.2.1/LAN_lan.htm"
        with patch("nabla_ops.readonly_http.urllib.request.build_opener") as build:
            response = MagicMock()
            response.__enter__.return_value.read.return_value = b"fixture"
            build.return_value.open.return_value = response
            self.assertEqual(read_authenticated(url, "fixture", "fixture", 5, 7, allowed_url=url), b"fixture")
            handlers = build.call_args.args
            self.assertEqual(handlers[0].proxies, {})
            self.assertIsInstance(handlers[1], NoRedirect)
            self.assertIsInstance(handlers[2], urllib.request.HTTPDigestAuthHandler)
            self.assertIsInstance(handlers[3], urllib.request.HTTPBasicAuthHandler)
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.full_url, url)
            with self.assertRaises(ValueError):
                read_authenticated(url + "?other", "fixture", "fixture", 5, 7, allowed_url=url)
            self.assertEqual(build.call_count, 1)
            with self.assertRaises(ValueError):
                read_authenticated(url, "fixture", "fixture", 5, 6, allowed_url=url)

    def test_redirect_is_refused(self):
        req = urllib.request.Request("http://192.0.2.1/")
        with self.assertRaises(urllib.error.HTTPError):
            NoRedirect().redirect_request(req, None, 302, "", {}, "http://192.0.2.2/")


if __name__ == "__main__":
    unittest.main()
