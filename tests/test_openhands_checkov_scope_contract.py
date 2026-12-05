"""Limit the Checkov OpenHands Helm test-fixture exception to one file."""

from pathlib import Path
import re
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class OpenHandsCheckovScopeContract(unittest.TestCase):
    def test_checkov_remains_enabled_for_all_real_manifests(self):
        config = yaml.safe_load((ROOT / ".mega-linter.yml").read_text(encoding="utf-8"))
        self.assertIn("REPOSITORY_CHECKOV", config["ENABLE_LINTERS"])
        self.assertEqual(config["REPOSITORY_CHECKOV_CLI_LINT_MODE"], "list_of_files")
        excluded = config["REPOSITORY_CHECKOV_FILTER_REGEX_EXCLUDE"]
        self.assertEqual(excluded, "^tests/fixtures/openhands/rendered[.]yaml$")
        self.assertTrue(re.fullmatch(excluded, "tests/fixtures/openhands/rendered.yaml"))
        for path in (
            "kubernetes/openhands/namespace-policy.yaml",
            "kubernetes/openhands/values.yaml",
            "kubernetes/hermes/sandbox.yaml",
            "apps/prometheus/compose.yml",
        ):
            with self.subTest(path=path):
                self.assertIsNone(re.fullmatch(excluded, path))
        self.assertNotIn("REPOSITORY_CHECKOV", config.get("DISABLE_LINTERS", []))

    def test_real_networkpolicy_exists_and_writable_root_exception_is_explicit(self):
        yaml_path = ROOT / "kubernetes/openhands/namespace-policy.yaml"
        docs = list(yaml.safe_load_all(yaml_path.read_text(encoding="utf-8")))
        self.assertEqual(len(docs), 2)
        ns, policy = docs
        self.assertEqual(ns["metadata"]["labels"]["pod-security.kubernetes.io/enforce"], "restricted")
        self.assertEqual(policy["kind"], "NetworkPolicy")
        self.assertEqual(policy["metadata"]["namespace"], "openhands")
        self.assertEqual(
            policy["spec"],
            {"podSelector": {}, "policyTypes": ["Ingress", "Egress"], "ingress": [], "egress": []},
        )
        values = yaml.safe_load((ROOT / "kubernetes/openhands/values.yaml").read_text(encoding="utf-8"))
        self.assertEqual(values["service"]["type"], "ClusterIP")
        self.assertFalse(values["ingress"]["enabled"])
        self.assertFalse(values["securityContext"]["privileged"])
        self.assertFalse(values["securityContext"]["allowPrivilegeEscalation"])
        self.assertFalse(values["securityContext"]["readOnlyRootFilesystem"])


if __name__ == "__main__":
    unittest.main()
