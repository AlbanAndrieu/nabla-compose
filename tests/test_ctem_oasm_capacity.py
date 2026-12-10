"""No-network tests for the Prometheus export contract."""

import datetime as dt
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MOD = runpy.run_path(str(ROOT / "scripts/security/oasm-capacity-evidence.py"))
END = "2026-12-09T12:00:00Z"
NOW = dt.datetime(2026, 12, 9, 13, tzinfo=dt.timezone.utc)
MOUNT = "/mnt/cpool/ctem"
START, FINISH = MOD["bounds"](END, NOW)


class CapacityEvidence(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        for name, value in (("memory", 5 * 2**30), ("cpu", 1.25), ("disk", 12 * 2**30), ("up", 1)):
            labels = dict(MOD["LABELS"])
            if name == "disk":
                labels["mountpoint"] = MOUNT
            data = {"status": "success", "data": {"resultType": "matrix", "result": [
                {"metric": labels, "values": [[ts, str(value)] for ts in range(START, FINISH + 1, 60)]}
            ]}}
            (self.folder / f"{name}.json").write_text(json.dumps(data))

    def change(self, name, mutate):
        path = self.folder / f"{name}.json"
        data = json.loads(path.read_text())
        mutate(data)
        path.write_text(json.dumps(data))

    def test_queries_are_bounded(self):
        queries = MOD["queries"](MOUNT)
        self.assertEqual(set(queries), {"memory", "cpu", "disk", "up"})
        self.assertTrue(all('job="truenas_node"' in q and "[1m]" in q for q in queries.values()))
        with self.assertRaises(ValueError):
            MOD["queries"]('/mnt/cpool/x"}')

    def test_minimum_and_round_down(self):
        self.change("memory", lambda d: d["data"]["result"][0]["values"][19].__setitem__(1, str(4 * 2**30 - 1)))
        self.assertEqual(MOD["read_series"](self.folder / "memory.json", START, FINISH, {}), 4 * 2**30 - 1)

    def test_missing_point(self):
        self.change("cpu", lambda d: d["data"]["result"][0]["values"].pop())
        with self.assertRaises(ValueError):
            MOD["read_series"](self.folder / "cpu.json", START, FINISH, {})

    def test_wrong_mount_or_duplicate_series(self):
        with self.assertRaises(ValueError):
            MOD["read_series"](self.folder / "disk.json", START, FINISH, {"mountpoint": "/mnt/cpool/other"})
        self.change("disk", lambda d: d["data"]["result"].append(d["data"]["result"][0]))
        with self.assertRaises(ValueError):
            MOD["read_series"](self.folder / "disk.json", START, FINISH, {"mountpoint": MOUNT})

    def test_scrape_failure(self):
        self.change("up", lambda d: d["data"]["result"][0]["values"][5].__setitem__(1, "0"))
        with self.assertRaises(ValueError):
            MOD["read_series"](self.folder / "up.json", START, FINISH, {})

    def test_nonfinite_and_warnings(self):
        self.change("cpu", lambda d: d["data"]["result"][0]["values"][5].__setitem__(1, "NaN"))
        with self.assertRaises(ValueError):
            MOD["read_series"](self.folder / "cpu.json", START, FINISH, {})
        self.change("memory", lambda d: d.update(warnings=["partial data"]))
        with self.assertRaises(ValueError):
            MOD["read_series"](self.folder / "memory.json", START, FINISH, {})

    def test_freshness(self):
        for end in ("2026-12-06T12:00:00Z", "2026-12-09T14:00:00Z", "2026-12-09T12:00:01Z"):
            with self.subTest(end=end), self.assertRaises(ValueError):
                MOD["bounds"](end, NOW)

    def test_no_attestations_inferred(self):
        # Exercise the transformation with a small stand-in for the canonical template.
        template = {"observed_at": None, "truenas": {"includes_backup_peak": None}, "redis": {"noeviction": None}}
        fake = {"TEMPLATE": None, "read_evidence": lambda _: template, "validate": lambda _: None,
                "SECTIONS": ("truenas", "redis")}
        with patch.object(runpy, "run_path", return_value=fake):
            result = MOD["evidence"](self.folder, MOUNT, END, NOW)
        self.assertEqual(result["truenas"]["min_available_mib"], 5120)
        self.assertEqual(result["truenas"]["min_idle_millicores"], 1250)
        self.assertEqual(result["truenas"]["free_data_mib"], 12288)
        self.assertIsNone(result["truenas"]["includes_backup_peak"])
        self.assertIsNone(result["redis"]["noeviction"])


if __name__ == "__main__":
    unittest.main()
