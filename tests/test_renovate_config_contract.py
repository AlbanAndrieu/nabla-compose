from __future__ import annotations

import json
import re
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
        # addLabels ajoute "security" sans remplacer les libellés par défaut ;
        # le preset :enableVulnerabilityAlertsWithAdditionalLabel n'existe pas.
        extends = self.config["extends"]
        self.assertFalse([p for p in extends if "enableVulnerabilityAlerts" in p])
        alerts = self.config["vulnerabilityAlerts"]
        self.assertEqual(alerts["addLabels"], ["security"])
        self.assertNotIn("labels", alerts)
        self.assertEqual(self.config["labels"], ["dependencies", "renovate"])

    def test_security_remediation_is_immediate_but_bounded(self) -> None:
        self.assertEqual(self.config["minimumReleaseAge"], "7 days")
        vulnerability_alerts = self.config["vulnerabilityAlerts"]
        self.assertEqual(vulnerability_alerts["prConcurrentLimit"], 2)
        self.assertNotIn("automerge", vulnerability_alerts)
        self.assertFalse(self.config["automerge"])
        self.assertEqual(self.config["prConcurrentLimit"], 4)
        self.assertEqual(self.config["branchConcurrentLimit"], 4)
        self.assertEqual(self.config["prHourlyLimit"], 2)

    def test_gitlab_runner_keeps_the_seven_day_release_quarantine(self) -> None:
        # La config GitLab active l'automerge plateforme : sans ce délai elle
        # adopterait une version publiée depuis moins de 7 jours.
        gitlab = json.loads((ROOT / ".gitlab" / "renovate.json").read_text(encoding="utf-8"))
        self.assertEqual(gitlab.get("minimumReleaseAge"), "7 days")

    def test_missing_app_credentials_fail_instead_of_skipping_scan(self) -> None:
        workflow = RENOVATE_WORKFLOW.read_text(encoding="utf-8")
        guard = workflow.index("Require Renovate App credentials")
        self.assertIn("HAS_PRIVATE_KEY: ${{ secrets.RENOVATE_APP_PRIVATE_KEY != '' }}", workflow)
        self.assertIn("exit 1", workflow)
        self.assertLess(guard, workflow.index("Create GitHub App token"))
        self.assertLess(guard, workflow.index("name: Checkout"))
        self.assertNotIn("Skip Renovate when token is unavailable", workflow)

    def test_renovate_runs_with_a_short_lived_app_token(self) -> None:
        workflow = RENOVATE_WORKFLOW.read_text(encoding="utf-8")
        # The 07/12 run skipped silently on a missing long-lived PAT; the App token replaces it.
        self.assertNotIn("secrets.RENOVATE_TOKEN", workflow)
        self.assertRegex(workflow, r"actions/create-github-app-token@[0-9a-f]{40} ")
        self.assertIn("token: ${{ steps.app-token.outputs.token }}", workflow)
        # The private key reaches only the token action, never a shell step.
        self.assertEqual(workflow.count("secrets.RENOVATE_APP_PRIVATE_KEY"), 2)
        # vulnerabilityAlerts needs the Dependabot alerts API; the 13/12 run warned it was denied.
        self.assertIn("permission-vulnerability-alerts: read", workflow)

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

    def test_docker_windows_cover_all_three_scheduled_runs(self) -> None:
        rule = next(r for r in self.config["packageRules"]
                    if r.get("matchDatasources") == ["docker"] and "schedule" in r)
        self.assertEqual(rule["schedule"], ["* * * * 1,3,5"])
        self.assertIn('cron: "17 5 * * 1,3,5"', RENOVATE_WORKFLOW.read_text())

    def test_pre_commit_hooks_are_updated_by_renovate(self) -> None:
        # The pre-commit manager is disabled by default in Renovate.
        self.assertTrue(self.config["pre-commit"]["enabled"])
        rule = next(r for r in self.config["packageRules"] if r.get("matchManagers") == ["pre-commit"])
        self.assertTrue(rule["automerge"])
        self.assertEqual(rule["groupName"], "pre-commit hooks")

    def test_queue_prioritizes_patches_before_digest_and_major_updates(self) -> None:
        priorities = {
            tuple(rule["matchUpdateTypes"]): rule["prPriority"]
            for rule in self.config["packageRules"]
            if "prPriority" in rule
        }
        self.assertGreater(priorities[("patch",)], priorities[("digest", "pinDigest")])
        self.assertGreater(priorities[("patch",)], priorities[("major",)])

    def test_automerge_only_non_deployed_low_risk_updates(self) -> None:
        # Décision propriétaire 16/12 : auto-merge par défaut, mais derrière les
        # checks requis du ruleset master (pre-commit, GitGuardian).
        rules = self.config["packageRules"]
        for managers in (["npm"], ["github-actions"], ["pre-commit"]):
            for rule in (r for r in rules if r.get("matchManagers") == managers):
                self.assertTrue(rule["automerge"], managers)
                self.assertNotIn("major", rule.get("matchUpdateTypes", []))
        self.assertTrue(self.config["lockFileMaintenance"]["automerge"])
        self.assertFalse(self.config["platformAutomerge"])
        self.assertFalse(self.config["ignoreTests"])
        self.assertEqual(self.config["automergeType"], "pr")
        # Les images Docker sont déployées (Doco-CD suit master) : jamais d'auto-merge.
        for rule in rules:
            if "automerge" in rule and (rule.get("matchDatasources") == ["docker"] or "major" in rule.get("matchUpdateTypes", [])):
                self.assertFalse(rule["automerge"], rule["description"])
        self.assertFalse(self.config.get("automerge", False))

    def test_patch_minor_default_and_operational_hold(self) -> None:
        rule = self.config["packageRules"][0]
        self.assertEqual(rule["matchUpdateTypes"], ["minor", "patch"])
        self.assertTrue(rule["automerge"])
        self.assertFalse(self.config["automerge"])

    def test_catalog_post_upgrade_regenerates_only_canonical_outputs(self) -> None:
        import yaml

        rule = next(r for r in self.config["packageRules"] if "postUpgradeTasks" in r)
        self.assertEqual(rule["matchManagers"], ["docker-compose"])
        self.assertEqual(rule["matchDatasources"], ["docker"])
        tasks = rule["postUpgradeTasks"]
        self.assertEqual(tasks["executionMode"], "branch")
        self.assertEqual(tasks["installTools"], {"uv": {}})
        self.assertEqual(set(tasks["fileFilters"]), {
            "catalog/generated/entities.json",
            "catalog/generated/homelab.cdx.json",
            "catalog/generated/identity-map.json",
            "catalog/generated/operator-inventory.json",
        })
        workflow = yaml.safe_load(RENOVATE_WORKFLOW.read_text(encoding="utf-8"))
        env = workflow["jobs"]["renovate"]["steps"][-1]["env"]
        allowed = json.loads(env["RENOVATE_ALLOWED_COMMANDS"])
        self.assertEqual(len(allowed), 3)
        command = (
            "uv run --locked --python 3.12 --no-default-groups --group test "
            "python scripts/generate-catalog-v2-artifacts.py"
        )
        self.assertEqual(tasks["commands"], [command, command + " --check"])
        for task in tasks["commands"]:
            self.assertTrue(any(re.fullmatch(pattern, task) for pattern in allowed))
        for bad in (command + "; env", command.replace("3.12", "3x12"),
                    command.replace(".py", "Xpy"), "bash scripts/other.sh"):
            self.assertFalse(any(re.fullmatch(pattern, bad) for pattern in allowed))
        self.assertNotIn("RENOVATE_ALLOW_SHELL_EXECUTOR_FOR_POST_UPGRADE_COMMANDS", env)

    def test_catalog_changes_trigger_rebuild_on_current_base(self) -> None:
        import yaml

        rules = [r for r in self.config["packageRules"] if "postUpgradeTasks" in r]
        self.assertEqual(len(rules), 2)
        paths = {
            "catalog/generated/entities.json",
            "catalog/generated/homelab.cdx.json",
            "catalog/generated/identity-map.json",
            "catalog/generated/operator-inventory.json",
        }
        for rule in rules:
            self.assertEqual(rule["rebaseWhen"], "behind-base-branch")
            self.assertTrue(rule["updateNotScheduled"])
            self.assertTrue(paths.issubset(rule["postUpgradeTasks"]["fileFilters"]))
            self.assertTrue(rule["postUpgradeTasks"]["commands"][-1].endswith(
                "scripts/generate-catalog-v2-artifacts.py --check"
            ))
        # Only catalog-producing rules opt into proactive rebasing.
        self.assertEqual(self.config["rebaseWhen"], "auto")
        self.assertTrue(all("rebaseWhen" not in r for r in self.config["packageRules"] if r not in rules))
        workflow = yaml.load(RENOVATE_WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.assertEqual(workflow["on"]["push"]["branches"], ["master"])
        self.assertEqual(set(workflow["on"]["push"]["paths"]), paths)
        self.assertIn("workflow_dispatch", workflow["on"])
        self.assertIn("schedule", workflow["on"])
        self.assertNotIn("pull_request_target", workflow["on"])
        self.assertEqual(workflow["concurrency"], {"group": "renovate", "cancel-in-progress": "false"})
        self.assertEqual(workflow["jobs"]["renovate"]["if"], "github.ref == 'refs/heads/master'")

    def test_dependabot_automerge_is_bounded(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "dependabot-automerge.yml").read_text(encoding="utf-8")
        # Déclencheur sans secrets ni jeton d'écriture pour les forks.
        self.assertIn("  pull_request:\n", workflow)
        self.assertNotIn("pull_request_target", workflow)
        self.assertIn("permissions: {}", workflow)
        self.assertIn("github.event.pull_request.user.login == 'dependabot[bot]'", workflow)
        self.assertNotIn("github.actor", workflow)
        self.assertRegex(workflow, r"dependabot/fetch-metadata@[0-9a-f]{40} ")
        # Arme seulement l'auto-merge : les checks requis décident, jamais de merge direct.
        self.assertIn("gh pr merge --auto --squash", workflow)
        self.assertNotIn("--admin", workflow)
        self.assertIn("== 'version-update:semver-patch'", workflow)
        self.assertIn("== 'version-update:semver-minor'", workflow)
        self.assertIn("required_status_checks", workflow)
        self.assertIn("allow_auto_merge", workflow)
        self.assertIn("--match-head-commit", workflow)
        self.assertIn("package-ecosystem != 'docker'", workflow)


if __name__ == "__main__":
    unittest.main()
