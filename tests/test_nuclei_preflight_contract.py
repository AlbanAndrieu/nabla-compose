"""Offline Nuclei preflight: Bababou #307 parity, without network."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/nuclei-preflight.mjs"


@unittest.skipUnless(shutil.which("node"), "Node required for Nuclei preflight")
class NucleiPreflightContract(unittest.TestCase):
    def invoke(self, status: str, headers: bytes):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / "headers"
            f.write_bytes(headers)
            return subprocess.run(
                ["node", str(SCRIPT), status, str(f)],
                check=False, capture_output=True, text=True,
            )

    def test_accepts_final_200_after_proxy_interim_response(self):
        for response in (
            b"HTTP/2 200\r\ncontent-type: text/html\r\n\r\n",
            b"HTTP/1.1 200 Connection established\r\n\r\n"
            b"HTTP/2 200\r\nx-vercel-mitigated: none\r\n\r\n",
        ):
            self.assertEqual(self.invoke("200", response).returncode, 0)

    def test_denies_challenges_redirects_broken_headers_and_mismatch(self):
        samples = (
            ("302", b"HTTP/2 302\r\nlocation: /login\r\n\r\n"),
            ("402", b"HTTP/2 402\r\n\r\n"),
            ("429", b"HTTP/2 429\r\nretry-after: 60\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nx-vercel-mitigated: challenge\r\n\r\n"),
            ("200", b"HTTP/2 200\r\ncf-mitigated: challenge\r\n\r\n"),
            ("200", b"HTTP/2 200\r\ncf-chl-out: challenge\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nwww-authenticate: Basic\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nretry-after: 60\r\n\r\n"),
            ("200", b"HTTP/1.1 200 Connection established\r\n\r\n"
             b"HTTP/2 429\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nx-vercel-mitigated: none\r\n"
             b"x-vercel-mitigated: deny\r\n\r\n"),
            ("200", b"HTTP/2 200\r\nx: value\r\n injected: folded\r\n\r\n"),
            ("000", b""),
        )
        for status, response in samples:
            with self.subTest(status=status, headers=response[:20]):
                out = self.invoke(status, response)
                self.assertEqual(out.returncode, 1)
                self.assertIn("NOT_RUN", out.stderr)

    def test_private_headers_never_echoed_and_size_limit(self):
        for headers in (
            b"HTTP/2 200\r\nx-vercel-mitigated: PRIVATE_SECRET\r\n\r\n",
            b"HTTP/2 200\r\n" + b"x: a\r\n" * 8000,
        ):
            out = self.invoke("200", headers)
            self.assertNotEqual(out.returncode, 0)
            self.assertNotIn("PRIVATE_SECRET", out.stdout + out.stderr)

    def test_preflight_has_no_redirects_or_bypass(self):
        text = (ROOT / ".github/workflows/external-attack-surface.yml").read_text()
        start = text.index("- name: Preflight every approved origin before Nuclei")
        end = text.index("- name: Scan (bounded, non-intrusive templates)")
        step = text[start:end]
        for marker in ("--max-redirs 0 --proto '=https'",
                       "--connect-timeout 5 --max-time 12",
                       "trap 'rm -f -- \"$headers\"' EXIT"):
            self.assertIn(marker, step)
        self.assertNotIn("continue-on-error: true", step)


if __name__ == "__main__":
    unittest.main()
