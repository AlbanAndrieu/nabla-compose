"""Offline contracts for the operator-authorized TrueNAS big-bang upgrade.

No network, secrets, Docker or TrueNAS runtime access are performed here.
"""

from __future__ import annotations

from pathlib import Path
import re
import xml.etree.ElementTree as ET
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class BigBangUpgradeContractTest(unittest.TestCase):
    def test_dns_security_and_storage_versions_match_reviewed_images(self):
        images = {
            "pihole": ("docker.io/pihole/pihole:2026.11.0",),
            "wazuh": (
                "wazuh/wazuh-manager:4.14.11",
                "wazuh/wazuh-indexer:4.14.11",
                "wazuh/wazuh-dashboard:4.14.11",
            ),
            "scrutiny": (
                "ghcr.io/analogj/scrutiny:v0.11.0-web",
                "ghcr.io/analogj/scrutiny:v0.11.0-collector",
            ),
            "redis": ("docker.io/redis:8.12.2",),
            "uptimekuma": ("louislam/uptime-kuma:2.5.13-rootless",),
        }
        for app, targets in images.items():
            text = source(f"apps/{app}/compose.yml")
            for target in targets:
                with self.subTest(app=app, image=target):
                    self.assertIn(f"image: {target}", text)

    def test_frontend_and_ui_versions_are_staged_not_unpinned(self):
        for app, target in {
            "homarr": "ghcr.io/homarr-labs/homarr:v2.16.0",
            "dozzle": "amir20/dozzle:v11.6.3",
            "litellm": "ghcr.io/berriai/litellm:v1.114.2",
            "n8n": "n8nio/n8n:3.7.2",
        }.items():
            with self.subTest(app=app):
                self.assertRegex(source(f"apps/{app}/compose.yml"),
                                 rf"(?m)^\s*image:\s*{re.escape(target)}(?:@sha256:[0-9a-f]{{64}})?(?:\s|$)")

    def test_netbox_web_and_worker_match_upstream_docker_release(self):
        netbox = source("apps/netbox/compose.yml")
        approved = "docker.io/netboxcommunity/netbox:v4.7.7-5.1.2"
        self.assertEqual(netbox.count("image: ${NETBOX_IMAGE:-" + approved + "@sha256:"), 2)
        self.assertNotIn("docker.io/netboxcommunity/netbox:v4.7-5.1.1", netbox)

    def test_sentry_release_is_coupled_and_matches_upstream_clickhouse(self):
        sentry = source("apps/sentry/compose.yml")
        self.assertIn("image: ghcr.io/getsentry/sentry:26.11.0", sentry)
        for image in ("snuba", "relay", "taskbroker"):
            self.assertIn(f"image: ghcr.io/getsentry/{image}:26.11.0", sentry)
        self.assertNotRegex(sentry, r"(?m)^\s*image:.*:26\.8\.0")
        # H05 (19/12/2026) : Sentry sur le ClickHouse partagé, même ligne 26.8 que l'amont.
        self.assertIn("image: docker.io/clickhouse/clickhouse-server:26.8.", source("apps/clickhouse/compose.yml"))
        config = source("apps/sentry/config/sentry.conf.py")
        self.assertIn('SENTRY_TSDB = "sentry.tsdb.snuba.SnubaTSDB"', config)
        secret = source("scripts/truenas/reconcile-sentry-system-secret.sh")
        self.assertIn("ghcr.io/getsentry/relay:26.11.0", secret)
        self.assertIn("SENTRY_SYSTEM_SECRET_KEY", secret)

    def test_sentry_clickhouse_migration_config_matches_upstream_merge_tree_scope(self):
        config = ET.fromstring(source("apps/clickhouse/config/sentry-mergetree.xml"))
        self.assertEqual(config.findtext("./merge_tree/allow_nullable_key"), "1")
        # Plafond mesuré : au-delà, la fusion de events_full échoue en boucle sous 2304m.
        self.assertLessEqual(int(config.findtext("./merge_tree/max_bytes_to_merge_at_max_space_in_pool")), 128 * 1024**2)
        self.assertEqual(config.findtext("./merge_tree/enable_mixed_granularity_parts"), "1")
        self.assertEqual(config.findtext("./merge_tree/max_suspicious_broken_parts"), "100")

    def test_langfuse_both_images_and_homeassistant_remain_unmodified(self):
        # This is intentionally a pinned baseline; it is not an approval to upgrade Langfuse.
        langfuse = source("apps/langfuse/compose.yml")
        self.assertIn("image: ghcr.io/langfuse/langfuse-worker:4.30.0", langfuse)
        self.assertIn("image: ghcr.io/langfuse/langfuse:4.30.0", langfuse)
        self.assertIn("image: ghcr.io/home-assistant/home-assistant:2026.10.4@sha256:",
                      source("apps/homeassistant/compose.yml"))

    def test_scanopy_retains_digest_pins_until_verified_for_new_version(self):
        scan = source("apps/scanopy/compose.yml")
        for image in ("daemon", "server"):
            self.assertRegex(scan, rf"ghcr\.io/scanopy/scanopy/{image}:v0\.19\.5@sha256:[0-9a-f]{{64}}")

    def test_linter_versions_and_roadmap_owner_approval(self):
        hooks = source(".pre-commit-config.yaml")
        self.assertIn('additional_dependencies: ["prettier@3.10.2"]', hooks)
        self.assertIn("rev: v1.33.1", hooks)
        portfolio = source("docs/roadmap-portfolio.md")
        # L'autorisation datée peut avoir rejoint l'historique archivé du portefeuille.
        assert "Autorisation Big Bang 05/12/2026" in portfolio + source("docs/archive/roadmap-portfolio-history.md")
        self.assertEqual(len(re.findall(r"^\| H[0-9]{2} \|", portfolio, re.M)), 21)
        active = source("docs/roadmap.md")
        self.assertIn("Autorisation opérateur — upgrade Big Bang", active)
        self.assertIn("H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18", active)

    def test_megalinter_major_upgrade_preserves_pinned_actions(self):
        required = "oxsecurity/megalinter@f2fe8c1cba37091848df3e524066c8c23ef353ed # v10.2.0"
        for path in (".github/workflows/pre-commit.yml", ".github/workflows/mega-linter.yml"):
            self.assertIn(required, source(path))
        self.assertIn("MEGALINTER_OUTCOME", source(".github/workflows/pre-commit.yml"))
        self.assertIn("megalinter-reports", source(".github/workflows/mega-linter.yml"))

    def test_bigbang_runbook_never_treats_code_as_runtime(self):
        runbook = source("docs/runbooks/big-bang-upgrades-2026-12-05.md")
        for marker in ("Langfuse", "Home Assistant", "AVX2", "SENTRY_TSDB",
                       "ClickHouse", "snapshots", "rollback", "NOT_RUN",
                       "app.query", "Scanopy", "minimumReleaseAge=7 days"):
            with self.subTest(marker=marker):
                self.assertIn(marker, runbook)


if __name__ == "__main__":
    unittest.main()
