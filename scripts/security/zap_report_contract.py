"""Shared ZAP producer/collector profile: HIGH rule IDs and origins only."""
from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

MAX_ALERTS = 500
MAX_SITES = 20
MAX_RAW_BYTES = 8_000_000
MAX_SAFE_BYTES = 1_000_000
RULE_ID = re.compile(r"[0-9]{1,10}")


def decode_report(raw: bytes) -> dict:
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate ZAP JSON key")
            value[key] = item
        return value

    def reject_constant(_value):
        raise ValueError("invalid ZAP JSON constant")

    report = json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)
    if not isinstance(report, dict):
        raise ValueError("invalid ZAP envelope")
    return report


def origin(value: object, hosts: set[str]) -> str:
    if not isinstance(value, str):
        raise ValueError("invalid ZAP origin")
    target = urlsplit(value)
    canonical = f"https://{target.hostname}"
    if target.hostname not in hosts or value not in {
        canonical, canonical + "/", canonical + ":443", canonical + ":443/",
    }:
        raise ValueError("ZAP origin outside allowlist")
    return canonical


def project(report: dict, hosts: set[str]) -> dict:
    """Never copy raw HTTP fields, names, descriptions, paths or instances."""
    sites = report.get("site")
    if not isinstance(sites, list) or not 1 <= len(sites) <= MAX_SITES:
        raise ValueError("missing or oversized ZAP site set")
    by_origin: dict[str, dict] = {}
    count = 0
    for site in sites:
        if not isinstance(site, dict):
            raise ValueError("invalid ZAP site")
        key = origin(site.get("@name"), hosts)
        alerts = site.get("alerts")
        if not isinstance(alerts, list) or len(alerts) > 2000:
            raise ValueError("invalid ZAP alerts")
        kept = by_origin.setdefault(key, {})
        for alert in alerts:
            if not isinstance(alert, dict):
                raise ValueError("invalid ZAP alert")
            risk = alert.get("riskcode")
            if type(risk) not in (int, str) or str(risk) not in {"0", "1", "2", "3"}:
                raise ValueError("invalid ZAP riskcode")
            if str(risk) != "3":
                continue
            rule = alert.get("pluginid")
            if type(rule) not in (int, str) or not RULE_ID.fullmatch(str(rule)):
                raise ValueError("invalid ZAP rule ID")
            rule = str(rule)
            if rule not in kept:
                count += 1
                if count > MAX_ALERTS:
                    raise ValueError("too many ZAP rules")
                kept[rule] = {
                    "pluginid": rule, "riskcode": "3", "alert": f"ZAP passive rule {rule}",
                }
    return {"site": [
        {"@name": key, "alerts": list(kept.values())} for key, kept in by_origin.items()
    ]}


def validate_minimized(report: dict, hosts: set[str]) -> None:
    """Consumer verifies exact fields, not just a successful sanitization."""
    if set(report) != {"site"}:
        raise ValueError("unexpected minimized ZAP fields")
    if project(report, hosts) != report:
        raise ValueError("noncanonical or unminimized ZAP report")
    # Python equality treats True and 1 alike; project enforces string IDs
    # and riskcodes via its canonical output, so no type coercion is accepted.
