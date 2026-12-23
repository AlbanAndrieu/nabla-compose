#!/usr/bin/env python3
"""Validate terraform/cloudflare/guest-access.json, the registry of outside guests.

Adding, extending or ending an access is a reviewed commit to that file. It never
holds an identity (the repository is public): e-mail addresses stay in a private
file outside Git, {"guest-id": "address"}, mode 0600, read by the reconcilers.

--check is offline and exits 2 on an invalid registry. With --fail-expired it exits
3 while an expired guest is still listed: remove the entry, then run the reconcilers.
"""
import argparse
from datetime import date, datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "terraform/cloudflare/guest-access.json"
APPS = {"openwebui", "openrag", "openhands", "bababou-documents"}
ROLES = {"lawyer", "expert", "authority", "association", "other"}
GUEST_KEYS = {"id", "role", "startsOn", "expiresOn", "apps", "documents"}
# Neutral ids only: no name, no address.
GUEST_ID = re.compile(r"^guest-(?:%s)-[0-9]{2}$" % "|".join(sorted(ROLES)))
DOCUMENT = re.compile(r"^(?:SITE-DOC-[0-9a-f]{16}|NRE-PROOF-[0-9]{4})$")


def load_script(name: str, path: Path):
    """Load a sibling script whose hyphenated file name cannot be imported."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def today() -> date:
    return datetime.now(timezone.utc).date()


def errors(registry: dict) -> list[str]:
    found: list[str] = []
    llm, apps = registry["litellm"], registry["apps"]
    if llm["models"] != ["gpt-4.1"]:
        found.append("litellm.models: only gpt-4.1 is approved for guests")
    if not 0 < llm["guestBudgetUsd"] <= llm["teamBudgetUsd"] <= 20 or llm["budgetDuration"] != "30d":
        found.append("litellm: budgets must satisfy 0 < guest <= team <= 20 USD per 30d")
    if set(apps) != APPS:
        found.append("apps: unexpected list")
    if any(app["ready"] is not True and not app.get("blocker") for app in apps.values()):
        found.append("apps: a closed app must state its blocker")
    if "@" in json.dumps(registry):
        found.append("registry: no e-mail address in this public repository")
    seen: set[str] = set()
    for index, guest in enumerate(registry["guests"]):
        label = f"guests[{index}]"  # never echo a possibly identifying value
        if set(guest) != GUEST_KEYS:
            found.append(f"{label}: keys must be exactly {sorted(GUEST_KEYS)}")
            continue
        if not GUEST_ID.match(guest["id"]) or guest["role"] not in ROLES or guest["id"].split("-")[1] != guest["role"]:
            found.append(f"{label}: id must be guest-<role>-NN")
        if guest["id"] in seen:
            found.append(f"{label}: duplicate id")
        seen.add(guest["id"])
        try:
            start, end = date.fromisoformat(guest["startsOn"]), date.fromisoformat(guest["expiresOn"])
        except (TypeError, ValueError):
            found.append(f"{label}: startsOn and expiresOn must be YYYY-MM-DD dates")
        else:
            if not 0 <= (end - start).days <= registry["maxAccessDays"]:
                found.append(f"{label}: access must end within {registry['maxAccessDays']} days")
        if not guest["apps"] or not set(guest["apps"]) <= APPS:
            found.append(f"{label}: unknown or missing app")
        else:
            found += [f"{label}: {app} is closed ({apps[app]['blocker']})"
                      for app in sorted(guest["apps"]) if app in apps and not apps[app]["ready"]]
        if any(not DOCUMENT.match(ref) for ref in guest["documents"]):
            found.append(f"{label}: documents must be public references, never paths or titles")
        if "bababou-documents" in guest["apps"] and not guest["documents"]:
            found.append(f"{label}: bababou-documents needs an explicit document list")
    return found


def load(path: Path | None = None) -> dict:
    registry = json.loads((path or REGISTRY).read_text(encoding="utf-8"))
    problems = errors(registry)
    if problems:
        raise ValueError("; ".join(problems))
    return registry


def state(guest: dict, on: date) -> str:
    if on < date.fromisoformat(guest["startsOn"]):
        return "PLANNED"
    return "EXPIRED" if on > date.fromisoformat(guest["expiresOn"]) else "ACTIVE"


def identities(path: Path) -> dict[str, str]:
    """Private id -> address map; refused when other users can read it."""
    if path.stat().st_mode & 0o077:
        raise ValueError("identity file must be mode 0600")
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, dict) or not all(isinstance(v, str) and v.count("@") == 1 for v in values.values()):
        raise ValueError("identity file must map guest ids to e-mail addresses")
    lowered = {key: value.strip().lower() for key, value in values.items()}
    if len(set(lowered.values())) != len(lowered):
        raise ValueError("two guests share an address")
    return lowered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--fail-expired", action="store_true")
    args = parser.parse_args(argv)
    try:
        registry = load()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"guest_access=INVALID; {type(exc).__name__}: {exc}")
        return 2
    states = [(guest["id"], state(guest, today()), guest["expiresOn"]) for guest in registry["guests"]]
    for guest_id, current, end in states:
        print(f"{guest_id}={current}; expires={end}")
    print(f"guest_access=CODED; guests={len(states)}; runtime=NOT_VERIFIED")
    return 3 if args.fail_expired and any(current == "EXPIRED" for _, current, _ in states) else 0


if __name__ == "__main__":
    sys.exit(main())
