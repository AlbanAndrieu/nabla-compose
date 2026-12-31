"""Offline regression for explicit catalog/OPML release correlation."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "release_coverage", ROOT / "scripts/security/audit-release-feed-coverage.py"
)
assert spec is not None and spec.loader is not None
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

FEED = "https://example.test/releases.rss"
OTHER = "https://example.test/other.atom"
REF = "component:default/example"
UNMAPPED = "resource:default/example"


def fixture() -> dict:
    entities = [
        {"kind": "Component", "entityRef": REF},
        {"kind": "Resource", "entityRef": UNMAPPED},
        {"kind": "Group", "entityRef": "group:default/team"},
    ]
    return {"schemaVersion": 2, "entities": entities, "catalogRevision": audit.catalog_revision(entities)}


class ReleaseFeedCoverageTest(unittest.TestCase):
    def test_exact_identity_no_health_inference(self):
        manifest = {"schemaVersion": 1, "bindings": {FEED: [REF]}}
        result = audit.coverage(fixture(), {FEED, OTHER}, manifest)
        self.assertEqual(result["counts"], {
            "entities": 2, "mapped": 1, "unmapped": 1, "feeds": 2, "unboundFeeds": 1,
        })
        rows = {row["entityRef"]: row for row in result["entities"]}
        self.assertEqual(rows[REF]["releaseFeedUrls"], [FEED])
        self.assertEqual(rows[UNMAPPED]["mappingStatus"], "unmapped")
        self.assertEqual(rows[UNMAPPED]["releaseFeedUrls"], [])
        self.assertTrue(all(row["releaseEvidence"] == row["opencveEvidence"] == "NOT_RUN" for row in rows.values()))
        self.assertEqual(result["unboundFeedUrls"], [OTHER])
        self.assertEqual(result, audit.coverage(fixture(), {OTHER, FEED}, manifest))

    def test_stale_catalog_and_invalid_bindings_fail_closed(self):
        for bindings in ({OTHER: [REF]}, {FEED: ["component:default/missing"]},
                         {FEED: [REF, REF]}, {FEED: []}):
            with self.subTest(bindings=bindings), self.assertRaises(ValueError):
                audit.coverage(fixture(), {FEED}, {"schemaVersion": 1, "bindings": bindings})
        catalog = fixture()
        catalog["catalogRevision"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "revision"):
            audit.coverage(catalog, {FEED}, {"schemaVersion": 1, "bindings": {}})

    def test_opml_rejects_duplicate_and_credential_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feeds.opml"
            for urls in ([FEED, FEED], ["https://user:pw@example.test/feed"], ["https://example.test/feed?token=redacted"]):
                with self.subTest(urls=urls):
                    items = "".join(f'<outline xmlUrl="{url}" />' for url in urls)
                    path.write_text(f"<opml><head><title>Releases</title></head><body>{items}</body></opml>", encoding="utf-8")
                    with self.assertRaises(ValueError):
                        audit.release_urls(path)

    def test_duplicate_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.json"
            path.write_text('{"bindings": {}, "bindings": {}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                audit.read_json(path)

    def test_versioned_sources_cover_non_github_without_guessing(self):
        result = audit.coverage(
            audit.read_json(ROOT / "catalog/generated/entities.json"),
            audit.release_urls(ROOT / "config/freshrss/opml/releases.opml"),
            audit.read_json(ROOT / "config/freshrss/release-bindings.json"),
        )
        rows = {row["entityRef"]: row for row in result["entities"]}
        self.assertEqual(rows["component:default/garage"]["releaseFeedUrls"], [
            "https://git.deuxfleurs.fr/Deuxfleurs/garage/releases.rss",
        ])
        self.assertEqual(rows["resource:default/postgresql"]["releaseFeedUrls"], [
            "https://www.postgresql.org/versions.rss",
        ])
        self.assertEqual(rows["component:default/opencve"]["releaseFeedUrls"], [
            "https://github.com/opencve/opencve/releases.atom",
        ])
        self.assertEqual(rows["component:default/opencve"]["opencveEvidence"], "NOT_RUN")
        self.assertGreater(result["counts"]["unmapped"], 0)


if __name__ == "__main__":
    unittest.main()
