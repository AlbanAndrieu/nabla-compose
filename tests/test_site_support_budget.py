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

    def test_guardrails_are_gpt41_judges_registered_when_absent(self):
        from unittest.mock import patch
        policy = module.policy_check()
        names = [(g["guardrail_name"], g["litellm_params"]["mode"]) for g in policy["guardrails"]]
        self.assertEqual(names, [("site-support-request", "pre_call")])
        for guard in policy["guardrails"]:
            params = guard["litellm_params"]
            self.assertEqual((params["guardrail"], params["judge_model"], params["on_failure"]), ("llm_as_a_judge", "gpt-4.1", "block"))
            self.assertEqual(sum(c["weight"] for c in params["criteria"]), 100)
        listed = {"guardrails": [{"guardrail_name": "site-support-request"}]}
        with patch.object(module.lib, "request", return_value=(200, listed)):
            self.assertEqual(module.missing_guardrails("m", policy), [])
        with patch.object(module.lib, "request", return_value=(200, {"guardrails": []})):
            self.assertEqual(module.missing_guardrails("m", policy), policy["guardrails"])
        with patch.object(module.lib, "request", return_value=(0, None)):
            self.assertIsNone(module.missing_guardrails("m", policy))


if __name__ == "__main__":
    unittest.main()
