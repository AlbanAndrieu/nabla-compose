"""No network; reject unexpected WAF drift before import and after apply."""
import importlib.util
import json
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/security/check_vercel_waf.py"
spec = importlib.util.spec_from_file_location("check_vercel_waf", SCRIPT)
waf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(waf)


def baseline():
    names = waf.OWASP
    return {
        "projectKey": waf.SITES["bababou"][0] + "#active",
        "ownerId": waf.TEAM,
        "firewallEnabled": True,
        "managedRules": {"bot_protection": {"action": "challenge", "active": True}},
        "crs": {name: {"active": name in (waf.BLOCK | {"gen"}), "action": "log"}
                for name in names},
        "ips": [],
        "rules": [],
    }


def enforced():
    data = baseline()
    for name in waf.BLOCK:
        data["crs"][name]["action"] = "deny"
    data["rules"].append({
        "active": True,
        "conditionGroup": [{"conditions": [{"type": "host", "op": "eq", "value": host}]}
                           for host in sorted(waf.SITES["bababou"][1])],
        "action": {"mitigate": {
            "action": "rate_limit",
            "rateLimit": {"limit": 300, "window": 60, "keys": ["ip"],
                          "algo": "fixed_window", "action": "deny"},
        }},
    })
    return data


FAKE_TOKEN = "unit-test-token-" + "0" * 24  # valeur factice, jamais un vrai jeton


def bypass_rule():
    return {
        "active": True,
        "conditionGroup": [{"conditions": [
            {"type": "host", "op": "eq", "value": waf.BYPASS_HOST},
            {"type": "header", "op": "eq", "key": waf.BYPASS_HEADER, "value": FAKE_TOKEN},
            {"type": "user_agent", "op": "eq", "value": waf.BYPASS_AGENT},
        ]}],
        "action": {"mitigate": {"action": "bypass"}},
    }


def with_bypass(first=False):
    data = enforced()
    for name in waf.BLOCK:
        data["crs"][name]["action"] = "log"
    data["rules"].insert(0 if first else len(data["rules"]), bypass_rule())
    return data


class WafPreflightTests(unittest.TestCase):
    def passes(self, data, phase):
        self.assertIsNone(waf.evaluate(data, phase))

    def fails(self, data, phase):
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(data, phase)

    def test_expected_baseline(self):
        self.passes(baseline(), "baseline")

    def test_expected_rate_only(self):
        data = enforced()
        for name in waf.BLOCK:
            data["crs"][name]["action"] = "log"
        self.passes(data, "rate-only")

    def test_rate_only_rejects_fake_owasp_enforcement(self):
        self.fails(enforced(), "rate-only")

    def test_expected_post_apply(self):
        self.passes(enforced(), "enforced")

    def test_tool_result_wrapper(self):
        self.passes({"result": baseline()}, "baseline")

    def test_wrong_project(self):
        data = baseline()
        data["projectKey"] = "other#active"
        self.fails(data, "baseline")

    def test_wrong_team(self):
        data = baseline()
        data["ownerId"] = "other"
        self.fails(data, "baseline")

    def test_bot_challenge_disabled(self):
        data = baseline()
        data["managedRules"]["bot_protection"]["action"] = "log"
        self.fails(data, "baseline")

    def test_extra_managed_ruleset(self):
        data = baseline()
        data["managedRules"]["ai_bots"] = {"action": "deny", "active": True}
        self.fails(data, "baseline")

    def test_owasp_bypass(self):
        data = enforced()
        data["crs"]["xss"]["action"] = "log"
        self.fails(data, "enforced")

    def test_unknown_owasp_group(self):
        data = baseline()
        data["crs"]["new_group"] = {"active": True, "action": "deny"}
        self.fails(data, "baseline")

    def test_custom_rule_drift(self):
        data = baseline()
        data["rules"] = [{"name": "unmanaged"}]
        self.fails(data, "baseline")

    def test_hostname_scope_drift(self):
        data = enforced()
        data["rules"][0]["conditionGroup"][0]["conditions"][0]["value"] = "preview.vercel.app"
        self.fails(data, "enforced")

    def test_rate_threshold_drift(self):
        data = enforced()
        data["rules"][0]["action"]["mitigate"]["rateLimit"]["limit"] = 500
        self.fails(data, "enforced")

    def test_unexpected_persistent_action(self):
        data = enforced()
        data["rules"][0]["action"]["mitigate"]["actionDuration"] = "1m"
        self.fails(data, "enforced")

    def test_malformed_mitigation(self):
        data = enforced()
        data["rules"][0]["action"]["mitigate"] = None
        self.fails(data, "rate-only")

    def test_extra_condition_drift(self):
        data = enforced()
        data["rules"][0]["conditionGroup"][0]["conditions"].append({"type": "path", "op": "eq", "value": "/api"})
        self.fails(data, "enforced")

    def test_parse_from_json_bytes(self):
        self.passes(json.loads(json.dumps(enforced())), "enforced")

    def test_alban_baseline(self):
        data = baseline()
        data["projectKey"] = waf.SITES["alban"][0] + "#active"
        self.assertIsNone(waf.evaluate(data, "baseline", "alban"))
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(data, "baseline")  # Bababou's project is not Alban's

    def test_inventory_alban_existing_rule_is_not_acceptance(self):
        data = baseline()
        data["projectKey"] = waf.SITES["alban"][0] + "#active"
        data["rules"] = [bypass_rule()]
        counts = waf.inventory(data, "alban")
        self.assertEqual(counts["active_bypass"], 1)
        self.assertEqual(counts["other_active_bypass"], 1)
        self.assertEqual(counts["nuclei_contract_matches"], 0)
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(data, "baseline", "alban")

    def test_inventory_distinguishes_matching_and_other_bypass(self):
        data = with_bypass()
        other = bypass_rule()
        other["conditionGroup"][0]["conditions"][0]["value"] = "other.example"
        inactive = bypass_rule()
        inactive["active"] = False
        data["rules"].extend([other, inactive])
        counts = waf.inventory({"result": data}, "bababou")
        self.assertEqual(counts["custom_rules"], 4)
        self.assertEqual(counts["active_bypass"], 2)
        self.assertEqual(counts["inactive_bypass"], 1)
        self.assertEqual(counts["nuclei_contract_matches"], 1)
        self.assertEqual(counts["other_active_bypass"], 1)

    def test_inventory_rejects_wrong_project_or_missing_rules(self):
        data = baseline()
        with self.assertRaises(waf.PolicyViolation):
            waf.inventory(data, "alban")
        del data["rules"]
        with self.assertRaises(waf.PolicyViolation):
            waf.inventory(data, "bababou")

    def test_inventory_cli_does_not_print_rule_metadata(self):
        import contextlib
        import io
        import tempfile
        data = with_bypass()
        data["rules"][1]["name"] = "private-rule-name"
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(data, handle)
        self.addCleanup(Path(handle.name).unlink)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(waf.main(["--inventory", "--file", handle.name]), 0)
        output = out.getvalue() + err.getvalue()
        self.assertIn("WAF_INVENTORY_ONLY", output)
        self.assertNotIn("WAF_PREFLIGHT_PASS", output)
        self.assertNotIn(FAKE_TOKEN, output)
        self.assertNotIn("private-rule-name", output)
        self.assertNotIn(waf.BYPASS_HOST, output)

    def test_alban_has_no_rate_rule_yet(self):
        data = enforced()
        data["projectKey"] = waf.SITES["alban"][0] + "#active"
        for phase in ("rate-only", "enforced"):
            with self.assertRaises(waf.PolicyViolation):
                waf.evaluate(data, phase, "alban")

    def bypass_fails(self, mutate, phase="rate-only", code=None):
        data = with_bypass()
        mutate(data["rules"][1])
        with self.assertRaises(waf.PolicyViolation) as ctx:
            waf.evaluate(data, phase, "bababou", True)
        if code:
            self.assertEqual(str(ctx.exception), code)
        self.assertNotIn(FAKE_TOKEN, str(ctx.exception))

    def test_bypass_and_rate_rules_in_any_order(self):
        for first in (False, True):
            with self.subTest(first=first):
                self.assertIsNone(waf.evaluate(with_bypass(first), "rate-only", "bababou", True))

    def test_bypass_with_enforced_phase(self):
        data = enforced()
        data["rules"].append(bypass_rule())
        self.assertIsNone(waf.evaluate(data, "enforced", "bababou", True))

    def test_unexpected_bypass_rule_refused_without_flag(self):
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(with_bypass(), "rate-only")

    def test_missing_bypass_rule_refused_with_flag(self):
        data = enforced()
        for name in waf.BLOCK:
            data["crs"][name]["action"] = "log"
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(data, "rate-only", "bababou", True)

    def test_bypass_refused_for_baseline_and_alban(self):
        data = with_bypass()
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(data, "baseline", "bababou", True)
        data["projectKey"] = waf.SITES["alban"][0] + "#active"
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(data, "rate-only", "alban", True)

    def test_bypass_without_header_condition_refused(self):
        self.bypass_fails(lambda r: r["conditionGroup"][0]["conditions"].pop(1),
                          code="BYPASS_CONDITION_DRIFT")

    def test_bypass_without_host_condition_refused(self):
        self.bypass_fails(lambda r: r["conditionGroup"][0]["conditions"].pop(0),
                          code="BYPASS_CONDITION_DRIFT")

    def test_bypass_without_user_agent_condition_refused(self):
        self.bypass_fails(lambda r: r["conditionGroup"][0]["conditions"].pop(2),
                          code="BYPASS_CONDITION_DRIFT")

    def test_bypass_conditions_in_separate_groups_refused(self):
        def split(rule):
            conditions = rule["conditionGroup"][0]["conditions"]
            rule["conditionGroup"] = [{"conditions": [c]} for c in conditions]
        self.bypass_fails(split, code="BYPASS_CONDITION_DRIFT")

    def test_bypass_extra_condition_refused(self):
        self.bypass_fails(lambda r: r["conditionGroup"][0]["conditions"].append(
            {"type": "path", "op": "eq", "value": "/"}), code="BYPASS_CONDITION_DRIFT")

    def test_bypass_host_user_agent_and_header_drift_refused(self):
        cases = {
            0: ("value", "bababou.com", "BYPASS_HOST_DRIFT"),
            2: ("value", "Mozilla/5.0", "BYPASS_USER_AGENT_DRIFT"),
            1: ("key", "x-other-header", "BYPASS_HEADER_DRIFT"),
        }
        for index, (field, value, code) in cases.items():
            with self.subTest(code=code):
                def mutate(rule, index=index, field=field, value=value):
                    rule["conditionGroup"][0]["conditions"][index][field] = value
                self.bypass_fails(mutate, code=code)

    def test_bypass_weak_or_padded_token_refused(self):
        for token in ("", "short", FAKE_TOKEN + " "):
            with self.subTest(length=len(token)):
                def mutate(rule, token=token):
                    rule["conditionGroup"][0]["conditions"][1]["value"] = token
                self.bypass_fails(mutate, code="BYPASS_TOKEN_WEAK")

    def test_bypass_negated_or_non_eq_condition_refused(self):
        for field, value in (("neg", True), ("op", "neq"), ("op", "sub")):
            with self.subTest(field=field, value=value):
                def mutate(rule, field=field, value=value):
                    rule["conditionGroup"][0]["conditions"][1][field] = value
                self.bypass_fails(mutate, code="BYPASS_CONDITION_DRIFT")

    def test_bypass_inactive_or_wrong_action_refused(self):
        self.bypass_fails(lambda r: r.update(active=False), code="BYPASS_RULE_INACTIVE")
        self.bypass_fails(lambda r: r["action"]["mitigate"].update(actionDuration="1h"),
                          code="BYPASS_ACTION_DRIFT")
        self.bypass_fails(lambda r: r["action"]["mitigate"].update(action="deny"))

    def test_second_bypass_rule_refused(self):
        data = with_bypass()
        data["rules"].append(bypass_rule())
        with self.assertRaises(waf.PolicyViolation):
            waf.evaluate(data, "rate-only", "bababou", True)

    def test_cli_flag_and_no_token_in_output(self):
        import contextlib
        import io
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(with_bypass(), handle)
        self.addCleanup(Path(handle.name).unlink)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(waf.main(["--phase", "rate-only", "--with-bypass",
                                       "--file", handle.name]), 0)
            self.assertEqual(waf.main(["--phase", "rate-only", "--file", handle.name]), 2)
        self.assertNotIn(FAKE_TOKEN, out.getvalue() + err.getvalue())
        self.assertIn("+bypass", out.getvalue())


if __name__ == "__main__":
    unittest.main()
