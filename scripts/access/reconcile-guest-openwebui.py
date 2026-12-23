#!/usr/bin/env python3
"""Reconcile the Open WebUI accounts of the outside guests.

Group `external-guests` holds the ACTIVE guests only, without API key permission,
and reads the approved base model. A guest who is EXPIRED, or no longer listed,
leaves the group and goes back to role `pending`, which Open WebUI refuses. The
account and its chats are kept: deleting them is an owner decision.

--check is read-only (exit 2 on drift); --apply converges. An existing account
outside the group is never taken over. A new account gets a random password that
is never shown: the owner sets the first one in the admin panel. Admin access as
in reconcile-site-support.py. Prints guest ids and counts, never an address.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import secrets
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guests = _load("guest_access", ROOT / "scripts/access/guest_access.py")
site = _load("site_support", ROOT / "scripts/openwebui/reconcile-site-support.py")
GROUP = "external-guests"
PERMISSIONS = {"features": {"api_keys": False}}


def set_role(api, user: dict, role: str) -> None:
    api.call("POST", f"/api/v1/users/{user['id']}/update", {
        "name": user["name"], "email": user["email"], "role": role,
        "profile_image_url": user.get("profile_image_url") or "/user.png"})


def reconcile(api, active: dict[str, str], model: str, apply: bool) -> list[str]:
    """Return the drift found; with apply, correct it. active maps guest id to address."""
    drift: list[str] = []
    group = site.find(site.items(api.call("GET", "/api/v1/groups/"), "groups"), name=GROUP)
    if group is None:
        if not active:
            return drift
        drift.append("group missing")
        if not apply:
            return drift + [f"{guest_id} missing" for guest_id in active]
        body = {"name": GROUP, "description": "Outside guests with an end date (guest-access.json)."}
        group = api.call("POST", "/api/v1/groups/create", body)
        api.call("POST", f"/api/v1/groups/id/{group['id']}/update", {**body, "permissions": PERMISSIONS})
    path = f"/api/v1/groups/id/{group['id']}/users"
    members = {m["id"] for m in site.items(api.call("POST", path), "users")}
    wanted: set[str] = set()
    for guest_id, address in active.items():
        query = urllib.parse.urlencode({"query": address})
        user = site.find(site.items(api.call("GET", f"/api/v1/users/?{query}"), "users"), email=address)
        if user and user["id"] not in members and user.get("role") != "pending":
            raise RuntimeError(f"{guest_id}: this address already has an account outside the guest group")
        if user and user["id"] in members and user.get("role") == "user":
            wanted.add(user["id"])
            continue
        drift.append(f"{guest_id} not active")
        if not apply:
            if user:
                wanted.add(user["id"])
            continue
        if user is None:
            user = api.call("POST", "/api/v1/auths/add", {
                "name": guest_id, "email": address, "password": secrets.token_urlsafe(32), "role": "user"})
        elif user.get("role") != "user":
            set_role(api, user, "user")
        if user["id"] not in members:
            api.call("POST", path + "/add", {"user_ids": [user["id"]]})
        wanted.add(user["id"])
    revoked = sorted(members - wanted)
    if revoked:
        drift.append(f"{len(revoked)} access(es) to revoke")
        if apply:
            # Guest accounts are named after their id: this search returns their full records.
            accounts = {u["id"]: u for u in site.items(api.call("GET", "/api/v1/users/?query=guest-"), "users")}
            if set(revoked) - set(accounts):
                raise RuntimeError("a group member is not a guest account: close it by hand in the admin panel")
            for user_id in revoked:  # close the account first: leaving the group is not enough
                set_role(api, accounts[user_id], "pending")
            api.call("POST", path + "/remove", {"user_ids": revoked})
    if active:
        current = api.call("GET", "/api/v1/models/model?" + urllib.parse.urlencode({"id": model})) or {}
        if ("group", group["id"], "read") not in site.grants(current):
            drift.append(f"model {model} not readable")
            if apply:  # the update replaces the whole list: keep the grants already there
                kept = [{"principal_type": t, "principal_id": i, "permission": p} for t, i, p in site.grants(current)]
                api.call("POST", "/api/v1/models/model/access/update", {
                    "id": model, "name": current.get("name") or model,
                    "access_grants": [*kept, {"principal_type": "group", "principal_id": group["id"], "permission": "read"}]})
    return drift


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--identities", type=Path, required=True)
    args = parser.parse_args(argv)
    registry = guests.load()
    ids = [g["id"] for g in registry["guests"]
           if "openwebui" in g["apps"] and guests.state(g, guests.today()) == "ACTIVE"]
    addresses = guests.identities(args.identities) if ids else {}
    active = {guest_id: addresses[guest_id] for guest_id in ids}
    api = site.Api(os.environ.get("OPEN_WEBUI_URL") or site.DEFAULT_URL, os.environ.get("OPEN_WEBUI_API_KEY", ""))
    email, password = os.environ.get("OPEN_WEBUI_EMAIL", ""), os.environ.get("OPEN_WEBUI_PASSWORD", "")
    if email and password:
        api.token = api.call("POST", "/api/v1/auths/signin", {"email": email, "password": password}, token="")["token"]
    if not api.token:
        raise RuntimeError("set OPEN_WEBUI_EMAIL and OPEN_WEBUI_PASSWORD (admin), or OPEN_WEBUI_API_KEY")
    model = registry["litellm"]["models"][0]
    drift = reconcile(api, active, model, args.apply)
    for line in drift:
        print(("CORRECTED: " if args.apply else "DRIFT: ") + line)
    if args.apply:
        drift = reconcile(api, active, model, False)
    print("guest_openwebui=" + ("DRIFT" if drift else "VERIFIED"))
    return 2 if drift else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        print(f"guest_openwebui=REFUSED; {exc if isinstance(exc, RuntimeError) else type(exc).__name__}")
        sys.exit(2)
