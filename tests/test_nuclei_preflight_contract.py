"""Nuclei preflight: hermetic Bababou #307 parity, without network."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/nuclei-preflight.py"
SPEC = importlib.util.spec_from_file_location("nabla_nuclei_preflight", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class NucleiPreflightContract(unittest.TestCase):
    def test_final_http_200_after_proxy_connect_is_accepted(self):
        for response in (
            b"HTTP/2 200\r\ncontent-type: text/html\r\n\r\n",
            b"HTTP/1.1 200 Connection established\r\n\r\n"
            b"HTTP/2 200\r\nx-vercel-mitigated: none\r\n\r\n",
        ):
            self.assertTrue(MODULE.validate("200", response))

    def test_rejects_non_2xx_challenges_and_ambiguous_responses(self):
        cases = (
            ("302", b"HTTP/2 302\r\nlocation: /login\r\n\r\n"),
            ("402", b"HTTP/2 402\r\n\r\n"),
            ("429", b"HTTP/2 429\r\nretry-after: 60\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nx-vercel-mitigated: challenge\r\n\r\n"),
            ("200", b"HTTP/2 200\r\ncf-mitigated: challenge\r\n\r\n"),
            ("200", b"HTTP/2 200\r\ncf-chl-out: challenge\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nwww-authenticate: Basic\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nretry-after: 15\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nx-vercel-mitigated: none\r\n"
             b"x-vercel-mitigated: challenge\r\n\r\n"),
            ("200", b"HTTP/1.1 200 Connection established\r\n\r\n"
             b"HTTP/2 429\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nx: value\r\n injected: folded\r\n\r\n"),
            ("000", b""),
        )
        for status, headers in cases:
            with self.subTest(status=status, headers=headers[:18]):
                with self.assertRaises(ValueError):
                    MODULE.validate(status, headers)

    def test_cloudflare_access_login_is_classified_not_scanned(self):
        login = (b"HTTP/2 302\r\nlocation: https://team.cloudflareaccess.com"
                 b"/cdn-cgi/access/login/famp.example.com?kid=abc&redirect_url=%2F\r\n"
                 b"server: cloudflare\r\n\r\n")
        self.assertTrue(MODULE.access_protected("302", login))
        # Forme observée le 28/12 : Access ajoute WWW-Authenticate à sa redirection.
        challenge = b"www-authenticate: Cloudflare-Access resource_metadata=\"https://famp.example.com/x\"\r\n\r\n"
        self.assertTrue(MODULE.access_protected("302", login[:-2] + challenge))
        self.assertFalse(MODULE.access_protected("302", login[:-2] + b"www-authenticate: Basic realm=x\r\n\r\n"))
        with self.assertRaises(ValueError):
            MODULE.validate("302", login)  # still never a scannable origin
        for status, headers in (
            ("302", b"HTTP/2 302\r\nlocation: /login\r\n\r\n"),
            ("302", b"HTTP/2 302\r\nlocation: https://team.cloudflareaccess.com.evil.test"
                    b"/cdn-cgi/access/login/x\r\n\r\n"),
            ("302", login.replace(b"server: cloudflare\r\n",
                                  b"location: https://evil.test/\r\n")),
            ("301", login.replace(b"HTTP/2 302", b"HTTP/2 301")),
            ("302", b"HTTP/1.1 200 Connection established\r\n\r\n" + login),
            ("200", login),
        ):
            with self.subTest(headers=headers[:40]):
                self.assertFalse(MODULE.access_protected(status, headers))
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "headers"
            file.write_bytes(login)
            gated = subprocess.run([sys.executable, str(SCRIPT), "302", str(file)],
                                   capture_output=True, text=True, check=False)
            self.assertEqual(gated.returncode, MODULE.ACCESS_PROTECTED_EXIT)
            self.assertIn("ACCESS_PROTECTED", gated.stdout)
            self.assertNotIn("kid=", gated.stdout + gated.stderr)

    def test_workflow_scans_only_ungated_origins(self):
        workflow = (ROOT / ".github/workflows/external-attack-surface.yml").read_text(encoding="utf-8")
        scan = workflow.index("- name: Scan (bounded, non-intrusive templates)")
        self.assertIn("if: steps.preflight.outputs.scan == 'run'", workflow[scan:scan + 200])
        for marker in ("(( rc == 10 ))", "scan=skip", "scannable.txt", "ACCESS_PROTECTED"):
            self.assertIn(marker, workflow)
        # The Access token only travels through a 0600 header file, never argv or logs.
        self.assertIn("secrets.ZAP_CF_ACCESS_CLIENT_SECRET", workflow)
        self.assertIn('--header "@${access}"', workflow)
        self.assertIn('access_args=(-H "$access")', workflow)
        self.assertNotIn('CF-Access-Client-Secret: ${', workflow)

    def test_oversized_and_non_http_data_are_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.validate("200", b"HTTP/2 200\r\n" + b"x: a\r\n" * 8000)
        with self.assertRaises(ValueError):
            MODULE.validate("200", b"TLS handshake not HTTP")

    def test_cli_never_discloses_private_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "headers"
            file.write_bytes(
                b"HTTP/2 200\r\ncf-mitigated: PRIVATE_SECRET\r\n\r\n"
            )
            rejected = subprocess.run(
                [sys.executable, str(SCRIPT), "200", str(file)],
                capture_output=True,
                text=True,
                check=False,
            )
            # Edge WAF : couverture incomplète pour cet hôte, les autres cibles continuent.
            self.assertEqual(rejected.returncode, 12)
            self.assertIn("INCOMPLETE", rejected.stdout)
            self.assertNotIn("PRIVATE_SECRET", rejected.stdout + rejected.stderr)
            file.write_bytes(b"HTTP/2 200\r\n\r\n")
            accepted = subprocess.run(
                [sys.executable, str(SCRIPT), "200", str(file)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(accepted.returncode, 0)
            self.assertIn("NUCLEI_PREFLIGHT_OK", accepted.stdout)

    def test_preflight_before_scan_and_attribution_parity(self):
        workflow = (
            ROOT / ".github/workflows/external-attack-surface.yml"
        ).read_text(encoding="utf-8")
        preflight = workflow.index(
            "- name: Preflight every approved origin before Nuclei"
        )
        scan = workflow.index("- name: Scan (bounded, non-intrusive templates)")
        self.assertLess(preflight, scan)
        step = workflow[preflight:scan]
        for marker in (
            "--max-redirs 0 --proto '=https'",
            "--connect-timeout 5 --max-time 12",
            "python3 scripts/security/nuclei-preflight.py",
            "trap 'rm -f -- \"$headers\"' EXIT",
        ):
            self.assertIn(marker, step)
        self.assertNotIn("continue-on-error: true", step)
        self.assertEqual(
            workflow.count(
                "X-Nabla-Scan: nabla-compose/nuclei/" + "$" + "{GITHUB_RUN_ID}"
            ),
            3,  # preflight, door scan and takeover scan send the same identity
        )
        self.assertIn("-rl 20 -c 10 -timeout 5 -retries 0", workflow)


if __name__ == "__main__":
    unittest.main()
