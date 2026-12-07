"""Offline contracts for the OpenHands factory worker (taloswk01); no VM or node calls."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "prepare_factory_worker", ROOT / "scripts/truenas/prepare-talos-factory-worker.py")
assert spec is not None and spec.loader is not None
MODULE = importlib.util.module_from_spec(spec)
spec.loader.exec_module(MODULE)
DISK = "/dev/zvol/cpool/k8s/talos-vms/taloswk01-openhands"


def vms(state="STOPPED", memory=2048, floor=1024):
    return [{"id": 6, "name": "taloscp01", "memory": 6144, "min_memory": None,
             "status": {"state": "RUNNING"}},
            {"id": 7, "name": "taloswk01", "memory": memory, "min_memory": floor,
             "status": {"state": state}},
            {"id": 5, "name": "taloswk02", "memory": 2048, "min_memory": floor,
             "status": {"state": state}}]


class FactoryWorkerPlan(unittest.TestCase):
    def test_stopped_worker_gets_disk_memory_and_no_balloon(self):
        self.assertEqual(MODULE.plan(vms(), [], False), [
            ("create_zvol", MODULE.ZVOL), ("attach_disk", 7, DISK),
            ("update_memory", 7, "taloswk01", 4096), ("update_memory", 5, "taloswk02", 2048)])

    def test_converged_state_plans_nothing_even_running(self):
        converged = vms("RUNNING", floor=None)
        converged[1]["memory"] = 4096
        devices = [{"vm": 7, "attributes": {"dtype": "DISK", "path": DISK}}]
        self.assertEqual(MODULE.plan(converged, devices, True), [])

    def test_running_worker_is_never_changed(self):
        with self.assertRaisesRegex(ValueError, "STOPPED"):
            MODULE.plan(vms("RUNNING"), [], True)

    def test_disk_attached_to_another_vm_does_not_count(self):
        devices = [{"vm": 5, "attributes": {"dtype": "DISK", "path": DISK}}]
        self.assertIn(("attach_disk", 7, DISK), MODULE.plan(vms(), devices, True))


class FactoryWorkerTalosPatch(unittest.TestCase):
    def test_label_and_whole_disk_volume_outside_the_system_disk(self):
        machine, volume = yaml.safe_load_all(
            (ROOT / "config/talos/nodes/taloswk01-factory.yaml").read_text(encoding="utf-8"))
        self.assertEqual(machine["machine"]["nodeLabels"], {"node-role.nabla/factory-control": "true"})
        self.assertEqual((volume["kind"], volume["name"], volume["volumeType"]),
                         ("UserVolumeConfig", "openhands", "disk"))
        match = volume["provisioning"]["diskSelector"]["match"]
        self.assertIn('disk.dev_path == "/dev/vdb"', match)
        self.assertNotIn("vda", match)
        self.assertNotIn("system_disk", match)  # not a Talos 1.13 CEL attribute

    def test_recipes_dry_run_before_apply_on_the_worker_only(self):
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        check = justfile.split("talos-factory-worker-check:\n", 1)[1].split("\n\n", 1)[0]
        apply = justfile.split("talos-factory-worker-apply:\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("--dry-run", check)
        for recipe in (check, apply):
            self.assertIn("-n 172.17.0.51", recipe)
            self.assertIn("@config/talos/nodes/taloswk01-factory.yaml", recipe)
        self.assertIn("--mode=no-reboot", apply)


if __name__ == "__main__":
    unittest.main()
