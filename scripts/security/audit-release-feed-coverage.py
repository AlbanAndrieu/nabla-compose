#!/usr/bin/env python3
"""Compare explicit FreshRSS Release bindings with the canonical V2 catalog offline."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from nabla_ops.catalog_exports import catalog_revision  # noqa: E402

ENTITY_REF = re.compile(r"(component|resource|api):[a-z0-9-]+/[a-z0-9-]+")
KINDS = {"Component", "Resource", "API"}


def unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def release_urls(path: Path) -> set[str]:
    root = ET.parse(path).getroot()
    if root.tag != "opml" or root.findtext("head/title") != "Releases":
        raise ValueError("expected Releases OPML")
    urls = [node.get("xmlUrl") for node in root.iter("outline") if node.get("xmlUrl")]
    if not urls or len(urls) != len(set(urls)):
        raise ValueError("empty or duplicate release feeds")
    for url in urls:
        if not isinstance(url, str):
            raise ValueError("invalid feed URL")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("release feed must be a public HTTPS URL without credentials or query")
    return {url for url in urls if isinstance(url, str)}


def coverage(catalog: dict, feeds: set[str], manifest: dict) -> dict:
    entities = catalog.get("entities")
    if catalog.get("schemaVersion") != 2 or not isinstance(entities, list):
        raise ValueError("expected Catalog V2")
    revision = catalog_revision(entities)
    if revision != catalog.get("catalogRevision"):
        raise ValueError("catalog revision mismatch")
    refs = set()
    for entity in entities:
        if entity.get("kind") not in KINDS:
            continue
        ref = entity.get("entityRef")
        if not isinstance(ref, str) or not ENTITY_REF.fullmatch(ref) or ref in refs:
            raise ValueError("invalid or duplicate catalog identity")
        refs.add(ref)
    bindings = manifest.get("bindings")
    if manifest.get("schemaVersion") != 1 or not isinstance(bindings, dict):
        raise ValueError("invalid release binding manifest")
    by_ref: dict[str, list[str]] = {}
    for url, targets in bindings.items():
        if url not in feeds or not isinstance(targets, list) or not targets:
            raise ValueError("binding refers to absent feed or empty target list")
        if not all(isinstance(ref, str) and ref in refs for ref in targets) or len(set(targets)) != len(targets):
            raise ValueError("unknown or duplicate binding target")
        for ref in targets:
            by_ref.setdefault(ref, []).append(url)
    rows = [
        {"entityRef": ref, "mappingStatus": "mapped" if ref in by_ref else "unmapped",
         "releaseFeedUrls": sorted(by_ref.get(ref, [])), "releaseEvidence": "NOT_RUN",
         "opencveEvidence": "NOT_RUN"}
        for ref in sorted(refs)
    ]
    counts = Counter(row["mappingStatus"] for row in rows)
    return {
        "schema": "nabla.release-feed-coverage.v1",
        "catalogRevision": revision,
        "scope": "declared_catalog_only",
        "counts": {"entities": len(rows), "mapped": counts["mapped"], "unmapped": counts["unmapped"],
                   "feeds": len(feeds), "unboundFeeds": len(feeds - bindings.keys())},
        "entities": rows,
        "unboundFeedUrls": sorted(feeds - bindings.keys()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="validate and show counts instead of JSON")
    args = parser.parse_args()
    try:
        report = coverage(
            read_json(ROOT / "catalog/generated/entities.json"),
            release_urls(ROOT / "config/freshrss/opml/releases.opml"),
            read_json(ROOT / "config/freshrss/release-bindings.json"),
        )
    except (OSError, ValueError, ET.ParseError) as exc:
        print(f"ERROR: invalid versioned release coverage: {type(exc).__name__}", file=sys.stderr)
        return 2
    if args.check:
        print("Release mapping contract: " + json.dumps(report["counts"], sort_keys=True))
        print("NOT_RUN: subscription, freshness, CVE applicability and fixes.")
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
