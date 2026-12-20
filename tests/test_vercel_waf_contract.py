"""Offline contract tests for Bababou Vercel WAF policy (no secrets/network)."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "terraform/vercel-waf/main.tf"
TERRAGRUNT = ROOT / "infrastructure/vercel-waf/terragrunt.hcl"
RUNBOOK = ROOT / "terraform/vercel-waf/README.md"
ALBAN = ROOT / "terraform/vercel-waf/alban.tf"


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
        # Only one custom rule to respect Vercel Hobby's limit.
        self.assertEqual(len(re.findall(r'^\s*rule\s*\{', self.config, re.M)), 1)
        self.assertIn('action = "rate_limit"', self.config)
        self.assertIn('active      = true', self.config)
        self.assertRegex(self.config, r'\blimit\s*=\s*300\b')
        self.assertRegex(self.config, r'\bwindow\s*=\s*60\b')
        self.assertIn('keys   = ["ip"]', self.config)
        self.assertIn('algo   = "fixed_window"', self.config)
        self.assertNotRegex(self.config, r'(?m)^\s*action_duration\s*=')
        self.assertIn('action = "deny"', self.config)

    def test_only_verified_custom_domains_no_preview(self):
        actual_hosts = set(re.findall(r'value\s*=\s*"([^"]+)"', self.config))
        self.assertEqual(
            actual_hosts,
            {"www.bababou.com", "bababou.com", "bababou.albandrieu.com"},
        )
        self.assertNotIn("vercel.app", self.config)
        self.assertEqual(len(re.findall(r'type\s*=\s*"host"', self.config)), 3)
        self.assertEqual(len(re.findall(r'op\s*=\s*"eq"', self.config)), 3)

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
        # Règle de débit support-chat + exception H17 (19/12/2026).
        self.assertEqual(len(re.findall(r'^\s*rule\s*\{', config, re.M)), 2)
        self.assertIn('dynamic "owasp"', config)
        self.assertIn('alban_support_kill_switch', config)
        self.assertIn('var.alban_support_kill_switch ? "deny" : "rate_limit"', config)
        self.assertIn('limit  = 6', config)
        self.assertIn('window = 300', config)
        self.assertIn('keys   = ["ip"]', config)
        self.assertIn('value = "/api/support-chat"', config)
        self.assertIn('value = "www.albanandrieu.com"', config)
        self.assertIn('value = "albanandrieu.com"', config)
        self.assertNotIn('vercel.app', config)

    def test_h17_bypass_is_scoped_to_catalog_path_and_secret_header(self):
        config = ALBAN.read_text(encoding="utf-8")
        self.assertEqual(config.count('action = "bypass"'), 1)
        self.assertIn('value = "/api/homelab-catalog-v2"', config)
        self.assertIn('key = "x-nabla-catalog-probe"', config)
        # Chaque groupe exige le chemin ; la valeur secrète n'est jamais dans le code.
        self.assertEqual(config.count("[local.catalog_probe_path, {"), 2)
        self.assertRegex(config, r'variable "alban_catalog_probe_key" \{[^}]*sensitive\s*=\s*true')
        self.assertRegex(config, r'variable "alban_catalog_probe_key" \{[^}]*default\s*=\s*""')
        self.assertNotIn("bypassSystem", config)


if __name__ == "__main__":
    unittest.main()
