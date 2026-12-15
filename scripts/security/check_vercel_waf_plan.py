#!/usr/bin/env python3
"""Reject unsafe Vercel WAF Terraform plans without printing plan contents.

Reads `tofu show -json` from stdin; no network, Terraform state or secrets.
The only allowed operation is adding the two approved custom rules (Nuclei scan
bypass and rate limit) to an already imported Bababou WAF resource; an unchanged
firewall being imported (nabla-site-alban) plans as a no-op and is ignored. The
bypass token is NOT sensitive for the provider, so it appears in clear in the
plan JSON: it is never printed, only its length is checked. No plan file or
JSON is stored or printed.
"""

import json
import sys

ADDRESS = "vercel_firewall_config.bababou"
HOSTS = {"bababou.com", "www.bababou.com", "bababou.albandrieu.com"}
PROJECT = "prj_9eUAYmWQtHFIRKIOBYsumhU3QLU0"
TEAM = "team_3vukFMXCzaUZEyGAqLAGmXaf"
# Règle bypass du scan Nuclei : un seul groupe, trois conditions cumulées.
BYPASS_HOST = "www.bababou.com"
BYPASS_HEADER = "x-nabla-scan-token"
BYPASS_AGENT = "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)"
MIN_TOKEN = 32


class Rejected(Exception):
    """Non-sensitive error message only."""


def ensure(ok: bool, why: str) -> None:
    if not ok:
        raise Rejected(why)


def true_paths(node: object, path: tuple = ()):
    """Chemins des feuilles `true` d'un arbre after_unknown / after_sensitive."""
    if node is True:
        yield path
    elif isinstance(node, dict):
        for key, child in node.items():
            yield from true_paths(child, path + (key,))
    elif isinstance(node, list):
        for index, child in enumerate(node):
            yield from true_paths(child, path + (index,))


def walk(node: object, path: tuple) -> object:
    for step in path:
        ensure((isinstance(node, dict) and step in node)
               or (isinstance(node, list) and isinstance(step, int) and step < len(node)),
               "INVALID_PLAN_PATH")
        node = node[step]
    return node


def check_unknown(unknown: object) -> None:
    """Only the server-assigned IDs of the new rules can be computed."""
    for path in true_paths(unknown):
        ensure(len(path) == 4 and path[0] == "rules" and path[1] == "rule"
               and isinstance(path[2], int) and path[3] == "id", "UNKNOWN_ATTRIBUTES")


def check_sensitive(after: dict, before_sensitive: object, after_sensitive: object) -> None:
    """The only sensitive leaf is the value of the bypass rule's header condition."""
    ensure(not list(true_paths(before_sensitive)), "UNEXPECTED_SENSITIVE_ATTRIBUTES")
    paths = list(true_paths(after_sensitive))
    ensure(len(paths) == 1, "UNEXPECTED_SENSITIVE_ATTRIBUTES")
    path = paths[0]
    ensure(len(path) == 8 and path[0] == "rules" and path[1] == "rule"
           and path[3] == "condition_group" and path[5] == "conditions"
           and path[7] == "value", "UNEXPECTED_SENSITIVE_ATTRIBUTES")
    condition = walk(after, path[:-1])
    ensure(isinstance(condition, dict) and condition.get("type") == "header"
           and condition.get("key") == BYPASS_HEADER, "UNEXPECTED_SENSITIVE_ATTRIBUTES")


def rule_items(value: object) -> list:
    """`rules` is a single block in provider 3.15.3: an object holding a `rule` list."""
    ensure(isinstance(value, dict) and isinstance(value.get("rule"), list),
           "INVALID_RULES_CONTAINER")
    return value["rule"]


def action_name(rule: object) -> object:
    action = rule.get("action") if isinstance(rule, dict) else None
    return action.get("action") if isinstance(action, dict) else None


def check_bypass_rule(rule: dict) -> None:
    ensure(rule.get("active") is True, "BYPASS_RULE_NOT_ACTIVE")
    groups = rule.get("condition_group")
    ensure(isinstance(groups, list) and len(groups) == 1 and isinstance(groups[0], dict),
           "BYPASS_CONDITION_DRIFT")
    conditions = groups[0].get("conditions")
    ensure(isinstance(conditions, list) and len(conditions) == 3, "BYPASS_CONDITION_DRIFT")
    by_type = {}
    for c in conditions:
        ensure(isinstance(c, dict) and isinstance(c.get("type"), str) and c.get("op") == "eq"
               and c.get("neg") in (None, False) and not c.get("values")
               and isinstance(c.get("value"), str), "BYPASS_CONDITION_DRIFT")
        by_type[c["type"]] = c
    ensure(set(by_type) == {"host", "header", "user_agent"} and len(by_type) == 3,
           "BYPASS_CONDITION_DRIFT")
    ensure(by_type["host"]["value"] == BYPASS_HOST and not by_type["host"].get("key"),
           "BYPASS_HOST_DRIFT")
    ensure(by_type["user_agent"]["value"] == BYPASS_AGENT
           and not by_type["user_agent"].get("key"), "BYPASS_USER_AGENT_DRIFT")
    header = by_type["header"]
    ensure(isinstance(header.get("key"), str) and header["key"].lower() == BYPASS_HEADER,
           "BYPASS_HEADER_DRIFT")
    token = header["value"]
    ensure(len(token) >= MIN_TOKEN and token == token.strip(), "BYPASS_TOKEN_WEAK")
    action = rule.get("action")
    ensure(isinstance(action, dict) and action.get("action") == "bypass"
           and action.get("action_duration") in (None, "")
           and not action.get("rate_limit") and not action.get("redirect"),
           "BYPASS_ACTION_DRIFT")


def check_rate_rule(rule: dict) -> None:
    ensure(rule.get("active") is True, "RATE_RULE_NOT_ACTIVE")
    groups = rule.get("condition_group")
    ensure(isinstance(groups, list) and len(groups) == 3, "RATE_CONDITION_DRIFT")
    names = []
    for group in groups:
        ensure(isinstance(group, dict), "RATE_CONDITION_DRIFT")
        conditions = group.get("conditions")
        ensure(isinstance(conditions, list) and len(conditions) == 1, "RATE_CONDITION_DRIFT")
        c = conditions[0]
        ensure(isinstance(c, dict) and c.get("type") == "host"
               and c.get("op") == "eq" and c.get("neg") in (None, False)
               and isinstance(c.get("value"), str), "RATE_CONDITION_DRIFT")
        names.append(c["value"])
    ensure(len(set(names)) == 3 and set(names) == HOSTS, "RATE_HOSTS_DRIFT")
    action = rule.get("action")
    ensure(isinstance(action, dict) and action.get("action") == "rate_limit",
           "RATE_ACTION_DRIFT")
    ensure(action.get("action_duration") in (None, ""), "PERSISTENT_ACTION_NOT_ALLOWED")
    rate = action.get("rate_limit")
    ensure(isinstance(rate, dict) and rate.get("limit") == 300
           and rate.get("window") == 60 and rate.get("keys") == ["ip"]
           and rate.get("algo") == "fixed_window"
           and rate.get("action") == "deny", "RATE_SETTINGS_DRIFT")


def check_rules(value: object) -> None:
    """Exactly the approved bypass rule and the approved rate rule, in any order."""
    rules = rule_items(value)
    ensure(len(rules) == 2 and all(isinstance(r, dict) for r in rules),
           "EXPECTED_BYPASS_AND_RATE_RULES")
    bypass = [r for r in rules if action_name(r) == "bypass"]
    ensure(len(bypass) == 1, "EXPECTED_ONE_BYPASS_RULE")
    check_bypass_rule(bypass[0])
    check_rate_rule(next(r for r in rules if r is not bypass[0]))


def check_plan(plan: object) -> None:
    ensure(isinstance(plan, dict), "INVALID_PLAN")
    changes = plan.get("resource_changes")
    ensure(isinstance(changes, list), "INVALID_PLAN")
    # Only real changes count: importing an identical firewall plans as a no-op.
    changes = [c for c in changes
               if not (isinstance(c, dict) and isinstance(c.get("change"), dict)
                       and c["change"].get("actions") == ["no-op"])]
    ensure(len(changes) == 1, "EXPECTED_ONE_RESOURCE_CHANGE")
    change = changes[0]
    ensure(isinstance(change, dict) and change.get("address") == ADDRESS
           and change.get("type") == "vercel_firewall_config"
           and change.get("mode") == "managed", "UNEXPECTED_RESOURCE")
    detail = change.get("change")
    ensure(isinstance(detail, dict) and detail.get("actions") == ["update"],
           "MUST_UPDATE_IMPORTED_WAF")
    before, after = detail.get("before"), detail.get("after")
    ensure(isinstance(before, dict) and isinstance(after, dict), "INVALID_RESOURCE_VALUES")
    ensure(before.get("project_id") == PROJECT and after.get("project_id") == PROJECT
           and before.get("team_id") == TEAM and after.get("team_id") == TEAM,
           "WRONG_PROJECT_OR_TEAM")
    ensure(before.get("enabled") is True and after.get("enabled") is True,
           "FIREWALL_MUST_REMAIN_ENABLED")
    before_rules = before.get("rules")
    ensure(before_rules in (None, {}) or rule_items(before_rules) == [],
           "UNMANAGED_RULES_ALREADY_EXIST")

    # No other field may change, including provider-managed OWASP, anti-bot,
    # IP rules, resource ID or unknown attributes.
    all_keys = set(before) | set(after)
    for key in all_keys - {"rules"}:
        ensure(before.get(key) == after.get(key), "UNEXPECTED_WAF_CHANGE")
    check_unknown(detail.get("after_unknown"))
    check_rules(after.get("rules"))
    check_sensitive(after, detail.get("before_sensitive"), detail.get("after_sensitive"))

    # Terraform can include planned outputs; refuse if they change as well.
    output_changes = plan.get("output_changes", {})
    ensure(output_changes in ({}, None), "UNEXPECTED_OUTPUT_CHANGE")
    ensure(not plan.get("resource_drift"), "OUT_OF_BAND_DRIFT")


def main() -> int:
    try:
        check_plan(json.load(sys.stdin))
    except Rejected as exc:
        print("WAF_PLAN_REJECTED: " + str(exc), file=sys.stderr)
        return 2
    except (ValueError, TypeError, OSError):
        print("WAF_PLAN_REJECTED: INVALID_JSON", file=sys.stderr)
        return 2
    print("WAF_PLAN_ALLOWED: bypass + rate rules, one imported firewall resource")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
