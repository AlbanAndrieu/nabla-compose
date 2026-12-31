from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sync_openclaw_catalog", ROOT / "scripts/sync-openclaw-catalog.py")
assert spec is not None
sync = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(sync)


class OpenClawReleaseCatalog(unittest.TestCase):
    def test_snapshot_matches_gitlink_and_all_projections(self) -> None:
        sync.check(ROOT)
        snapshot = json.loads((ROOT / sync.SNAPSHOT).read_text())
        folder = ROOT / "catalog/generated"
        catalog = json.loads((folder / "entities.json").read_text())
        entities = {item["entityRef"]: item for item in catalog["entities"]}
        for name, image in (("openclaw", snapshot["gatewayImage"]), ("openclaw-devbox", snapshot["devboxImage"])):
            annotations = entities[f"component:default/{name}"]["metadata"]["annotations"]
            self.assertEqual(annotations["albandrieu.com/source-revision"], snapshot["revision"])
            self.assertEqual(annotations["albandrieu.com/declared-image"], image)
        self.assertEqual(entities["component:default/openclaw"]["x-nabla"]["runtime"]["image"], snapshot["gatewayImage"])
        for name in ("identity-map.json", "operator-inventory.json"):
            self.assertEqual(json.loads((folder / name).read_text())["catalogRevision"], catalog["catalogRevision"])
        cdx = json.loads((folder / "homelab.cdx.json").read_text())
        self.assertIn({"name": "nabla:catalog-revision", "value": catalog["catalogRevision"]}, cdx["metadata"]["properties"])

    def test_stale_snapshot_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "catalog").mkdir()
            (root / sync.SNAPSHOT).write_text((ROOT / sync.SNAPSHOT).read_text())
            with patch.object(sync, "pinned_revision", return_value="a" * 40):
                with self.assertRaisesRegex(ValueError, "stale"):
                    sync.check(root)

    def test_submodule_renovate_rule_is_scoped(self) -> None:
        config = json.loads((ROOT / "renovate.json").read_text())
        rules = [r for r in config["packageRules"] if r.get("matchManagers") == ["git-submodules"]]
        self.assertFalse(rules[0]["enabled"])
        self.assertEqual(rules[1]["matchDepNames"], ["apps/openclaw"])
        self.assertIn("{{{newDigest}}}", rules[1]["postUpgradeTasks"]["commands"][0])
        self.assertEqual(rules[1]["postUpgradeTasks"]["executionMode"], "update")
        self.assertFalse(rules[1]["automerge"])


if __name__ == "__main__":
    unittest.main()
