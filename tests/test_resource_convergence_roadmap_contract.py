"""Offline contracts for convergence roadmap and secret ownership."""

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ResourceConvergenceRoadmapContract(unittest.TestCase):
    def test_secret_keys_are_declared_but_values_never_materialized_in_git(self):
        manifest = json.loads((ROOT / "config/secrets/manifest.json").read_text())
        for app,key in (("n8n","N8N_ENCRYPTION_KEY"),):
            matches=[x for x in manifest["items"] if x.get("app")==app]
            self.assertEqual(len(matches),1)
            fields=[x for x in matches[0]["secrets"] if x["env"]==key]
            self.assertEqual(len(fields),1)
            self.assertTrue(fields[0]["critical"])
            self.assertEqual(fields[0]["rotation"],"preserve")
            self.assertEqual(fields[0]["field"],key)
            self.assertNotIn("value",fields[0])

    def test_existing_hxx_roadmap_structure_preserved(self):
        doc=(ROOT/"docs/roadmap-portfolio.md").read_text()
        rows=[x for x in doc.splitlines() if x.startswith("| H") and x[3:5].isdigit()]
        self.assertEqual(len(rows),21)
        # Les marqueurs datés peuvent avoir rejoint l'historique archivé du portefeuille.
        history=doc+(ROOT/"docs/archive/roadmap-portfolio-history.md").read_text()
        for marker in ("Convergence 06/12", "Convergence H05", "Wazuh POC Logstash/OpenSearch"):
            self.assertIn(marker,history)
        plan=(ROOT/"docs/roadmap.md").read_text()
        self.assertIn("H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18",plan)
        for marker in ("wazuh-opensearch-resource-convergence", "Open WebUI inchangé", "InfluxDB conservé"):
            self.assertIn(marker,plan)

    def test_wazuh_decision_is_an_option_not_an_unverified_cutover(self):
        doc=(ROOT/"docs/runbooks/wazuh-opensearch-resource-convergence-2026-12-05.md").read_text()
        for marker in ("NOT_RUN","Wazuh Indexer","OpenSearch Security","Logstash","forwarding","2 Gio","GO/NO GO"):
            self.assertIn(marker,doc)


if __name__ == "__main__":
    unittest.main()
