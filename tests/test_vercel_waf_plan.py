"""No-network negative tests for the WAF plan approval guard.

Les fixtures reprennent la forme réelle de `tofu show -json` avec le provider
vercel 3.15.3 : `rules` et `managed_rulesets` sont des objets (blocs `single`).
Le bypass Nuclei par règle WAF est retiré (17/12/2026) : seul reste le plan de
la règle de débit, sans aucune valeur sensible, plus le bypass de l'IP publique
exacte du homelab (décision propriétaire du 22/12/2026).
"""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/security/check_vercel_waf_plan.py"
spec = importlib.util.spec_from_file_location("waf_plan", SCRIPT)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

FAKE_TOKEN = "unit-test-token-" + "0" * 24  # valeur factice, jamais un vrai jeton


def rate_rule():
    return {
        "name": "Bababou public traffic rate limit",
        "active": True,
        "condition_group": [
            {"conditions": [{"type": "host", "op": "eq", "value": host}]}
            for host in sorted(guard.HOSTS)
        ],
        "action": {
            "action": "rate_limit",
            "action_duration": None,
            "rate_limit": {
                "limit": 300, "window": 60, "keys": ["ip"],
                "algo": "fixed_window", "action": "deny",
            },
        },
    }


def legacy_bypass_rule():
    """Ancienne règle #632, désormais interdite : un `bypass` doit être refusé."""
    return {
        "name": "Nabla Nuclei scan bypass",
        "active": True,
        "condition_group": [{"conditions": [
            {"type": "host", "op": "eq", "value": "www.bababou.com"},
            {"type": "header", "op": "eq", "key": "x-nabla-scan-token", "value": FAKE_TOKEN},
        ]}],
        "action": {"action": "bypass", "action_duration": None,
                   "rate_limit": None, "redirect": None},
    }


def egress_rule(value="82.66.4.247"):
    """Bypass approuvé le 22/12 : l'IP publique exacte du homelab, rien d'autre."""
    return {
        "name": guard.EGRESS_RULE_NAME,
        "active": True,
        "condition_group": [{"conditions": [
            {"type": "ip_address", "op": "eq", "value": value}]}],
        "action": {"action": "bypass", "action_duration": None,
                   "rate_limit": None, "redirect": None},
    }


def sample():
    before = {
        "project_id": guard.PROJECT,
        "team_id": guard.TEAM,
        "enabled": True,
        "id": guard.TEAM + "/" + guard.PROJECT,
        "managed_rulesets": {
            "owasp": {"gen": {"action": "log", "active": True},
                      "xss": {"action": "log", "active": True}},
            "bot_protection": {"active": True, "action": "challenge"},
        },
        "ip_rules": [],
        "rules": None,
    }
    after = copy.deepcopy(before)
    after["rules"] = {"rule": [rate_rule()]}
    return {"resource_changes": [{
        "address": guard.ADDRESS, "type": "vercel_firewall_config",
        "mode": "managed",
        "change": {
            "actions": ["update"], "before": before, "after": after,
            "before_sensitive": {},
            "after_sensitive": {"rules": {"rule": [{
                "action": {"rate_limit": {"keys": [False]}},
                "condition_group": [{"conditions": [{}]}] * 3}]}},
            "after_unknown": {"rules": {"rule": [{"id": True}]}},
        },
    }]}


def change(p):
    return p["resource_changes"][0]["change"]


def rules_of(p):
    return change(p)["after"]["rules"]["rule"]


def rate_of(p):
    return next(r for r in rules_of(p) if r["action"]["action"] == "rate_limit")


class WafPlanGuardTests(unittest.TestCase):
    def refused(self, p, code=None):
        with self.assertRaises(guard.Rejected) as ctx:
            guard.check_plan(p)
        if code:
            self.assertEqual(str(ctx.exception), code)

    def test_approved_rate_only_plan(self):
        guard.check_plan(sample())

    def test_create_instead_of_import_rejected(self):
        p = sample()
        change(p)["actions"] = ["create"]
        self.refused(p)

    def test_destroy_rejected(self):
        p = sample()
        change(p)["actions"] = ["delete", "create"]
        self.refused(p)

    def test_second_resource_rejected(self):
        p = sample()
        p["resource_changes"].append(copy.deepcopy(p["resource_changes"][0]))
        self.refused(p)

    def test_managed_owasp_change_rejected(self):
        p = sample()
        change(p)["after"]["managed_rulesets"]["owasp"]["xss"]["action"] = "deny"
        self.refused(p)

    def test_bot_challenge_change_rejected(self):
        p = sample()
        change(p)["after"]["managed_rulesets"]["bot_protection"]["action"] = "log"
        self.refused(p)

    def test_extra_existing_rule_rejected(self):
        p = sample()
        change(p)["before"]["rules"] = {"rule": [{"name": "other"}]}
        self.refused(p, "UNMANAGED_RULES_ALREADY_EXIST")

    def test_egress_bypass_added_to_applied_rate_rule_allowed(self):
        p = sample()
        change(p)["before"]["rules"] = {"rule": [rate_rule()]}
        rules_of(p).append(egress_rule())
        guard.check_plan(p)

    def test_egress_bypass_rejects_cidr_private_ip_header_or_second_rule(self):
        for value, code in (("82.66.4.0/24", "EGRESS_IP_INVALID"),
                            ("0.0.0.0", "EGRESS_IP_INVALID"),
                            ("172.17.0.24", "EGRESS_IP_INVALID")):
            p = sample()
            rules_of(p).append(egress_rule(value))
            self.refused(p, code)
        p = sample()
        rule = egress_rule()
        rule["condition_group"][0]["conditions"].append(
            {"type": "header", "op": "eq", "key": "x-any", "value": FAKE_TOKEN})
        rules_of(p).append(rule)
        self.refused(p, "UNAPPROVED_RULE")
        p = sample()
        rules_of(p).extend([egress_rule(), egress_rule()])
        self.refused(p, "UNAPPROVED_RULE")
        p = sample()
        rule = egress_rule()
        rule["condition_group"][0]["conditions"][0]["neg"] = True
        rules_of(p).append(rule)
        self.refused(p, "UNAPPROVED_RULE")

    def test_wrong_hostname_rejected(self):
        p = sample()
        rate_of(p)["condition_group"][0]["conditions"][0]["value"] = "preview.vercel.app"
        self.refused(p, "RATE_HOSTS_DRIFT")

    def test_broader_limit_rejected(self):
        p = sample()
        rate_of(p)["action"]["rate_limit"]["limit"] = 50
        self.refused(p, "RATE_SETTINGS_DRIFT")

    def test_persistent_action_rejected(self):
        p = sample()
        rate_of(p)["action"]["action_duration"] = "1m"
        self.refused(p, "PERSISTENT_ACTION_NOT_ALLOWED")

    def test_unknown_other_than_rule_id_rejected(self):
        p = sample()
        change(p)["after_unknown"]["managed_rulesets"] = True
        self.refused(p, "UNKNOWN_ATTRIBUTES")

    def test_unexpected_output_change_rejected(self):
        p = sample()
        p["output_changes"] = {"token": {"actions": ["create"]}}
        self.refused(p)

    def test_unexpected_drift_rejected(self):
        p = sample()
        p["resource_drift"] = [{"address": guard.ADDRESS}]
        self.refused(p)

    def test_wrong_project_rejected(self):
        p = sample()
        change(p)["after"]["project_id"] = "other"
        self.refused(p)

    def alban_import(self, actions):
        state = {"project_id": "prj_x6leAdsVXdHRcoG1zsSiy5pngEYa", "team_id": guard.TEAM}
        return {"address": "vercel_firewall_config.alban", "type": "vercel_firewall_config",
                "mode": "managed", "change": {"actions": actions, "before": state,
                                              "after": state, "importing": {"id": "x"}}}

    def test_unchanged_alban_import_ignored(self):
        p = sample()
        p["resource_changes"].append(self.alban_import(["no-op"]))
        guard.check_plan(p)

    def test_alban_import_with_changes_rejected(self):
        p = sample()
        p["resource_changes"].append(self.alban_import(["update"]))
        self.refused(p)

    # --- le bypass par règle WAF n'est plus approuvé -----------------------

    def test_legacy_bypass_rule_rejected(self):
        p = sample()
        rules_of(p).append(legacy_bypass_rule())
        self.refused(p, "UNAPPROVED_RULE")
        p = sample()
        change(p)["after"]["rules"]["rule"] = [legacy_bypass_rule()]
        self.refused(p, "EXPECTED_ONE_RATE_RULE")

    def test_no_rule_or_two_rate_rules_rejected(self):
        p = sample()
        change(p)["after"]["rules"]["rule"] = []
        self.refused(p, "EXPECTED_ONE_RATE_RULE")
        p = sample()
        rules_of(p).append(rate_rule())
        self.refused(p, "EXPECTED_ONE_RATE_RULE")

    def test_any_sensitive_leaf_rejected(self):
        p = sample()
        change(p)["after_sensitive"]["rules"]["rule"][0]["condition_group"] = [
            {"conditions": [{"value": True}]}] * 3
        self.refused(p, "UNEXPECTED_SENSITIVE_ATTRIBUTES")
        p = sample()
        change(p)["before_sensitive"] = {"rules": {"rule": [{"id": True}]}}
        self.refused(p, "UNEXPECTED_SENSITIVE_ATTRIBUTES")

    def run_main(self, plan):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(plan))), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = guard.main()
        return code, out.getvalue() + err.getvalue()

    def test_plan_values_never_printed(self):
        code, output = self.run_main(sample())
        self.assertEqual(code, 0)
        self.assertIn("WAF_PLAN_ALLOWED", output)
        p = sample()
        rules_of(p).append(legacy_bypass_rule())
        code, output = self.run_main(p)
        self.assertEqual(code, 2)
        self.assertIn("WAF_PLAN_REJECTED", output)
        self.assertNotIn(FAKE_TOKEN, output)


if __name__ == "__main__":
    unittest.main()
