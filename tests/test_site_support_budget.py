"""Static and pure policy tests for budget isolation, no network or secrets."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/reconcile-site-support-budget.py"
spec = importlib.util.spec_from_file_location("site_support_budget_test", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class BudgetTests(unittest.TestCase):
    def test_scoped_budget_and_header_wiring(self):
        value = module.policy_check()
        self.assertEqual(value["endUserId"], "site-support@albandrieu.com")
        self.assertEqual(value["budgetUsd"], 3)
        self.assertEqual(value["duration"], "30d")

    def test_no_claim_when_missing_or_mismatch(self):
        p = module.policy_check()
        self.assertFalse(module.matches(None, p))
        self.assertFalse(module.matches({"end_user_id":p["endUserId"],"max_budget":10,"budget_duration":"30d"},p))
        self.assertTrue(module.matches({"end_user_id":p["endUserId"],"max_budget":3,"budget_duration":"30d"},p))

    def test_no_mutation_on_check(self):
        from unittest.mock import patch
        with patch.object(module.lib, "request") as remote:
            self.assertEqual(module.main(["--check"]), 0)
            remote.assert_not_called()

    def test_guardrails_are_moderation_then_mini_judge_and_reconciled(self):
        from unittest.mock import patch
        policy = module.policy_check()
        names = [(g["guardrail_name"], g["litellm_params"]["guardrail"], g["litellm_params"]["mode"]) for g in policy["guardrails"]]
        self.assertEqual(names, [("site-support-moderation", "openai_moderation", "pre_call"), ("site-support-request", "llm_as_a_judge", "pre_call")])
        moderation, judge = (g["litellm_params"] for g in policy["guardrails"])
        self.assertEqual(moderation["api_key"], "os.environ/NABLA_FREE_OPENAI_API_KEY")  # a reference, never a value
        self.assertEqual((judge["judge_model"], judge["on_failure"]), ("gpt-4.1-mini", "block"))
        self.assertEqual(sum(c["weight"] for c in judge["criteria"]), 100)
        current = [{"guardrail_id": g["guardrail_name"] + "-id", "guardrail_name": g["guardrail_name"],
                    "litellm_params": {**g["litellm_params"], "api_key": "masked"}} for g in policy["guardrails"]]
        with patch.object(module.lib, "request", return_value=(200, {"guardrails": current})):
            self.assertEqual(module.guardrail_drift("m", policy), ([], []))
        old_judge = {**current[1], "litellm_params": {**current[1]["litellm_params"], "judge_model": "gpt-4.1"}}
        with patch.object(module.lib, "request", return_value=(200, {"guardrails": [old_judge]})) as remote:
            self.assertEqual(module.guardrail_drift("m", policy), ([policy["guardrails"][0]], [("site-support-request-id", policy["guardrails"][1])]))
            self.assertEqual(remote.call_args.args[0], "/v2/guardrails/list")
        with patch.object(module.lib, "request", return_value=(0, None)):
            self.assertIsNone(module.guardrail_drift("m", policy))

    def test_apply_creates_missing_and_puts_stale_guardrails(self):
        from unittest.mock import patch
        policy = module.policy_check()
        calls = []
        stale = {"guardrail_id": "g/1", "guardrail_name": "site-support-request", "litellm_params": {"judge_model": "gpt-4.1"}}
        lists = iter([{"guardrails": [stale]}, {"guardrails": [
            {"guardrail_id": "m", "guardrail_name": g["guardrail_name"], "litellm_params": g["litellm_params"]} for g in policy["guardrails"]]}])

        def request(path, master, body=None, method=None):
            calls.append((path, method))
            if path == "/v2/guardrails/list":
                return 200, next(lists)
            if path.startswith("/customer/info"):
                return 200, {"end_user_id": policy["endUserId"], "max_budget": policy["budgetUsd"], "budget_duration": policy["duration"]}
            return 200, {}

        with patch.object(module.lib, "container_environment", return_value={"LITELLM_MASTER_KEY": "m"}), patch.object(module.lib, "request", request):
            self.assertEqual(module.main(["--apply"]), 0)
        self.assertIn(("/guardrails", None), calls)
        self.assertIn(("/guardrails/g%2F1", "PUT"), calls)


if __name__ == "__main__":
    unittest.main()
