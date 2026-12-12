"""Shared, synthetic preflight cases. No network or scanner binaries."""
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(ROOT / "scripts/security/nuclei-preflight.py"))
VECTORS = json.loads((ROOT / "tests/fixtures/security/http-preflight-v1.json").read_text())


class SharedPreflightVectors(unittest.TestCase):
    def test_contract(self):
        self.assertEqual(VECTORS["version"], 1)
        for row in VECTORS["cases"]:
            with self.subTest(case=row["id"]):
                self.assertEqual(MODULE["classify_preflight"](row["status"], row["raw"], row["mode"]), row["expected"])

    def test_access_redirect_not_scanned(self):
        base = b"HTTP/2 302\r\nLocation: https://team.cloudflareaccess.com/cdn-cgi/access/login/example.invalid?kid=synthetic\r\n"
        self.assertTrue(MODULE["access_protected"]("302", base + b"\r\n"))
        for extra in (b"CF-Mitigated: challenge\r\n", b"Retry-After: 30\r\n", b"WWW-Authenticate: Basic\r\n", b"Proxy-Authenticate: Basic\r\n", b"Location: /other\r\n"):
            with self.subTest(extra=extra):
                self.assertFalse(MODULE["access_protected"]("302", base + extra + b"\r\n"))
        self.assertFalse(MODULE["access_protected"]("302", base))


if __name__ == "__main__":
    unittest.main()
