"""Offline regression for a shared Prometheus SMART textfile exporter."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/export-smartctl-textfile.py"
SPEC = importlib.util.spec_from_file_location("smart_textfile", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class SmartTextfileTest(unittest.TestCase):
    def test_device_scan_requires_safe_dev_paths(self):
        found = module.parse_scan("/dev/sda -d sat # ATA\n/dev/nvme0 -d nvme\n/etc/passwd -d sat\n")
        self.assertEqual(found, [("/dev/nvme0", "nvme"), ("/dev/sda", "sat")])

    def test_device_metric_is_bounded_and_no_identifiers_leak(self):
        data = {
            "smart_status": {"passed": False},
            "temperature": {"current": 42},
            "power_on_time": {"hours": 1234},
            "serial_number": "NOT_FOR_LABELS",
        }
        lines = module.render_device("/dev/sda", data, True)
        self.assertTrue(any("health_passed" in line and line.endswith(" 0") for line in lines))
        self.assertTrue(any("temperature_celsius" in line for line in lines))
        self.assertNotIn("NOT_FOR_LABELS", "\n".join(lines))

    def test_check_does_not_run_smartctl_or_create_files(self):
        p = subprocess.run([sys.executable, str(SCRIPT), "--check"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("NOT_RUN", p.stdout)

    def test_node_exporter_reuses_existing_container_and_prometheus(self):
        c = yaml.safe_load((ROOT / "apps/prometheus/compose.yml").read_text())
        node = c["services"]["node-exporter"]
        self.assertIn("--collector.textfile.directory=/var/lib/node_exporter/textfile",
                      node["command"])
        self.assertIn("/mnt/cpool/prometheus/textfile:/var/lib/node_exporter/textfile:ro",
                      node["volumes"])
        rule = yaml.safe_load((ROOT / "apps/prometheus/rules/smartctl.rules.yml").read_text())
        self.assertEqual(len(rule["groups"][0]["rules"]), 3)


if __name__ == "__main__":
    unittest.main()
