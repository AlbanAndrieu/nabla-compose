"""Offline regression for reviewed security patch image upgrades (not deployment)."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source(app: str) -> str:
    return (ROOT / "apps" / app / "compose.yml").read_text(encoding="utf-8")


def version(app: str, pattern: str) -> tuple[int, ...]:
    match = re.search(pattern, source(app))
    if not match:
        raise AssertionError(f"{app}: pinned image line not found")
    return tuple(int(part) for part in match.group(1).split("."))


class StackUpgradeContractTest(unittest.TestCase):
    def test_traefik_stays_on_reviewed_security_patch_line(self):
        image = version("traefik", r"image:\s+docker\.io/traefik:v(3\.\d+\.\d+)\b")
        self.assertGreaterEqual(image, (3, 7, 20))
        self.assertIn("--serversTransport.insecureSkipVerify=false", source("traefik"))
        self.assertIn("--api.insecure=false", source("traefik"))

    def test_grafana_security_patch_keeps_provisioning(self):
        image = version("grafana", r"image:\s+grafana/grafana:(13\.\d+\.\d+)\b")
        self.assertGreaterEqual(image, (13, 1, 11))
        self.assertIn("/mnt/cpool/grafana/data:/var/lib/grafana", source("grafana"))
        self.assertIn("GF_PLUGINS_PREINSTALL", source("grafana"))

    def test_crowdsec_lapi_patch_and_network_remain_private(self):
        image = version("crowdsec", r"image:\s+crowdsecurity/crowdsec:v(1\.8\.\d+)\b")
        self.assertGreaterEqual(image, (1, 8, 2))
        self.assertIn("crowdsec_config:", source("crowdsec"))
        self.assertIn("traefik_network:", source("crowdsec"))

    def test_dependency_track_server_and_frontend_always_match(self):
        s = source("dependency-track")
        api = version("dependency-track", r"image:\s+ghcr\.io/dependencytrack/apiserver:(5\.2\.\d+)\b")
        front = version("dependency-track", r"image:\s+ghcr\.io/dependencytrack/frontend:(5\.2\.\d+)\b")
        self.assertEqual(api, front)
        self.assertGreaterEqual(api, (5, 2, 2))
        self.assertIn("sslmode=verify-full", s)
        self.assertIn("/mnt/cpool/dependency-track/data:/data", s)

    def test_no_latest_tag_introduced_to_the_four_core_apps(self):
        for app in ("traefik", "grafana", "crowdsec", "dependency-track"):
            with self.subTest(app=app):
                self.assertNotRegex(source(app), r"(?m)^\s*image:\s*[^\s]+:latest\s*$")

    def test_fastapi_sample_gitlink_matches_reviewed_release(self):
        """The staged Compose submodule must point to the immutable 1.58.0 tag."""
        row = subprocess.run(
            ["git", "ls-tree", "HEAD", "apps/fastapi-sample"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
        self.assertEqual(
            row.split()[:3],
            ["160000", "commit", "e6ae81a3e4a492b47d415a558702f555c6de2e65"],
        )

    def test_runbook_requires_per_wave_live_acceptance(self):
        runbook = (ROOT / "docs/runbooks/stack-release-upgrades-2026-12-05.md").read_text(encoding="utf-8")
        for marker in ("Traefik", "CrowdSec", "Dependency-Track", "Grafana",
                       "rollback", "NOT_RUN", "minimumReleaseAge", "1.56.1", "1.57.0", "1.58.0"):
            with self.subTest(marker=marker):
                self.assertIn(marker, runbook)
        self.assertIn("Les quatre versions", runbook)
        self.assertIn("fastapi-sample-upgrade-1.57.0.md", runbook)


if __name__ == "__main__":
    unittest.main()
