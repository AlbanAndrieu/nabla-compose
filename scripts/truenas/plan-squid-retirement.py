"""Static Squid retirement gate; no middleware calls, no consumer inference."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]


def plan(inventory, manifest, optional):
    if (
        inventory.get("schemaVersion") != 2
        or not inventory.get("catalogRevision")
        or not inventory.get("operatorRevision")
        or inventory.get("identityBindings", {}).get("squid")
        != "component:default/squid"
    ):
        raise ValueError("invalid V2 Squid binding")
    services = [item for item in inventory["services"] if item["id"] == "squid"]
    apps = [item for item in manifest["apps"] if item["name"] == "squid"]
    if len(services) != 1 or len(apps) != 1:
        raise ValueError("ambiguous Squid identity")
    # Conservative: review all inbound non-observational references, even optional.
    incoming = [
        item
        for item in inventory["relations"]
        if item["target"] in {"squid", "component:default/squid"}
        and item["type"] not in {"observedBy"}
    ]
    status = services[0].get("status", "active")
    desired = apps[0]["state"]
    if status not in {"active", "disabled", "planned"} or desired not in {
        "running",
        "stopped",
    }:
        raise ValueError("unknown declared Squid state")
    scheduled = "squid" in optional
    ready = (
        status == "disabled" and desired == "stopped" and not scheduled and not incoming
    )
    return {
        "schemaVersion": 1,
        "entityRef": "component:default/squid",
        "catalogRevision": inventory["catalogRevision"],
        "operatorRevision": inventory["operatorRevision"],
        "declaredState": status,
        "desiredAppState": desired,
        "optionalRestartListed": scheduled,
        "inboundReferences": len(incoming),
        "staticStopPrerequisitesMet": ready,
        "runtimeConsumersVerified": False,
        "runtimeStopAuthorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-disabled", action="store_true")
    args = parser.parse_args()
    try:
        inventory = json.loads(
            (ROOT / "catalog/generated/operator-inventory.json").read_text()
        )
        manifest = yaml.safe_load((ROOT / "config/truenas/custom-apps.yml").read_text())
        optional_file = ROOT / "config/truenas/restore-optional-apps.txt"
        optional = {
            line.partition("#")[0].strip()
            for line in optional_file.read_text().splitlines()
        }
        result = plan(inventory, manifest, optional)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, yaml.YAMLError):
        print("REFUSED: invalid Squid retirement inputs", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 2 if args.require_disabled and not result["staticStopPrerequisitesMet"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
