#!/usr/bin/env python3
"""Reconcile the LiteLLM team and per-guest budgets of the outside guests.

Run with sudo on TrueNAS from the canonical checkout. Read-only plan by default.
--apply creates the missing team, and for each ACTIVE guest a customer capped by a
budget object; it never raises, resets or replaces an existing budget (MISMATCH).
Open WebUI forwards X-OpenWebUI-User-Email, which LiteLLM maps to that customer.

The team cap only covers keys issued in the team. Until Open WebUI uses such a key
(add-expiring-guest-access, task 3.2), only the per-guest cap limits its calls.
Prints guest ids and states, never an address or a key.
"""
import argparse
import importlib.util
from pathlib import Path
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]
IDENTITIES = Path("/mnt/cpool/secrets/runtime/guest-access/identities.json")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guests = _load("guest_access", ROOT / "scripts/access/guest_access.py")
lib = _load("guest_litellm_lib", ROOT / "scripts/truenas/provision-openclaw-litellm-keys.py")


def team_state(master: str, policy: dict) -> str:
    status, payload = lib.request("/team/list", master)
    if status != 200 or not isinstance(payload, list):
        return "UNVERIFIED"
    teams = [team for team in payload if team.get("team_alias") == policy["teamAlias"]]
    if not teams:
        return "MISSING"
    team = teams[0]
    same = (len(teams) == 1 and team.get("models") == policy["models"]
            and team.get("max_budget") == policy["teamBudgetUsd"]
            and team.get("budget_duration") == policy["budgetDuration"])
    return "VERIFIED" if same else "MISMATCH"


def ensure_team(master: str, policy: dict, apply: bool) -> str:
    current = team_state(master, policy)
    if current == "MISSING" and apply:
        lib.request("/team/new", master, {
            "team_alias": policy["teamAlias"], "models": policy["models"],
            "max_budget": policy["teamBudgetUsd"], "budget_duration": policy["budgetDuration"],
            "metadata": {"managed_by": "nabla-compose", "purpose": policy["teamAlias"]}})
        current = team_state(master, policy)
    return current


def customer_state(master: str, address: str, policy: dict) -> str:
    status, payload = lib.request("/customer/info?" + urllib.parse.urlencode({"end_user_id": address}), master)
    if status == 404:
        return "MISSING"
    info = payload.get("info", payload) if isinstance(payload, dict) else None
    if status != 200 or not isinstance(info, dict):
        return "UNVERIFIED"
    budget = info.get("litellm_budget_table") or info
    same = (budget.get("max_budget") == policy["guestBudgetUsd"]
            and budget.get("budget_duration") == policy["budgetDuration"])
    return "VERIFIED" if same else "MISMATCH"


def ensure_customer(master: str, address: str, policy: dict, apply: bool) -> str:
    current = customer_state(master, address, policy)
    if current == "MISSING" and apply:
        budget_id = "%s-%susd-%s" % (policy["teamAlias"], policy["guestBudgetUsd"], policy["budgetDuration"])
        # An existing budget object of that id is reused, never changed.
        lib.request("/budget/new", master, {"budget_id": budget_id, "max_budget": policy["guestBudgetUsd"],
                                            "budget_duration": policy["budgetDuration"]})
        lib.request("/customer/new", master, {"user_id": address, "budget_id": budget_id})
        current = customer_state(master, address, policy)
    return current


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--identities", type=Path, default=IDENTITIES)
    args = parser.parse_args(argv)
    registry = guests.load()
    policy = registry["litellm"]
    active = [g["id"] for g in registry["guests"] if guests.state(g, guests.today()) == "ACTIVE"]
    addresses = guests.identities(args.identities) if active else {}
    if set(active) - set(addresses):
        print("guest_identities=INCOMPLETE")
        return 2
    master = (lib.container_environment() or {}).get("LITELLM_MASTER_KEY")
    if not master:
        print("litellm_master_key=unavailable")
        return 2
    states = {"team": ensure_team(master, policy, args.apply)}
    for guest_id in active:
        states[guest_id] = ensure_customer(master, addresses[guest_id], policy, args.apply)
    for label, value in states.items():
        print(f"{label}={value}")
    return 0 if set(states.values()) == {"VERIFIED"} else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError) as exc:
        print("guest_litellm=REFUSED; " + type(exc).__name__)
        sys.exit(2)
