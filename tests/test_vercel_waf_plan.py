"""No-network negative tests for the WAF plan approval guard.

Les fixtures reprennent la forme réelle de `tofu show -json` avec le provider
vercel 3.15.3 : `rules` et `managed_rulesets` sont des objets (blocs `single`).
Le jeton ci-dessous est factice.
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


def bypass_rule():
    return {
        "name": "Nabla Nuclei scan bypass",
        "active": True,
        "condition_group": [{"conditions": [
            {"type": "host", "op": "eq", "value": guard.BYPASS_HOST},
            {"type": "header", "op": "eq", "key": guard.BYPASS_HEADER, "value": FAKE_TOKEN},
            {"type": "user_agent", "op": "eq", "value": guard.BYPASS_AGENT},
        ]}],
        "action": {"action": "bypass", "action_duration": None,
                   "rate_limit": None, "redirect": None},
    }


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


def sample(bypass_first=True):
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
    bypass_sensitive = {"action": {}, "condition_group": [
        {"conditions": [{}, {"value": True}, {}]}]}
    rate_sensitive = {"action": {"rate_limit": {"keys": [False]}},
                      "condition_group": [{"conditions": [{}]}] * 3}
    rules = [(bypass_rule(), bypass_sensitive, {"id": True}),
             (rate_rule(), rate_sensitive, {"id": True})]
    if not bypass_first:
        rules.reverse()
    after["rules"] = {"rule": [r[0] for r in rules]}
    return {"resource_changes": [{
        "address": guard.ADDRESS, "type": "vercel_firewall_config",
        "mode": "managed",
        "change": {
            "actions": ["update"], "before": before, "after": after,
            "before_sensitive": {},
            "after_sensitive": {"rules": {"rule": [r[1] for r in rules]}},
            "after_unknown": {"rules": {"rule": [r[2] for r in rules]}},
        },
    }]}


def change(p):
    return p["resource_changes"][0]["change"]


def rules_of(p):
    return change(p)["after"]["rules"]["rule"]


def bypass_of(p):
    return next(r for r in rules_of(p) if r["action"]["action"] == "bypass")


def rate_of(p):
    return next(r for r in rules_of(p) if r["action"]["action"] == "rate_limit")


class WafPlanGuardTests(unittest.TestCase):
    def refused(self, p, code=None):
        with self.assertRaises(guard.Rejected) as ctx:
            guard.check_plan(p)
        if code:
            self.assertEqual(str(ctx.exception), code)

    def test_approved_bypass_and_rate_plan(self):
        guard.check_plan(sample())

    def test_rule_order_does_not_matter(self):
        guard.check_plan(sample(bypass_first=False))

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

    def test_already_applied_rate_rule_rejected(self):
        p = sample()
        change(p)["before"]["rules"] = {"rule": [rate_rule()]}
        self.refused(p, "UNMANAGED_RULES_ALREADY_EXIST")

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

    # --- règle bypass du scan Nuclei -------------------------------------

    def test_bypass_without_header_condition_rejected(self):
        p = sample()
        bypass_of(p)["condition_group"][0]["conditions"].pop(1)
        self.refused(p, "BYPASS_CONDITION_DRIFT")

    def test_bypass_without_host_condition_rejected(self):
        p = sample()
        bypass_of(p)["condition_group"][0]["conditions"].pop(0)
        self.refused(p, "BYPASS_CONDITION_DRIFT")

    def test_bypass_without_user_agent_condition_rejected(self):
        p = sample()
        bypass_of(p)["condition_group"][0]["conditions"].pop(2)
        self.refused(p, "BYPASS_CONDITION_DRIFT")

    def test_bypass_conditions_in_separate_groups_rejected(self):
        p = sample()
        rule = bypass_of(p)
        rule["condition_group"] = [{"conditions": [c]}
                                   for c in rule["condition_group"][0]["conditions"]]
        self.refused(p, "BYPASS_CONDITION_DRIFT")

    def test_bypass_extra_condition_rejected(self):
        p = sample()
        bypass_of(p)["condition_group"][0]["conditions"].append(
            {"type": "path", "op": "eq", "value": "/"})
        self.refused(p, "BYPASS_CONDITION_DRIFT")

    def test_bypass_host_user_agent_header_drift_rejected(self):
        cases = {
            0: ("value", "bababou.com", "BYPASS_HOST_DRIFT"),
            2: ("value", "Mozilla/5.0", "BYPASS_USER_AGENT_DRIFT"),
            1: ("key", "x-other-header", "BYPASS_HEADER_DRIFT"),
        }
        for index, (field, value, code) in cases.items():
            with self.subTest(code=code):
                p = sample()
                bypass_of(p)["condition_group"][0]["conditions"][index][field] = value
                self.refused(p, code)

    def test_bypass_weak_or_padded_token_rejected(self):
        for token in ("", "short", FAKE_TOKEN + " "):
            with self.subTest(length=len(token)):
                p = sample()
                bypass_of(p)["condition_group"][0]["conditions"][1]["value"] = token
                self.refused(p, "BYPASS_TOKEN_WEAK")

    def test_bypass_negated_or_non_eq_condition_rejected(self):
        for field, value in (("neg", True), ("op", "neq"), ("op", "sub")):
            with self.subTest(field=field, value=value):
                p = sample()
                bypass_of(p)["condition_group"][0]["conditions"][1][field] = value
                self.refused(p, "BYPASS_CONDITION_DRIFT")

    def test_bypass_inactive_or_with_extra_action_settings_rejected(self):
        p = sample()
        bypass_of(p)["active"] = False
        self.refused(p, "BYPASS_RULE_NOT_ACTIVE")
        for field, value in (("action_duration", "1h"), ("redirect", {"location": "/"}),
                             ("rate_limit", {"limit": 1})):
            with self.subTest(field=field):
                p = sample()
                bypass_of(p)["action"][field] = value
                self.refused(p, "BYPASS_ACTION_DRIFT")

    def test_missing_second_or_third_rule_rejected(self):
        p = sample()
        change(p)["after"]["rules"]["rule"] = [rate_rule()]
        self.refused(p, "EXPECTED_BYPASS_AND_RATE_RULES")
        p = sample()
        rules_of(p).append(bypass_rule())
        self.refused(p, "EXPECTED_BYPASS_AND_RATE_RULES")

    def test_two_bypass_rules_rejected(self):
        p = sample()
        change(p)["after"]["rules"]["rule"] = [bypass_rule(), bypass_rule()]
        self.refused(p, "EXPECTED_ONE_BYPASS_RULE")

    def test_token_must_be_the_only_sensitive_leaf(self):
        p = sample()
        change(p)["after_sensitive"] = {}  # variable non marquée `sensitive`
        self.refused(p, "UNEXPECTED_SENSITIVE_ATTRIBUTES")
        p = sample()
        sens = change(p)["after_sensitive"]["rules"]["rule"][1]
        sens["condition_group"] = [{"conditions": [{"value": True}]}] * 3  # ailleurs
        self.refused(p, "UNEXPECTED_SENSITIVE_ATTRIBUTES")
        p = sample()
        change(p)["after_sensitive"]["rules"]["rule"][1]["condition_group"][0][
            "conditions"] = [{"value": True}]  # une feuille de trop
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

    def test_token_never_printed(self):
        code, output = self.run_main(sample())
        self.assertEqual(code, 0)
        self.assertIn("WAF_PLAN_ALLOWED", output)
        self.assertNotIn(FAKE_TOKEN, output)
        p = sample()
        bypass_of(p)["condition_group"][0]["conditions"][1]["op"] = "neq"
        code, output = self.run_main(p)
        self.assertEqual(code, 2)
        self.assertIn("WAF_PLAN_REJECTED", output)
        self.assertNotIn(FAKE_TOKEN, output)


if __name__ == "__main__":
    unittest.main()
