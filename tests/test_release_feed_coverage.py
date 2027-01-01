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
        catalog = fixture()
        catalog["entities"][0]["metadata"] = {"annotations": {audit.ANNOTATION: FEED}}
        catalog["catalogRevision"] = audit.catalog_revision(catalog["entities"])
        result = audit.report(catalog, {FEED: FEED, OTHER: OTHER})
        rows = {row["entityRef"]: row for row in result["services"]}
        self.assertEqual(rows[REF]["upstreamFeed"], FEED)
        self.assertEqual(rows[REF]["coverage"], "declared")
        self.assertEqual(rows[UNMAPPED]["coverage"], "source_unmapped")
        self.assertTrue(all(row["releaseEvidence"] == row["opencveEvidence"] == "NOT_RUN" for row in rows.values()))
        self.assertEqual(result["unlinkedFeeds"], [OTHER])
        self.assertEqual(result, audit.report(catalog, {OTHER: OTHER, FEED: FEED}))

    def test_stale_catalog_and_invalid_bindings_fail_closed(self):
        catalog = fixture()
        catalog["catalogRevision"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "revision"):
            audit.report(catalog, {})
        catalog = fixture()
        catalog["entities"][0]["metadata"] = {"annotations": {audit.ANNOTATION: "http://example.test/unsafe"}}
        catalog["catalogRevision"] = audit.catalog_revision(catalog["entities"])
        with self.assertRaises(ValueError):
            audit.report(catalog, {})

    def test_opml_rejects_duplicate_and_credential_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feeds.opml"
            for urls in ([FEED, FEED], ["https://user:pw@example.test/feed"], ["https://example.test/feed?token=redacted"]):
                with self.subTest(urls=urls):
                    items = "".join(f'<outline xmlUrl="{url}" />' for url in urls)
                    path.write_text(f"<opml><head><title>Releases</title></head><body>{items}</body></opml>", encoding="utf-8")
                    with self.assertRaises(ValueError):
                        audit.opml_feeds(path)

    def test_duplicate_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.json"
            path.write_text('{"bindings": {}, "bindings": {}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                audit.read_json(path)

    def test_release_sources_match_deployed_products_not_deployment_repository(self):
        result = audit.report(
            audit.read_json(ROOT / "catalog/generated/entities.json"),
            audit.opml_feeds(ROOT / "config/freshrss/opml/releases.opml"),
        )
        rows = {row["entityRef"]: row for row in result["services"]}
        products = {
            "cyberbro": "stanfrbd/cyberbro",
            "mcp-cyberbro": "stanfrbd/mcp-cyberbro",
            "dependency-track": "DependencyTrack/frontend",
            "dependency-track-api": "DependencyTrack/dependency-track",
            "langflow": "langflow-ai/openrag",
            "openrag-backend": "langflow-ai/openrag",
            "openrag-frontend": "langflow-ai/openrag",
            "ntopng-exporter": "aauren/ntopng-exporter",
            "pihole-dns-sync": "cajuclc/traefik-pihole-sync",
            "languagetool": "erikvl87/docker-languagetool",
            "site-alban": "AlbanAndrieu/nabla-site-alban",
            "site-bababou": "AlbanAndrieu/nabla-site-bababou",
            "litellm-albandrieu": "BerriAI/litellm",
            "scrutiny-collector-albandrieu": "analogj/scrutiny",
        }
        for name, repo in products.items():
            with self.subTest(name=name):
                row = rows[f"component:default/{name}"]
                self.assertEqual(row["upstreamFeed"], f"https://github.com/{repo}/releases.atom")
                self.assertEqual(row["coverage"], "declared")
                self.assertEqual(row["releaseEvidence"], "NOT_RUN")
        self.assertEqual(
            rows["component:default/garage-admin"]["upstreamFeed"],
            rows["component:default/garage"]["upstreamFeed"],
        )
        # The Confluent image and embedded OpenSearch need separate evidence.
        for ref in ("resource:default/kafka", "resource:default/opensearch"):
            self.assertEqual(rows[ref]["coverage"], "source_unmapped")

    def test_versioned_sources_cover_non_github_without_guessing(self):
        result = audit.report(
            audit.read_json(ROOT / "catalog/generated/entities.json"),
            audit.opml_feeds(ROOT / "config/freshrss/opml/releases.opml"),
        )
        rows = {row["entityRef"]: row for row in result["services"]}
        self.assertEqual(rows["component:default/garage"]["upstreamFeed"], (
            "https://git.deuxfleurs.fr/Deuxfleurs/garage/releases.rss"
        ))
        self.assertEqual(rows["resource:default/postgresql"]["upstreamFeed"], (
            "https://www.postgresql.org/versions.rss"
        ))
        self.assertEqual(rows["component:default/opencve"]["upstreamFeed"], (
            "https://github.com/opencve/opencve/releases.atom"
        ))
        self.assertEqual(rows["component:default/opencve"]["opencveEvidence"], "NOT_RUN")
        self.assertGreater(result["summary"]["active"]["source_unmapped"], 0)


if __name__ == "__main__":
    unittest.main()
