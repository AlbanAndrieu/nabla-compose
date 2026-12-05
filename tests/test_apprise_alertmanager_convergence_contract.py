"""Offline contract: Alertmanager -> the existing stateless Apprise API."""

from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class AppriseConvergenceContract(unittest.TestCase):
    def test_alertmanager_webhook_payload_is_json_escaped(self):
        data = yaml.safe_load(source("apps/prometheus/alertmanager.yml"))
        self.assertEqual(data["route"]["receiver"], "apprise")
        self.assertEqual(data["receivers"][0]["name"], "apprise")
        webhook = data["receivers"][0]["webhook_configs"][0]
        self.assertEqual(webhook["url"], "http://apprise:8000/notify")
        self.assertTrue(webhook["send_resolved"])
        payload = webhook["payload"]
        # Alertmanager 0.35 expects map[string]string, NOT a JSON string.
        # JSON encoding/escaping is performed by Alertmanager after templating.
        self.assertIsInstance(payload, dict)
        self.assertEqual(set(payload), {"title", "body", "type"})
        self.assertIn(".CommonLabels.alertname", payload["title"])
        self.assertIn(".CommonLabels.instance", payload["body"])
        self.assertIn('eq .Status "firing"', payload["type"])
        self.assertNotIn("toJson", str(payload))
        self.assertNotIn(".CommonAnnotations", str(payload))

    def test_no_direct_slack_secret_remains_in_alertmanager(self):
        config = source("apps/prometheus/compose.yml")
        alertmanager = yaml.safe_load(config)["services"]["alertmanager"]
        self.assertNotIn("network_mode", alertmanager)
        self.assertEqual(alertmanager["networks"], ["intranet"])
        self.assertNotIn("entrypoint", alertmanager)
        self.assertNotIn("ALERTMANAGER_SLACK_WEBHOOK_URL", config)
        self.assertIn("target: apprise", config)
        self.assertNotIn("slack_configs", source("apps/prometheus/alertmanager.yml"))

    def test_apprise_stateless_url_secret_contract_preserved(self):
        app = source("apps/apprise/compose.yml")
        self.assertIn("APPRISE_STATELESS_MODE: enabled", app)
        self.assertIn("APPRISE_STATELESS_URLS", app)
        self.assertNotIn("traefik.enable=true", app)


if __name__ == "__main__":
    unittest.main()
