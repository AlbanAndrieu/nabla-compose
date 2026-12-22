#!/usr/bin/env python3
"""Reject unsafe Vercel WAF Terraform plans without printing plan contents.

Reads `tofu show -json` from stdin; no network, Terraform state or secrets.
The only allowed operation is adding the approved rate-limit rule to an already
imported Bababou WAF resource; an unchanged firewall being imported
(nabla-site-alban) plans as a no-op and is ignored. Le plan réel du provider
3.15.3 porte `rules` comme un objet (`rules.rule` = liste), pas comme une liste.
Le bypass Nuclei par règle WAF est retiré (17/12/2026) : le scan utilise le
secret natif Vercel `VERCEL_AUTOMATION_BYPASS_SECRET`, donc aucune valeur
sensible ne doit apparaître dans le plan. Seule exception (décision propriétaire
du 22/12/2026) : une règle `bypass` dont l'unique condition est l'IP publique
exacte du homelab, pour que Gatus et les sondes du LAN ne reçoivent plus le
challenge anti-bot (429). No plan file or JSON is stored or printed.
"""

import ipaddress
import json
import sys

ADDRESS = "vercel_firewall_config.bababou"
HOSTS = {"bababou.com", "www.bababou.com", "bababou.albandrieu.com"}
EGRESS_RULE_NAME = "Homelab egress bypass"
PROJECT = "prj_9eUAYmWQtHFIRKIOBYsumhU3QLU0"
TEAM = "team_3vukFMXCzaUZEyGAqLAGmXaf"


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


def check_unknown(unknown: object) -> None:
    """Only the server-assigned ID of the new rule can be computed."""
    for path in true_paths(unknown):
        ensure(len(path) == 4 and path[0] == "rules" and path[1] == "rule"
               and isinstance(path[2], int) and path[3] == "id", "UNKNOWN_ATTRIBUTES")


def check_sensitive(before_sensitive: object, after_sensitive: object) -> None:
    """Plus aucune valeur sensible : un secret en clair signalerait une dérive."""
    ensure(not list(true_paths(before_sensitive)) and not list(true_paths(after_sensitive)),
           "UNEXPECTED_SENSITIVE_ATTRIBUTES")


def rule_items(value: object) -> list:
    """`rules` is a single block in provider 3.15.3: an object holding a `rule` list."""
    ensure(isinstance(value, dict) and isinstance(value.get("rule"), list),
           "INVALID_RULES_CONTAINER")
    return value["rule"]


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


def check_egress_rule(rule: object) -> None:
    """Bypass toléré : une seule IPv4 publique exacte (pas de CIDR, pas d'en-tête)."""
    ensure(isinstance(rule, dict) and rule.get("name") == EGRESS_RULE_NAME
           and rule.get("active") is True, "UNAPPROVED_RULE")
    groups = rule.get("condition_group")
    ensure(isinstance(groups, list) and len(groups) == 1 and isinstance(groups[0], dict),
           "UNAPPROVED_RULE")
    conditions = groups[0].get("conditions")
    ensure(isinstance(conditions, list) and len(conditions) == 1, "UNAPPROVED_RULE")
    c = conditions[0]
    ensure(isinstance(c, dict) and c.get("type") == "ip_address" and c.get("op") == "eq"
           and c.get("neg") in (None, False) and not c.get("key"), "UNAPPROVED_RULE")
    try:
        address = ipaddress.IPv4Address(c.get("value"))
    except (ValueError, TypeError):
        raise Rejected("EGRESS_IP_INVALID") from None
    ensure(address.is_global, "EGRESS_IP_INVALID")
    action = rule.get("action")
    ensure(isinstance(action, dict) and action.get("action") == "bypass"
           and action.get("action_duration") in (None, "")
           and not action.get("rate_limit") and not action.get("redirect"),
           "UNAPPROVED_RULE")


def check_rules(value: object) -> None:
    """La règle de débit approuvée, plus au plus le bypass de l'IP du homelab."""
    rules = rule_items(value)
    ensure(all(isinstance(rule, dict) for rule in rules), "INVALID_RULES_CONTAINER")
    rates = [r for r in rules if (r.get("action") or {}).get("action") == "rate_limit"]
    others = [r for r in rules if r not in rates]
    ensure(len(rates) == 1, "EXPECTED_ONE_RATE_RULE")
    check_rate_rule(rates[0])
    ensure(len(others) <= 1, "UNAPPROVED_RULE")
    for rule in others:
        check_egress_rule(rule)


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
    # Avant : aucune règle, ou seulement la règle de débit déjà appliquée (19/12).
    before_rules = before.get("rules")
    if before_rules not in (None, {}) and rule_items(before_rules):
        try:
            check_rules(before_rules)
        except Rejected:
            raise Rejected("UNMANAGED_RULES_ALREADY_EXIST") from None

    # No other field may change, including provider-managed OWASP, anti-bot,
    # IP rules, resource ID or unknown attributes.
    all_keys = set(before) | set(after)
    for key in all_keys - {"rules"}:
        ensure(before.get(key) == after.get(key), "UNEXPECTED_WAF_CHANGE")
    check_unknown(detail.get("after_unknown"))
    check_rules(after.get("rules"))
    check_sensitive(detail.get("before_sensitive"), detail.get("after_sensitive"))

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
    print("WAF_PLAN_ALLOWED: rate rule and optional homelab egress bypass, one imported firewall resource")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
