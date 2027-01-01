#!/usr/bin/env python3
"""Compare reviewed Backstage release identities with the managed Releases OPML.

Offline and read-only. This checks declaration coverage, not subscription health,
upstream release availability, security notices or installed version freshness.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from nabla_ops.catalog_exports import catalog_revision  # noqa: E402

ENTITY_REF = re.compile(r"(component|resource|api):[a-z0-9-]+/[a-z0-9-]+")
ANNOTATION = "albandrieu.com/upstream-release-feed"
STATE = "albandrieu.com/operational-state"


def feed_identity(raw: str) -> str:
    """Only case-fold GitHub repository identities, not arbitrary publisher paths."""
    url = urlsplit(raw)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment or url.query:
        raise ValueError("invalid HTTPS release feed")
    if url.hostname == "github.com" and url.netloc == "github.com" and not url.query:
        parts = url.path.split("/")
        if len(parts) == 4 and parts[-1] == "releases.atom" and all(parts[1:3]):
            return "https://github.com/" + "/".join(parts[1:3]).lower() + "/releases.atom"
    return raw


def opml_feeds(path: Path) -> dict[str, str]:
    root = ET.parse(path).getroot()
    if root.tag != "opml" or root.findtext("head/title") != "Releases":
        raise ValueError("expected Releases OPML, not a security-alert channel")
    feeds = {}
    for outline in root.findall(".//outline"):
        url = outline.get("xmlUrl")
        if url:
            key = feed_identity(url)
            if key in feeds:
                raise ValueError("duplicate release feed")
            feeds[key] = url
    if not feeds:
        raise ValueError("empty release feeds")
    return feeds


def unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read_json(path: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(result, dict):
        raise ValueError("expected JSON object")
    return result


def report(catalog: dict[str, Any], feeds: dict[str, str]) -> dict[str, Any]:
    revision = catalog.get("catalogRevision")
    if catalog.get("schemaVersion") != 2 or not isinstance(revision, str) or not revision:
        raise ValueError("expected a versioned V2 catalogue")
    entities = catalog.get("entities")
    if not isinstance(entities, list):
        raise ValueError("invalid V2 entity list")
    if catalog_revision(entities) != revision:
        raise ValueError("catalog revision mismatch")
    rows = []
    used = set()
    seen = set()
    for entity in entities:
        ref = entity["entityRef"]
        if not isinstance(ref, str) or ref in seen:
            raise ValueError("duplicate entityRef")
        seen.add(ref)
        metadata = entity.get("metadata", {})
        state = metadata.get("labels", {}).get(STATE)
        if entity.get("kind") not in {"Component", "Resource", "API"}:
            continue
        if not ENTITY_REF.fullmatch(ref):
            raise ValueError("invalid entityRef")
        upstream = metadata.get("annotations", {}).get(ANNOTATION)
        key = feed_identity(upstream) if upstream is not None else None
        status = "source_unmapped" if key is None else "declared" if key in feeds else "feed_missing"
        if key in feeds:
            used.add(key)
        rows.append({"entityRef": ref, "operationalState": state, "upstreamFeed": upstream, "coverage": status,
                     "releaseEvidence": "NOT_RUN", "opencveEvidence": "NOT_RUN"})
    rows.sort(key=lambda row: row["entityRef"])
    summary = {
        state: {status: sum(row["operationalState"] == state and row["coverage"] == status for row in rows)
                for status in ("declared", "feed_missing", "source_unmapped")}
        for state in ("active", "planned", "disabled", "retired")
    }
    return {
        "schemaVersion": 1,
        "catalogRevision": revision,
        "evidenceScope": "opml_declaration_only",
        "summary": summary,
        "services": rows,
        "unlinkedFeeds": sorted(url for key, url in feeds.items() if key not in used),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "catalog/generated/entities.json")
    parser.add_argument("--opml", type=Path, default=ROOT / "config/freshrss/opml/releases.opml")
    parser.add_argument("--check", action="store_true", help="validate and show counts")
    parser.add_argument("--require-complete", action="store_true", help="fail if an active entity is unresolved")
    args = parser.parse_args(argv)
    try:
        result = report(read_json(args.catalog), opml_feeds(args.opml))
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError) as exc:
        parser.exit(2, f"invalid release coverage input: {type(exc).__name__}\n")
    if args.check:
        print(json.dumps(result["summary"], sort_keys=True))
        print("NOT_RUN: subscription, freshness, CVE applicability and fixes.")
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    active = result["summary"]["active"]
    return int(args.require_complete and bool(active["feed_missing"] or active["source_unmapped"]))


if __name__ == "__main__":
    raise SystemExit(main())
