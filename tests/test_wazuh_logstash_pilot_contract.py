"""Offline safety contract for Wazuh/Logstash/OpenSearch pilot."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/wazuh/check-logstash-opensearch-pilot.py"


class WazuhLogstashPilotContract(unittest.TestCase):
    def test_check_is_static_and_does_not_require_network(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--check"],
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("NOT_RUN", result.stdout)

    def test_runtime_requires_explicit_operator_authorization(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("NABLA_WAZUH_PILOT_RUNTIME_APPROVED", source)
        self.assertIn('OPENSEARCH = "http://127.0.0.1:9201"', source)
        self.assertIn('method="GET"', source)
        self.assertNotIn('method="POST"', source)
        self.assertIn("NO_GO_HTTP_NO_RBAC", source)

    def test_manager_and_dashboard_are_kept_during_pilot(self):
        source = (ROOT / "apps/wazuh/compose.yml").read_text(encoding="utf-8")
        self.assertIn("wazuh.indexer:", source)
        self.assertIn("wazuh.dashboard:", source)
        self.assertIn("wazuh_logs:/var/ossec/logs:ro", source)
        self.assertIn("- forwarding", source)


if __name__ == "__main__":
    unittest.main()
