"""La VM Talos de la workstation reste un nœud surveillé, rattaché à son hôte."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WorkstationVmContract(unittest.TestCase):
    def test_taloswkws_is_monitored_and_hosted_by_the_workstation(self):
        for name in ("service-topology.static.json", "generated/operator-inventory.json"):
            with self.subTest(source=name):
                data = json.loads((ROOT / "catalog" / name).read_text(encoding="utf-8"))
                node = next(n for n in data["nodes"] if n["id"] == "talos-worker-ws")
                self.assertEqual(node["runtime"], {"provider": "host", "instances": ["taloswkws"]})
                self.assertEqual(node["monitoring"]["target"], "tcp://172.17.0.53:50000")
                hosted = [r["target"] for r in data["relations"]
                          if r["source"] == "talos-worker-ws" and r["type"] == "hostedBy"]
                self.assertEqual(hosted, ["workstation"])


if __name__ == "__main__":
    unittest.main()
