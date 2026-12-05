"""Optional five-minute TrueNAS cron wake-up for FastAPI health transitions.

No notifications are sent here. The FastAPI homelab refresh applies Redis
deduplication and sends approved Apprise alerts after probe reconciliation.
Only --apply creates a TrueNAS cron entry; --check is offline/read-only.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
from urllib.request import build_opener, HTTPHandler, HTTPRedirectHandler, Request

CHECKOUT = Path("/mnt/cpool/compose/nabla-compose")
NAME = "nabla-fastapi-apprise-health-refresh"
COMMAND = (
    "python3 /mnt/cpool/compose/nabla-compose/"
    "scripts/truenas/reconcile-fastapi-apprise-alert-cron.py --run"
)
SPEC = {
    "description": NAME,
    "user": "root",
    "enabled": True,
    "stdout": True,
    "stderr": True,
    "schedule": {"minute": "*/5", "hour": "*", "dom": "*", "month": "*", "dow": "*"},
    "command": COMMAND,
}


class _NoRedirect(HTTPRedirectHandler):
    """A compromised local origin must not redirect an alert cron to WAN."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def wake_up() -> bool:
    """Issue a single non-blocking local refresh, never a public-facing probe."""
    url = "http://127.0.0.1:8091/api/health-board?refresh=true"
    request = Request(url, headers={"Accept": "application/json"})
    try:
        # HTTPHandler only; no HTTPS endpoint or user-provided redirect target.
        opener = build_opener(HTTPHandler, _NoRedirect)
        with opener.open(request, timeout=8) as response:
            return response.status == 200
    except Exception:
        return False


def _midclt(method: str, *args: object) -> object:
    cmd = ["midclt", "call", method, *(json.dumps(arg) for arg in args)]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(f"TrueNAS middleware call failed: {method}")
    return json.loads(result.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if args.check:
        print("CHECK", NAME, SPEC["schedule"], COMMAND)
        return 0
    if args.run:
        ok = wake_up()
        print("REFRESH_REQUESTED" if ok else "REFRESH_UNAVAILABLE")
        return 0 if ok else 1
    if os.geteuid() != 0 or CHECKOUT.is_symlink() or not (CHECKOUT / "config/truenas/custom-apps.yml").is_file():
        raise RuntimeError("run as root on the canonical TrueNAS checkout")
    from operational_profile_state import legacy_mutation
    with legacy_mutation():
        return register_job()


def register_job() -> int:
    existing = _midclt("cronjob.query")
    if not isinstance(existing, list):
        raise RuntimeError("invalid TrueNAS cron inventory")
    matches = [row for row in existing if isinstance(row, dict) and row.get("description") == NAME]
    if len(matches) > 1:
        raise RuntimeError("duplicate cron jobs; reconcile manually")
    if matches:
        keys = ("user", "command", "schedule", "enabled")
        if any(matches[0].get(key) != SPEC[key] for key in keys):
            raise RuntimeError("existing job drift; refuse overwrite")
        print("EXISTS", NAME)
        return 0
    _midclt("cronjob.create", SPEC)
    print("CREATED", NAME)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"REJECTED: {type(exc).__name__}") from None
