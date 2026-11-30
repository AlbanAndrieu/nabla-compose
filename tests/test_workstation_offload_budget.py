"""Hermetic admission policy tests: no workstation or LAN access."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/workstation/check-offload-budget.py"
SPEC = importlib.util.spec_from_file_location("offload_budget", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestOffloadBudget(unittest.TestCase):
    def sample(self, available=32768, some=0.0, full=0.0, load=2.0):
        return MODULE.Sample(63488, available, some, full, load)

    def test_parse_memavailable_not_memfree(self):
        sample = MODULE.parse_sample(
            "MemTotal: 65011712 kB\nMemFree: 512 kB\nMemAvailable: 33554432 kB\n",
            "some avg10=0.03 avg60=0.00 avg300=0.00 total=123\n"
            "full avg10=0.01 avg60=0.00 avg300=0.00 total=42\n",
            "2.00 1.00 1.00 1/99 12",
        )
        self.assertEqual(sample, self.sample(some=0.03, full=0.01))

    def test_admission_never_allocates_over_8_gib_or_16_gib_desktop_reserve(self):
        result = MODULE.evaluate([self.sample(), self.sample(28672)], 8, 4096, 0)
        self.assertEqual(result["status"], "CANDIDATE")
        self.assertEqual(result["max_additional_mib"], 8192)
        self.assertEqual(result["desktop_reserve_mib"], 16384)
        self.assertEqual(result["gpu"], "NOT_VERIFIED")

    def test_total_caps_and_worst_sample_are_both_enforced(self):
        result = MODULE.evaluate([self.sample(), self.sample(20480)], 8, 4096, 2048)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["max_additional_mib"], 2048)
        result = MODULE.evaluate([self.sample()], 8, 4096, 6144)
        self.assertEqual(result["status"], "BLOCKED")

    def test_pressure_or_busy_cpu_blocks_even_with_ram(self):
        for sample in (self.sample(some=1.0), self.sample(full=0.1), self.sample(load=6)):
            with self.subTest(sample=sample):
                result = MODULE.evaluate([self.sample(), sample], 8, 2048, 0)
                self.assertEqual(result["status"], "BLOCKED")
                self.assertEqual(result["max_additional_mib"], 0)

    def test_reserve_scales_to_larger_memory(self):
        sample = MODULE.Sample(131072, 49152, 0, 0, 0)
        self.assertEqual(MODULE.evaluate([sample], 8, 4096, 0)["desktop_reserve_mib"], 32768)

    def test_missing_or_invalid_evidence_is_not_zero(self):
        for psi in ("some avg10=0.0", "some avg10=nan\nfull avg10=0.0"):
            with self.subTest(psi=psi), self.assertRaises((KeyError, ValueError)):
                MODULE.parse_sample("MemTotal: 65536 kB\nMemAvailable: 32768 kB", psi, "0")
        with self.assertRaises(ValueError):
            MODULE.evaluate([], 8, 4096, 0)

    def test_offline_invocation_refuses_host_measurements(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--check", "--requested-mib", "4096", "--reserved-mib", "0"],
            env={**os.environ, "AGENT_EXECUTION_MODE": "offline"},
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "UNVERIFIED")
