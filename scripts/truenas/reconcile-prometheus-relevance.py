#!/usr/bin/env python3
"""Enable or disable Prometheus metrics and alerts from the service catalogue.

A service listed in config/monitoring/prometheus-relevance.yml is "monitored"
(its rule files and scrape include files kept active) only while it is intended
to run. An intentionally stopped service (Sentry, a planned/disabled app) is
therefore not scraped and does not page. Relevance precedence, per service:

  1. explicit `monitored:` in the relevance file;
  2. config/truenas/custom-apps.yml `state` (stopped -> not monitored);
  3. catalog/generated/operator-inventory.json `status` (disabled/planned -> not monitored);
  4. otherwise monitored.

A monitored service keeps `<name>.rules.yml` / `<name>.scrape.yml`; a
non-monitored one keeps `<name>.rules.disabled.yml` / `<name>.scrape.disabled.yml`,
which the prometheus.yml globs (`rules/*.rules.yml`, `scrape/*.scrape.yml`) skip.

--check is offline and reports drift without touching files (exit 1 on drift).
--apply renames files to match the catalogue. Both read the repository only; the
hourly TrueNAS cron reloads Prometheus after a committed rules change.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import yaml

REPO = Path(__file__).resolve().parents[2]
RELEVANCE = REPO / "config/monitoring/prometheus-relevance.yml"
CUSTOM_APPS = REPO / "config/truenas/custom-apps.yml"
SERVICES = REPO / "catalog/generated/operator-inventory.json"

# kind -> (directory, enabled suffix, disabled suffix)
KINDS = {
    "rules": (REPO / "apps/prometheus/rules", ".rules.yml", ".rules.disabled.yml"),
    "scrapes": (REPO / "apps/prometheus/scrape", ".scrape.yml", ".scrape.disabled.yml"),
}


def custom_app_states() -> dict[str, str]:
    data = yaml.safe_load(CUSTOM_APPS.read_text(encoding="utf-8")) or {}
    return {a["name"]: a.get("state", "running") for a in data.get("apps", []) if "name" in a}


def service_statuses() -> dict[str, str]:
    data = json.loads(SERVICES.read_text(encoding="utf-8"))
    return {s["id"]: s.get("status") for s in data.get("services", []) if "id" in s}


def is_monitored(service: str, entry: dict, states: dict[str, str], statuses: dict[str, str]) -> bool:
    if "monitored" in entry:
        return bool(entry["monitored"])
    if states.get(service) == "stopped":
        return False
    if statuses.get(service) in ("disabled", "planned"):
        return False
    return True


def targets(relevance: dict) -> list[tuple[str, str, str]]:
    """Yield (service, kind, basename) for every managed rule/scrape file."""
    out = []
    for service, entry in (relevance.get("services") or {}).items():
        for kind in KINDS:
            for name in entry.get(kind, []) or []:
                out.append((service, kind, name))
    return out


def resolve(kind: str, name: str) -> tuple[Path, Path]:
    directory, on, off = KINDS[kind]
    return directory / f"{name}{on}", directory / f"{name}{off}"


def plan(relevance: dict, states: dict[str, str], statuses: dict[str, str]) -> list[dict]:
    rows = []
    entries = relevance.get("services") or {}
    for service, kind, name in targets(relevance):
        want = is_monitored(service, entries[service], states, statuses)
        enabled_path, disabled_path = resolve(kind, name)
        present = (enabled_path.exists(), disabled_path.exists())
        if present == (True, True):
            raise RuntimeError(f"{name} {kind}: both enabled and disabled files exist")
        if present == (False, False):
            raise RuntimeError(f"{name} {kind}: neither {enabled_path.name} nor {disabled_path.name} exists")
        currently_enabled = present[0]
        rows.append({
            "service": service, "kind": kind, "name": name, "want_enabled": want,
            "is_enabled": currently_enabled, "drift": currently_enabled != want,
            "src": (enabled_path if currently_enabled else disabled_path),
            "dst": (enabled_path if want else disabled_path),
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="report drift, change nothing (exit 1 on drift)")
    group.add_argument("--apply", action="store_true", help="rename files to match the catalogue")
    args = parser.parse_args(argv)

    relevance = yaml.safe_load(RELEVANCE.read_text(encoding="utf-8")) or {}
    rows = plan(relevance, custom_app_states(), service_statuses())

    drifted = [r for r in rows if r["drift"]]
    for r in rows:
        state = "monitored" if r["want_enabled"] else "silenced"
        mark = "DRIFT" if r["drift"] else "ok"
        print(f"{mark}: {r['service']} {r['kind']}/{r['name']} -> {state}")

    if args.check:
        if drifted:
            print(f"{len(drifted)} file(s) out of sync; run --apply", file=sys.stderr)
            return 1
        print("Prometheus relevance is synchronized")
        return 0

    for r in drifted:
        r["src"].rename(r["dst"])
        print(f"RENAMED: {r['src'].name} -> {r['dst'].name}")
    print(f"applied {len(drifted)} change(s)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError) as exc:
        raise SystemExit(f"REJECTED: {exc}") from None
