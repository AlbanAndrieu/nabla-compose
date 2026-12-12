from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RENOVATE = ROOT / "renovate.json"
DEPENDABOT = ROOT / ".github" / "dependabot.yml"
RENOVATE_WORKFLOW = ROOT / ".github" / "workflows" / "renovate.yml"


class RenovateConfigContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = json.loads(RENOVATE.read_text(encoding="utf-8"))

    def test_renovate_is_single_routine_update_producer(self) -> None:
        self.assertFalse(
            DEPENDABOT.exists(),
            ".github/dependabot.yml must stay absent so Dependabot version updates "
            "do not compete with Renovate",
        )
        self.assertTrue(RENOVATE_WORKFLOW.exists())

    def test_security_alert_label_is_additive(self) -> None:
        extends = self.config["extends"]
        self.assertIn(
            ":enableVulnerabilityAlertsWithAdditionalLabel('security')",
            extends,
        )
        self.assertNotIn(
            ":enableVulnerabilityAlertsWithLabel('security')",
            extends,
        )
        self.assertEqual(self.config["labels"], ["dependencies", "renovate"])

    def test_security_remediation_is_immediate_but_bounded(self) -> None:
        self.assertEqual(self.config["minimumReleaseAge"], "7 days")
        vulnerability_alerts = self.config["vulnerabilityAlerts"]
        self.assertEqual(vulnerability_alerts["prConcurrentLimit"], 2)
        self.assertFalse(vulnerability_alerts["automerge"])
        self.assertEqual(self.config["prConcurrentLimit"], 2)
        self.assertEqual(self.config["branchConcurrentLimit"], 2)

    def test_missing_token_fails_instead_of_skipping_scan(self) -> None:
        workflow = RENOVATE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Require Renovate token", workflow)
        self.assertIn("if: env.RENOVATE_TOKEN == ''", workflow)
        self.assertIn("exit 1", workflow)
        self.assertLess(workflow.index("Require Renovate token"), workflow.index("name: Checkout"))
        self.assertNotIn("Skip Renovate when token is unavailable", workflow)

    def test_docker_stack_groups_and_langfuse_hold(self) -> None:
        rules = self.config["packageRules"]
        self.assertFalse(any(r.get("groupName") == "Docker images" for r in rules))
        for name in ("sentry", "wazuh", "scanopy"):
            rule = next(r for r in rules if r.get("matchFileNames") == [f"apps/{name}/compose.yml"])
            self.assertEqual(rule["matchDatasources"], ["docker"])
            self.assertNotIn("major", rule["matchUpdateTypes"])
            self.assertFalse(rule["automerge"])
        hold = next(r for r in rules if r.get("matchFileNames") == ["apps/langfuse/compose.yml"])
        self.assertTrue(hold["dependencyDashboardApproval"])
        self.assertFalse(hold["automerge"])

    def test_weekly_docker_window_covers_delayed_monday_runs(self) -> None:
        rule = next(r for r in self.config["packageRules"]
                    if r.get("matchDatasources") == ["docker"] and "schedule" in r)
        self.assertEqual(rule["schedule"], ["* * * * 1"])

    def test_pre_commit_hooks_are_updated_by_renovate(self) -> None:
        # The pre-commit manager is disabled by default in Renovate.
        self.assertTrue(self.config["pre-commit"]["enabled"])
        rule = next(r for r in self.config["packageRules"] if r.get("matchManagers") == ["pre-commit"])
        self.assertFalse(rule["automerge"])
        self.assertEqual(rule["groupName"], "pre-commit hooks")


if __name__ == "__main__":
    unittest.main()
