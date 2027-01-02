"""Compact agent context does not load runtime/secrets or flood token budgets."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

FILE = Path(__file__).resolve().parents[1] / "scripts/agent-task-context.py"
SPEC = importlib.util.spec_from_file_location("compact_agent_context", FILE)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
with patch("subprocess.run", return_value=SimpleNamespace(stdout="/synthetic/repo\n")):
    SPEC.loader.exec_module(MODULE)


class CompactContextContracts(unittest.TestCase):
    def fixture(self):
        return (
            patch.object(MODULE, "git", side_effect=lambda *args, **kwargs: {
                ("branch", "--show-current"): "draft/agent",
                ("rev-parse", "--verify", "HEAD"): "a" * 40,
                ("status", "--short"): " M AGENTS.md",
            }[args]),
            patch.object(MODULE, "comparison_base", return_value="origin/master"),
            patch.object(MODULE, "changed_paths", return_value=[
                "AGENTS.md", "CLAUDE.md", "scripts/quality/agent-diagnostics.py",
            ]),
            patch.object(MODULE, "suggested_skills", return_value=[
                "local-first-quality",
            ]),
        )

    def test_compact_is_default_and_reports_unverified_runtime(self):
        a, b, c, d = self.fixture()
        with a, b, c, d, contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(MODULE.main([]), 0)
        output = stdout.getvalue()
        self.assertLessEqual(len(output.splitlines()), 10)
        self.assertIn("remote-pr-state: NOT_CHECKED", output)
        self.assertIn("runtime NOT_RUN", output)
        self.assertIn("skills: local-first-quality", output)
        self.assertNotIn("Master key", output)

    def test_verbose_preserves_historical_next_steps(self):
        a, b, c, d = self.fixture()
        with a, b, c, d, contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(MODULE.main(["--verbose"]), 0)
        self.assertIn("changed-paths: 3", stdout.getvalue())
        self.assertIn("working-tree:", stdout.getvalue())
        self.assertIn("next:", stdout.getvalue())

    def test_compact_caps_path_listing(self):
        a, b, c, d = self.fixture()
        with a, b, patch.object(MODULE, "changed_paths",
                                 return_value=[f"tests/example_{i}.py"
                                               for i in range(30)]), d, \
             patch.dict(MODULE.os.environ, {"AGENT_CONTEXT_MAX_PATHS": "3"}), \
             contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(MODULE.main([]), 0)
        output = stdout.getvalue()
        self.assertIn("paths-remaining: 27", output)
        self.assertNotIn("example_4", output)


    def test_domain_routing_avoids_retired_pfsense_for_modern_services(self):
        for path in ("apps/suricata/compose.yml", "apps/haproxy/compose.yml",
                     "config/monitoring/unbound.yml"):
            self.assertNotIn("pfsense-api-debugging", MODULE.suggested_skills([path]))
        self.assertIn("pfsense-api-debugging", MODULE.suggested_skills([
            "scripts/pfsense/check.sh"
        ]))

    def test_compose_image_updates_always_route_to_catalog(self):
        self.assertEqual(MODULE.suggested_skills(["apps/graylog/compose.yml"]), [
            "nabla-service-catalog", "docker-compose-orchestration",
        ])

    def test_skill_edit_only_routes_to_quality(self):
        self.assertEqual(MODULE.suggested_skills([
            ".agents/skills/pfsense-api-debugging/SKILL.md",
            ".agents/skills/homelab-secrets/SKILL.md",
            ".agents/skills/nabla-service-catalog/METADATA.md",
        ]), ["local-first-quality"])

    def test_secret_only_and_incident_tasks_do_not_load_unrelated_skills(self):
        self.assertEqual(MODULE.suggested_skills(["config/secrets/manifest.json"]),
                         ["homelab-secrets"])
        self.assertEqual(MODULE.suggested_skills(["scripts/truenas/kill-switch.py"]),
                         ["homelab-incident-response", "homelab-runtime-status"])

    def test_initial_read_is_bounded_but_other_candidates_are_visible(self):
        a, b, c, _ = self.fixture()
        with a, b, c, patch.object(MODULE, "suggested_skills", return_value=[
            "homelab-secrets", "nabla-service-catalog", "docker-compose-orchestration", "local-first-quality",
        ]), contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(MODULE.main([]), 0)
        output = stdout.getvalue()
        self.assertIn("skills: homelab-secrets, nabla-service-catalog", output)
        self.assertIn("conditional skills (load when relevant/required): docker-compose-orchestration, local-first-quality", output)
        self.assertLessEqual(len(output.splitlines()), 10)


if __name__ == "__main__":
    unittest.main()
