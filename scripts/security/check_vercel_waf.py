#!/usr/bin/env python3
"""Fail-closed, read-only Vercel WAF baseline/acceptance check.

Never emits payloads, rule names, credentials, IPs, paths, or URLs. The JSON
may contain request metadata: supply it through stdin or a private file only.
With --with-bypass the live JSON also carries the Nuclei bypass token in clear:
it is only length-checked, never compared to a known value nor printed.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

TEAM = "team_3vukFMXCzaUZEyGAqLAGmXaf"
# site -> (Vercel project, hosts of its one rate-limit rule; None while it has no rule)
SITES = {
    "bababou": ("prj_9eUAYmWQtHFIRKIOBYsumhU3QLU0",
                {"bababou.com", "www.bababou.com", "bababou.albandrieu.com"}),
    "alban": ("prj_x6leAdsVXdHRcoG1zsSiy5pngEYa", None),
}
# Règle bypass du scan Nuclei (Bababou seulement) : un groupe, trois conditions.
BYPASS_HOST = "www.bababou.com"
BYPASS_HEADER = "x-nabla-scan-token"
BYPASS_AGENT = "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)"
MIN_TOKEN = 32
OWASP = {"sd", "gen", "sf", "java", "ma", "rfi", "rce", "php", "xss", "lfi", "sqli"}
BLOCK = {"rce", "xss", "sqli"}


class PolicyViolation(Exception):
    """Non-sensitive machine-readable check failure."""


def require(condition: bool, code: str) -> None:
    if not condition:
        raise PolicyViolation(code)


def mitigation_of(rule: object) -> dict:
    action = rule.get("action") if isinstance(rule, dict) else None
    mitigation = action.get("mitigate") if isinstance(action, dict) else None
    return mitigation if isinstance(mitigation, dict) else {}


def check_bypass_rule(rule: dict) -> None:
    require(rule.get("active") is True, "BYPASS_RULE_INACTIVE")
    groups = rule.get("conditionGroup")
    require(isinstance(groups, list) and len(groups) == 1 and isinstance(groups[0], dict),
            "BYPASS_CONDITION_DRIFT")
    conditions = groups[0].get("conditions")
    require(isinstance(conditions, list) and len(conditions) == 3, "BYPASS_CONDITION_DRIFT")
    by_type = {}
    for c in conditions:
        require(isinstance(c, dict) and isinstance(c.get("type"), str) and c.get("op") == "eq"
                and c.get("neg") in (None, False) and not c.get("values")
                and isinstance(c.get("value"), str), "BYPASS_CONDITION_DRIFT")
        by_type[c["type"]] = c
    require(set(by_type) == {"host", "header", "user_agent"} and len(by_type) == 3,
            "BYPASS_CONDITION_DRIFT")
    require(by_type["host"]["value"] == BYPASS_HOST and not by_type["host"].get("key"),
            "BYPASS_HOST_DRIFT")
    require(by_type["user_agent"]["value"] == BYPASS_AGENT
            and not by_type["user_agent"].get("key"), "BYPASS_USER_AGENT_DRIFT")
    header = by_type["header"]
    require(isinstance(header.get("key"), str) and header["key"].lower() == BYPASS_HEADER,
            "BYPASS_HEADER_DRIFT")
    token = header["value"]
    require(len(token) >= MIN_TOKEN and token == token.strip(), "BYPASS_TOKEN_WEAK")
    mitigation = mitigation_of(rule)
    require(mitigation.get("action") == "bypass" and mitigation.get("actionDuration") in (None, "")
            and not mitigation.get("rateLimit") and not mitigation.get("redirect"),
            "BYPASS_ACTION_DRIFT")


def inventory(payload: dict, site: str) -> dict:
    """Summarize existing exceptions without accepting drift or emitting values."""
    require(site in SITES, "UNKNOWN_SITE")
    if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
        payload = payload["result"]
    require(isinstance(payload, dict), "INVALID_PAYLOAD")
    require(payload.get("projectKey") == SITES[site][0] + "#active",
            "WRONG_PROJECT_OR_VERSION")
    require(payload.get("ownerId") == TEAM, "WRONG_TEAM")
    require(payload.get("firewallEnabled") is True, "FIREWALL_DISABLED")
    rules = payload.get("rules")
    ips = payload.get("ips")
    require(isinstance(rules, list) and isinstance(ips, list), "MISSING_RULE_INVENTORY")
    counts = {
        "custom_rules": len(rules),
        "ip_rules": len(ips),
        "active_bypass": 0,
        "inactive_bypass": 0,
        "nuclei_contract_matches": 0,
        "other_active_bypass": 0,
    }
    for rule in rules:
        require(isinstance(rule, dict) and isinstance(rule.get("active"), bool),
                "INVALID_CUSTOM_RULE")
        mitigation = mitigation_of(rule)
        require(isinstance(mitigation.get("action"), str), "INVALID_CUSTOM_RULE")
        if mitigation["action"] != "bypass":
            continue
        if not rule["active"]:
            counts["inactive_bypass"] += 1
            continue
        counts["active_bypass"] += 1
        if site == "bababou":
            try:
                check_bypass_rule(rule)
            except PolicyViolation:
                pass
            else:
                counts["nuclei_contract_matches"] += 1
                continue
        counts["other_active_bypass"] += 1
    return counts


def evaluate(payload: dict, phase: str, site: str = "bababou", bypass: bool = False) -> None:
    """Check the entire scoped active WAF, not only changes intended by IaC.

    `bypass` expects the Nuclei bypass rule in addition to the rate-limit rule.
    """
    require(phase in {"baseline", "rate-only", "enforced"}, "INVALID_PHASE")
    require(site in SITES, "UNKNOWN_SITE")
    project, expected_hosts = SITES[site]
    require(phase == "baseline" or expected_hosts is not None, "NO_RATE_RULE_FOR_SITE")
    require(not bypass or (site == "bababou" and phase != "baseline"), "NO_BYPASS_RULE_FOR_SITE")
    if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
        payload = payload["result"]
    require(isinstance(payload, dict), "INVALID_PAYLOAD")
    require(payload.get("projectKey") == project + "#active", "WRONG_PROJECT_OR_VERSION")
    require(payload.get("ownerId") == TEAM, "WRONG_TEAM")
    require(payload.get("firewallEnabled") is True, "FIREWALL_DISABLED")

    managed = payload.get("managedRules")
    require(isinstance(managed, dict), "MISSING_MANAGED_RULES")
    require(set(managed) == {"bot_protection"}, "UNEXPECTED_MANAGED_RULESET")
    bot = managed["bot_protection"]
    require(isinstance(bot, dict) and bot.get("active") is True and bot.get("action") == "challenge", "BOT_PROTECTION_DRIFT")

    crs = payload.get("crs")
    require(isinstance(crs, dict), "MISSING_OWASP_RULES")
    require(set(crs) == OWASP, "OWASP_INVENTORY_DRIFT")
    for name in sorted(OWASP):
        rule = crs[name]
        require(isinstance(rule, dict), "INVALID_OWASP_RULE")
        expected_action = "deny" if phase == "enforced" and name in BLOCK else "log"
        expected_active = name in (BLOCK | {"gen"})
        require(rule.get("action") == expected_action and rule.get("active") is expected_active,
                "OWASP_" + name.upper() + "_DRIFT")

    require(payload.get("ips") == [], "UNMANAGED_IP_RULES")
    rules = payload.get("rules")
    require(isinstance(rules, list), "MISSING_CUSTOM_RULES")
    if phase == "baseline":
        require(rules == [], "BASELINE_HAS_CUSTOM_RULES")
        return

    if bypass:
        require(len(rules) == 2 and all(isinstance(r, dict) for r in rules),
                "EXPECTED_RATE_AND_BYPASS_RULES")
        bypass_rules = [r for r in rules if mitigation_of(r).get("action") == "bypass"]
        require(len(bypass_rules) == 1, "EXPECTED_ONE_BYPASS_RULE")
        check_bypass_rule(bypass_rules[0])
        rules = [r for r in rules if r is not bypass_rules[0]]
    require(len(rules) == 1, "EXPECTED_ONE_RATE_RULE")
    rule = rules[0]
    require(isinstance(rule, dict) and rule.get("active") is True, "RATE_RULE_INACTIVE")
    groups = rule.get("conditionGroup")
    require(isinstance(groups, list) and len(groups) == len(expected_hosts), "RATE_SCOPE_DRIFT")
    hosts = []
    for group in groups:
        conditions = group.get("conditions") if isinstance(group, dict) else None
        require(isinstance(conditions, list) and len(conditions) == 1, "RATE_CONDITION_DRIFT")
        condition = conditions[0]
        require(isinstance(condition, dict) and condition.get("type") == "host" and
                condition.get("op") == "eq" and condition.get("neg") in (None, False) and
                isinstance(condition.get("value"), str), "RATE_CONDITION_DRIFT")
        hosts.append(condition["value"])
    require(len(set(hosts)) == len(hosts) and set(hosts) == expected_hosts, "RATE_HOSTS_DRIFT")
    action = rule.get("action", {})
    mitigation = action.get("mitigate", {}) if isinstance(action, dict) else {}
    require(isinstance(mitigation, dict), "RATE_ACTION_DRIFT")
    require(mitigation.get("action") == "rate_limit", "RATE_ACTION_DRIFT")
    require(mitigation.get("actionDuration") in (None, ""), "PERSISTENT_ACTION_UNEXPECTED")
    rate = mitigation.get("rateLimit")
    require(isinstance(rate, dict), "MISSING_RATE_POLICY")
    require(rate.get("limit") == 300 and rate.get("window") == 60 and
            rate.get("keys") == ["ip"] and rate.get("algo") == "fixed_window" and
            rate.get("action") == "deny", "RATE_POLICY_DRIFT")


def read_live(project: str) -> dict:
    token = os.environ.get("VERCEL_API_TOKEN", "")
    require(bool(token.strip()), "MISSING_VERCEL_API_TOKEN")
    query = urlencode({"projectId": project, "teamId": TEAM})
    req = Request("https://api.vercel.com/v1/security/firewall/config/active?" + query,
                  headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    # No request payloads are printed even in case of HTTP/network errors.
    with urlopen(req, timeout=15) as response:
        return json.load(response)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--phase", choices=("baseline", "rate-only", "enforced"))
    operation.add_argument("--inventory", action="store_true",
                           help="Count existing custom exceptions; not a policy acceptance")
    parser.add_argument("--site", choices=sorted(SITES), default="bababou")
    parser.add_argument("--with-bypass", action="store_true",
                        help="Also expect the Nuclei scan bypass rule (bababou, not baseline)")
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--live", action="store_true", help="Vercel GET, never changes rules")
    sources.add_argument("--file", type=Path, help="Private Vercel API JSON snapshot")
    sources.add_argument("--stdin", action="store_true", help="Read JSON via stdin")
    args = parser.parse_args(argv)
    if args.inventory and args.with_bypass:
        parser.error("--with-bypass requires --phase")
    try:
        if args.live:
            payload = read_live(SITES[args.site][0])
        elif args.stdin:
            payload = json.load(sys.stdin)
        else:
            with args.file.open(encoding="utf-8") as source:
                payload = json.load(source)
        if args.inventory:
            counts = inventory(payload, args.site)
            print("WAF_INVENTORY_ONLY: " + args.site + " " + json.dumps(counts, sort_keys=True))
            return 0
        evaluate(payload, args.phase, args.site, args.with_bypass)
    except PolicyViolation as exc:
        print("WAF_PREFLIGHT_FAIL: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError):
        print("WAF_PREFLIGHT_FAIL: READ_OR_PARSE_ERROR", file=sys.stderr)
        return 2
    print("WAF_PREFLIGHT_PASS: " + args.site + " " + args.phase
          + (" +bypass" if args.with_bypass else "") + " (read-only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
