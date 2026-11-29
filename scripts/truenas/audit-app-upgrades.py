#!/usr/bin/env python3
"""Read-only TrueNAS app update inventory, with Backstage V2 intent.

This script does not check compatibility, apply upgrades or disclose App config.
Use --input-json for offline snapshots and --json for machine-readable output.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "catalog/generated/entities.json"
FIELDS = ("name", "state", "version", "human_version", "latest_version",
          "upgrade_available", "image_updates_available", "custom_app")


def load_apps(path: Path | None) -> list[dict[str, Any]]:
    if path:
        raw = json.loads(path.read_text(encoding="utf-8"))
    else:
        result = subprocess.run(
            ["midclt", "call", "app.query"], text=True, capture_output=True,
            check=True, timeout=60,
        )
        raw = json.loads(result.stdout)
    if not isinstance(raw, list):
        raise ValueError("app.query must return an array")
    if any(not isinstance(item, dict) for item in raw):
        raise ValueError("app.query contains non-object entries")
    return raw


def catalog_apps(path: Path) -> dict[str, dict[str, str]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    mapped: dict[str, dict[str, str]] = {}
    for entry in raw.get("entities", []):
        metadata = entry.get("metadata") or {}
        runtime = (entry.get("x-nabla") or {}).get("runtime") or {}
        if runtime.get("provider") == "truenas-app":
            app_id = runtime.get("appId") or metadata.get("name")
        elif entry.get("kind") == "Component" and not runtime:
            # Native TrueNAS catalog Apps may use their exact Backstage name.
            # This is catalog intent, not proof an App is installed.
            app_id = metadata.get("name")
        else:
            continue
        if not isinstance(app_id, str) or not app_id:
            continue
        if app_id in mapped:
            continue  # ambiguous: multiple component rows may map to a single app
        mapped[app_id] = {
            "entityRef": entry.get("entityRef") or "",
            "operational_state": (metadata.get("labels") or {}).get(
                "albandrieu.com/operational-state", "unverified"
            ),
        }
    return mapped


def inventory(apps: list[dict[str, Any]], mapped: dict[str, dict[str, str]]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for app in apps:
        name = app.get("name") or app.get("id")
        if not isinstance(name, str) or not name:
            continue
        row = {field: app.get(field) for field in FIELDS}
        row["name"] = name
        row.update(mapped.get(name) or {"entityRef": None, "operational_state": "unverified"})
        row["compatibility"] = "not_assessed"
        row["upgrade_policy"] = (
            "manual_only" if row["operational_state"] == "retired"
            else "review_backup_release_notes_then_canary"
        )
        rows.append(row)
    rows.sort(key=lambda item: item["name"].lower())
    return {
        "schemaVersion": 1,
        "source": "truenas:app.query",
        "read_only": True,
        "summary": {
            "installed": len(rows),
            "catalog_upgrade_available": sum(x["upgrade_available"] is True for x in rows),
            "image_updates_available": sum(x["image_updates_available"] is True for x in rows),
            "unknown_upgrade_status": sum(x["upgrade_available"] is None for x in rows),
            "retired": sum(x["operational_state"] == "retired" for x in rows),
        },
        "apps": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-json", type=Path, help="Offline app.query snapshot")
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()
    output = inventory(load_apps(args.input_json), catalog_apps(args.catalog))
    if args.json:
        print(json.dumps(output, indent=2, sort_keys=True))
    else:
        print("Name | Current | Latest | Catalog | Image | Lifecycle | Compatibility")
        for item in output["apps"]:
            print(" | ".join(str(item.get(key) if item.get(key) is not None else "?")
                           for key in ("name", "human_version", "latest_version",
                                       "upgrade_available", "image_updates_available",
                                       "operational_state", "compatibility")))
        print("SUMMARY:", json.dumps(output["summary"], sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError,
            subprocess.SubprocessError) as exc:
        print(f"UNVERIFIED: {exc}", file=sys.stderr)
        raise SystemExit(2) from None
