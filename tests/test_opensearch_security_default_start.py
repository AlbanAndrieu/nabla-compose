"""opensearch-security et son exporter démarrent par défaut (décision propriétaire du 22/12/2026)."""

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class OpenSearchSecurityDefaultStartTest(unittest.TestCase):
    def test_security_services_have_no_compose_profile(self):
        # Une Custom App TrueNAS ne passe pas --profile : un service profilé ne démarre jamais.
        for compose, service in (
            ("apps/opensearch/compose.yml", "opensearch-security"),
            ("apps/opensearch-exporter/compose.yml", "opensearch-security-exporter"),
        ):
            services = yaml.safe_load((ROOT / compose).read_text(encoding="utf-8"))["services"]
            with self.subTest(service=service):
                self.assertNotIn("profiles", services[service])

    def test_security_target_keeps_its_memory_cap(self):
        services = yaml.safe_load((ROOT / "apps/opensearch/compose.yml").read_text(encoding="utf-8"))["services"]
        self.assertEqual(services["opensearch-security"]["mem_limit"], "2g")

    def test_every_service_restarts_after_a_host_reboot(self):
        # Dashboards, sans politique restart, est resté arrêté 22 h après le redémarrage du 28/12/2026.
        services = yaml.safe_load((ROOT / "apps/opensearch/compose.yml").read_text(encoding="utf-8"))["services"]
        for name, service in services.items():
            with self.subTest(service=name):
                self.assertEqual(service.get("restart"), "unless-stopped")


if __name__ == "__main__":
    unittest.main()
