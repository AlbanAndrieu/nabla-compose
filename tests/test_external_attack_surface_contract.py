"""Contract of the outside-in Nuclei scan of the homelab HAProxy names."""
from __future__ import annotations

from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ROOT / "config/security/external-attack-surface.txt"
WORKFLOW = ROOT / ".github/workflows/external-attack-surface.yml"
TARGET = re.compile(r"^https://[a-z0-9-]+(\.[a-z0-9-]+)+( @wan)?$")
OWNED = ROOT / "config/security/public-mail-domains.json"
POLICY = ROOT / "config/security/defectdojo-allowed-imports.json"
MINIMIZER = ROOT / "scripts/security/minimize-external-nuclei.py"
PREFLIGHT = ROOT / "scripts/security/nuclei-preflight.py"


def targets() -> list[str]:
    lines = TARGETS.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


class ExternalAttackSurfaceContract(unittest.TestCase):
    def test_targets_stay_in_scope_and_cover_the_haproxy_doors(self) -> None:
        owned = [d["name"] for d in json.loads(OWNED.read_text(encoding="utf-8"))["domains"]]
        for line in targets():
            self.assertRegex(line, TARGET)
            host = line.split()[0].removeprefix("https://")
            # Même contrôle de périmètre que le workflow : domaine possédé ou sous-domaine.
            self.assertTrue(any(host == d or host.endswith("." + d) for d in owned), host)
        hosts = {line.split()[0].removeprefix("https://") for line in targets()}
        for host in ("apache.albandrieu.com", "redis.albandrieu.com", "traefik.albandrieu.com",
                     "famp-albandrieu.albandrieu.com"):
            self.assertIn(host, hosts)

    def test_scanner_needs_preflight_and_consistent_audit_headers(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        a = text.index("- name: Preflight every approved origin before Nuclei")
        b = text.index("- name: Scan (bounded, non-intrusive templates)")
        self.assertLess(a, b)
        self.assertIn("NUCLEI_PREFLIGHT_BLOCKED", text[a:b])
        # Seul « hôte introuvable » (curl 6) est sauté ; toute autre erreur réseau reste bloquante.
        pre = text[a:b]
        self.assertIn("if (( curl_rc == 6 )); then", pre)
        self.assertLess(pre.index("NUCLEI_PREFLIGHT_NO_WEB_RECORD"), pre.index("NUCLEI_PREFLIGHT_UNREACHABLE"))
        self.assertIn("elif (( curl_rc != 0 )); then", pre)
        self.assertIn("PREFLIGHT_OUTCOME", text)
        self.assertEqual(text.count("X-Nabla-Scan: nabla-compose/nuclei/" +
                                    "$" + "{GITHUB_RUN_ID}"), 3)
        # Preflight, door scan and takeover scan send the same identity.
        self.assertEqual(text.count("User-Agent: Nabla-Security-Scan/1.0 (nabla-compose; nuclei)"), 3)
        self.assertIn("-rl 20 -c 10 -timeout 5 -retries 0", text)

    def test_scan_is_scheduled_pinned_and_non_intrusive(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        triggers = yaml.safe_load(text)[True]
        self.assertEqual(set(triggers), {"workflow_dispatch", "schedule"})
        installer = ROOT / "scripts/security/install-pinned-nuclei.sh"
        self.assertIn("sha256sum --check", installer.read_text(encoding="utf-8"))
        self.assertIn("install-pinned-nuclei.sh", text)
        self.assertIn("ref: 573b82acea30711be3ecfbbb472ec8ad7734c895", text)
        self.assertIn("NUCLEI_TEMPLATES_UNAVAILABLE", text)
        self.assertIn(' -t "${NUCLEI_TEMPLATE_DIR}"', text)
        self.assertNotIn('"\${RUNNER_TEMP}/nuclei" -ut', text)
        self.assertIn("checkdmarc==6.0.3", text)
        self.assertIn("745c8d83f2daa49b5525793229a358044a8bb3e7", text)
        self.assertIn("run-public-mail-deep.py", text)
        self.assertIn("-etags dos,fuzz,bruteforce,intrusive,default-login", text)
        self.assertIn(" -ni ", text)
        self.assertIn(" -or ", text)
        self.assertIn("persist-credentials: false", text)
        self.assertIn("confirm_wan", text)
        self.assertIn("inputs.wan_ipv4", text)
        self.assertIn("validate-ctem-wan.py", text)
        self.assertNotIn("82.66.4.247", text)
        self.assertNotIn("82.66.4.247", TARGETS.read_text(encoding="utf-8"))
        self.assertIn("NOT_RUN_OR_INCOMPLETE", text)
        self.assertIn("run-public-tls-audit.py", text)
        self.assertIn("adf4dd45ed5a1a0e29097b747cbfc43d7b193821", text)

    def test_every_owned_apex_is_scanned_weekly_except_the_site_repositories(self) -> None:
        hosts = {line.split()[0].removeprefix("https://") for line in targets()}
        owned = {d["name"] for d in json.loads(OWNED.read_text(encoding="utf-8"))["domains"]}
        # albanandrieu.com et bababou.com ont leur propre Nuclei hebdomadaire dans leur dépôt ;
        # dr-alban.com est exclu des scans (décision propriétaire du 20/12/2026).
        self.assertEqual(owned - hosts, {"albanandrieu.com", "bababou.com", "dr-alban.com"})
        self.assertIn('cron: "41 4 * * 1"', WORKFLOW.read_text(encoding="utf-8"))

    def test_import_policy_allows_exactly_the_declared_targets(self) -> None:
        hosts = sorted(line.split()[0].removeprefix("https://") for line in targets())
        spec = json.loads(POLICY.read_text(encoding="utf-8"))["producers"]["nabla-compose-external"]
        self.assertEqual(spec, {"allow": ["Nuclei Scan"], "hosts": hosts})

    def test_scope_check_rejects_foreign_hosts(self) -> None:
        def check(url: str) -> int:
            return subprocess.run([sys.executable, str(MINIMIZER), "--check-target", url],
                                  check=False, capture_output=True).returncode
        self.assertEqual(check("https://papapou.com"), 0)
        self.assertEqual(check("https://famp.albandrieu.com"), 0)
        for url in ("https://evil.com", "https://papapou.com.evil.com", "http://papapou.com",
                    "https://papapou.com/path", "https://notpapapou.com"):
            with self.subTest(url=url):
                self.assertEqual(check(url), 2)

    def test_redirect_only_apex_is_scanned_but_foreign_redirect_is_blocked(self) -> None:
        def preflight(status: str, headers: bytes) -> int:
            with tempfile.TemporaryDirectory() as directory:
                file = Path(directory) / "headers"
                file.write_bytes(headers)
                return subprocess.run([sys.executable, str(PREFLIGHT), status, str(file)],
                                      check=False, capture_output=True).returncode
        self.assertEqual(preflight("301", b"HTTP/2 301\r\nlocation: https://www.albanandrieu.com/\r\n\r\n"), 11)
        self.assertEqual(preflight("301", b"HTTP/2 301\r\nlocation: https://evil.com/\r\n\r\n"), 1)
        self.assertEqual(preflight("429", b"HTTP/2 429\r\n\r\n"), 12)


if __name__ == "__main__":
    unittest.main()
