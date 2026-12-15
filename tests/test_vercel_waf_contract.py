"""Offline contract tests for Bababou Vercel WAF policy (no secrets/network)."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "terraform/vercel-waf/main.tf"
TERRAGRUNT = ROOT / "infrastructure/vercel-waf/terragrunt.hcl"
RUNBOOK = ROOT / "terraform/vercel-waf/README.md"
ALBAN = ROOT / "terraform/vercel-waf/alban.tf"
BYPASS_AGENT = "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)"


class BababouWafContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = CONFIG.read_text(encoding="utf-8")
        cls.terragrunt = TERRAGRUNT.read_text(encoding="utf-8")
        cls.runbook = RUNBOOK.read_text(encoding="utf-8")

    def test_enterprise_owasp_is_explicit_opt_in(self):
        self.assertRegex(
            self.config,
            r'variable "enable_owasp_blocking"\s*\{[^}]*default\s*=\s*false',
        )
        self.assertIn('var.enable_owasp_blocking ? "deny" : "log"', self.config)
        for group in ("sqli", "xss", "rce"):
            with self.subTest(group=group):
                self.assertRegex(
                    self.config,
                    rf'\b{group}\s*=\s*\{{\s*action\s*=\s*local.owasp_attack_action,\s*active\s*=\s*true\s*\}}',
                )
        self.assertRegex(
            self.config,
            r'\bgen\s*=\s*\{\s*action\s*=\s*"log",\s*active\s*=\s*true\s*\}',
        )

    def test_firewall_bot_protection_and_destroy_guard(self):
        self.assertRegex(self.config, r'\benabled\s*=\s*true')
        self.assertRegex(
            self.config,
            r'bot_protection\s*\{\s*action\s*=\s*"challenge"\s*active\s*=\s*true',
        )
        self.assertRegex(self.config, r'prevent_destroy\s*=\s*true')

    def test_one_hobby_compatible_rate_rule(self):
        # Deux règles custom : le bypass Nuclei et l'unique règle de débit (Hobby : 3 règles).
        self.assertEqual(len(re.findall(r'^\s*rule\s*\{', self.config, re.M)), 2)
        self.assertEqual(len(re.findall(r'action\s*=\s*"rate_limit"', self.config)), 1)
        self.assertIn('action = "rate_limit"', self.config)
        self.assertIn('active      = true', self.config)
        self.assertRegex(self.config, r'\blimit\s*=\s*300\b')
        self.assertRegex(self.config, r'\bwindow\s*=\s*60\b')
        self.assertIn('keys   = ["ip"]', self.config)
        self.assertIn('algo   = "fixed_window"', self.config)
        self.assertNotRegex(self.config, r'(?m)^\s*action_duration\s*=')
        self.assertIn('action = "deny"', self.config)

    def test_only_verified_custom_domains_no_preview(self):
        actual_values = set(re.findall(r'value\s*=\s*"([^"]+)"', self.config))
        self.assertEqual(
            actual_values,
            {"www.bababou.com", "bababou.com", "bababou.albandrieu.com", BYPASS_AGENT},
        )
        self.assertNotIn("vercel.app", self.config)
        # 3 hôtes de la règle de débit + 1 hôte de la règle bypass.
        self.assertEqual(len(re.findall(r'type\s*=\s*"host"', self.config)), 4)
        self.assertEqual(len(re.findall(r'op\s*=\s*"eq"', self.config)), 6)

    def test_nuclei_bypass_rule_is_scoped_by_host_header_and_user_agent(self):
        # Variable secrète : sensible, sans valeur par défaut, validée, jamais littérale.
        variable = re.search(
            r'variable "nuclei_waf_bypass_token"\s*\{(.*?)\n\}', self.config, re.S
        )
        self.assertIsNotNone(variable)
        body = variable.group(1)
        self.assertRegex(body, r'sensitive\s*=\s*true')
        self.assertNotRegex(body, r'(?m)^\s*default\s*=')
        self.assertRegex(body, r'length\(var\.nuclei_waf_bypass_token\)\s*>=\s*32')
        # Les trois conditions cumulées sont dans UN seul groupe, avec l'action bypass.
        group = re.search(
            r'name\s*=\s*"Nabla Nuclei scan bypass".*?condition_group\s*=\s*\[(.*?)\n\s*\]\n'
            r'\s*action\s*=\s*\{\s*action\s*=\s*"bypass"\s*\}',
            self.config,
            re.S,
        )
        self.assertIsNotNone(group)
        conditions = group.group(1)
        self.assertEqual(len(re.findall(r'conditions\s*=', conditions)), 1)
        self.assertEqual(len(re.findall(r'\btype\s*=', conditions)), 3)
        self.assertIn('{ type = "host", op = "eq", value = "www.bababou.com" }', conditions)
        self.assertIn(
            '{ type = "header", op = "eq", key = "x-nabla-scan-token", '
            'value = var.nuclei_waf_bypass_token }',
            conditions,
        )
        self.assertIn(
            '{ type = "user_agent", op = "eq", value = "' + BYPASS_AGENT + '" }', conditions
        )
        self.assertEqual(len(re.findall(r'"bypass"', self.config)), 1)
        self.assertEqual(len(re.findall(r'var\.nuclei_waf_bypass_token', self.config)), 4)

    def test_bypass_token_is_documented_for_the_owner_only(self):
        for required in ("NUCLEI_WAF_BYPASS_TOKEN", "TF_VAR_nuclei_waf_bypass_token",
                         "--with-bypass", "payment_required", "NOT APPLIED"):
            with self.subTest(required=required):
                self.assertIn(required, self.runbook)

    def test_garage_ownership_and_safe_apply_runbook(self):
        self.assertIn('include "root"', self.terragrunt)
        self.assertIn('find_in_parent_folders("terraform/vercel-waf")', self.terragrunt)
        for required in ("terragrunt-safe.sh", "import", "NOT APPLIED", "rollback"):
            self.assertIn(required.lower(), self.runbook.lower())
        self.assertNotRegex(self.config, r'(?i)(api_token|access_key|secret_key)\s*=')


class AlbanWafContract(unittest.TestCase):
    """nabla-site-alban keeps its baseline and enforces a scoped support rate rule."""

    def test_alban_baseline_is_imported_not_created(self):
        config = ALBAN.read_text(encoding="utf-8")
        self.assertRegex(
            config,
            r'import\s*\{\s*to\s*=\s*vercel_firewall_config\.alban\s*'
            r'id\s*=\s*"team_[A-Za-z0-9]+/prj_[A-Za-z0-9]+"',
        )
        self.assertRegex(config, r'bot_protection\s*\{\s*action\s*=\s*"challenge"\s*active\s*=\s*true')
        self.assertIn('gen  = { action = "log", active = true }', config)
        self.assertEqual(config.count("local.owasp_attack_action"), 3)
        self.assertRegex(config, r'prevent_destroy\s*=\s*true')
        self.assertEqual(len(re.findall(r'^\s*rule\s*\{', config, re.M)), 1)
        self.assertIn('alban_support_kill_switch', config)
        self.assertIn('var.alban_support_kill_switch ? "deny" : "rate_limit"', config)
        self.assertIn('limit  = 6', config)
        self.assertIn('window = 300', config)
        self.assertIn('keys   = ["ip"]', config)
        self.assertIn('value = "/api/support-chat"', config)
        self.assertIn('value = "www.albanandrieu.com"', config)
        self.assertIn('value = "albanandrieu.com"', config)
        self.assertNotIn('vercel.app', config)


if __name__ == "__main__":
    unittest.main()
