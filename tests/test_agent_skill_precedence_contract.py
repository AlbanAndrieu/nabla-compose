"""No-network regression tests for the Nabla skill-precedence policy check."""
from __future__ import annotations

import json
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/quality/check-agent-skill-precedence.py"
SPEC = importlib.util.spec_from_file_location("agent_skill_precedence", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def fixture(root: Path) -> None:
    for relative, (heading, markers) in MODULE.REQUIRED.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        prefix = f"{heading}\n" if heading else ""
        path.write_text(prefix + "\n".join(markers) + "\n", encoding="utf-8")

    (root / "opencode.json").write_text(json.dumps({"model": "test/model"}))
    for relative, body in (
        (".opencode/agents/build.md", "Read AGENTS.md and agent.md."),
        (".opencode/agents/reviewer.md", "Read AGENTS.md."),
    ):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("---\ndescription: fixture\n---\n" + body + "\n")



class SkillPrecedenceContractTest(unittest.TestCase):
    def test_complete_policy_fixture_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            self.assertEqual(MODULE.audit(root), [])
            self.assertEqual(MODULE.main(["--root", str(root)]), 0)

    def test_active_roadmap_acceptance_marker_cannot_disappear(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            path = root / "docs/roadmap.md"
            path.write_text(path.read_text().replace(
                "## Priorités exécutables — décision du 13 décembre",
                "## Backlog alternatif",
            ))
            issues = MODULE.audit(root)
            self.assertTrue(any(
                "docs/roadmap.md" in issue
                and "## Priorités exécutables — décision du 13 décembre" in issue
                for issue in issues
            ))

    def test_removed_precedence_marker_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            path = root / "AGENTS.md"
            path.write_text(path.read_text().replace("Nabla project skills", ""))
            issues = MODULE.audit(root)
            self.assertTrue(any(
                "AGENTS.md" in issue and "Nabla project skills" in issue
                for issue in issues
            ))
            self.assertEqual(MODULE.main(["--root", str(root)]), 1)

    def test_external_skills_installation_approval_cannot_be_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            # The policy moved verbatim to the roadmap archive with #437.
            path = root / "docs/archive/roadmap-through-2026-10-24.md"
            self.assertIn("Ask the user", path.read_text())
            path.write_text(path.read_text().replace("Ask the user", "Install automatically"))
            self.assertTrue(any("Ask the user" in issue for issue in MODULE.audit(root)))

    def test_markers_outside_scoped_section_do_not_mask_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            path = root / "AGENTS.md"
            text = path.read_text()
            text = (text.replace("democratic-csi", "", 1)
                    + "\n## Different section\n\ndemocratic-csi\n")
            path.write_text(text)
            self.assertTrue(any("democratic-csi" in issue for issue in MODULE.audit(root)))

    def test_missing_observer_provenance_policy_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            matrix = root / "docs/agent-execution-modes.md"
            matrix.write_text(matrix.read_text().replace(
                "fastapi-sample.fastapicloud.dev/sickz", "no-provenance"
            ))
            assert any("fastapi-sample.fastapicloud.dev/sickz" in issue
                       for issue in MODULE.audit(root))

    def test_missing_policy_file_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            (root / "docs/agent-skills-architecture.md").unlink()
            self.assertTrue(any("missing or unreadable" in issue for issue in MODULE.audit(root)))

    def test_agent_adapter_must_point_to_agents_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            path = root / ".github/copilot-instructions.md"
            path.write_text("A separate unreviewed policy")
            issues = MODULE.audit(root)
            self.assertTrue(any(
                ".github/copilot-instructions.md" in issue for issue in issues
            ))

    def test_main_quality_gate_must_run_policy_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            gate = root / "scripts/agent-quality-gate.sh"
            gate.write_text("run_compact skips-all-policy-checks")
            self.assertTrue(any(
                "scripts/agent-quality-gate.sh" in issue
                for issue in MODULE.audit(root)
            ))

    def test_opencode_does_not_double_load_root_instructions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            (root / "opencode.json").write_text(
                json.dumps({"instructions": ["./agent.md"]})
            )
            self.assertTrue(any(
                "duplicate canonical/build instructions" in issue
                for issue in MODULE.audit(root)
            ))

    def test_opencode_root_policy_indirect_globs_and_paths_are_rejected(self):
        examples = (
            "././AGENTS.md", "docs/../AGENTS.md", "./agent.md",
            "*.md", "AGENT?.md", "**/*.md",
        )
        for instruction in examples:
            with self.subTest(instruction=instruction):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    fixture(root)
                    (root / "opencode.json").write_text(json.dumps({
                        "instructions": [instruction]
                    }))
                    self.assertTrue(any(
                        "duplicate canonical/build instructions" in issue
                        for issue in MODULE.audit(root)
                    ))

    def test_opencode_scoped_instructions_are_permitted(self):
        for instruction in ("docs/*.md", ".opencode/commands/*.md",
                            "docs/agent-execution-modes.md"):
            with self.subTest(instruction=instruction):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    fixture(root)
                    (root / "opencode.json").write_text(json.dumps({
                        "instructions": [instruction]
                    }))
                    self.assertEqual(MODULE.audit(root), [])

    def test_build_must_retain_compact_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            path = root / ".opencode/agents/build.md"
            path.write_text(path.read_text().replace("agent.md", "missing.md"))
            self.assertTrue(any(
                "build must load compact agent.md" in issue
                for issue in MODULE.audit(root)
            ))

    def test_reviewer_must_not_preload_build_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            path = root / ".opencode/agents/reviewer.md"
            path.write_text(path.read_text() + "Also read agent.md.\n")
            self.assertTrue(any(
                "reviewer must not preload agent.md" in issue
                for issue in MODULE.audit(root)
            ))

    def test_bad_config_and_missing_agent_entry_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            (root / "opencode.json").write_text("{invalid")
            (root / ".opencode/agents/build.md").unlink()
            issues = MODULE.audit(root)
            self.assertTrue(any("invalid JSON" in issue for issue in issues))
            self.assertTrue(any("missing or unreadable agent entry" in issue
                                for issue in issues))

    def test_build_adapter_context_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            (root / "agent.md").write_text("A" * 2201 + "\n")
            self.assertTrue(any("2200-byte context budget" in issue
                                for issue in MODULE.audit(root)))

    def test_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            before = {
                str(p.relative_to(root)): p.read_bytes()
                for p in root.rglob("*") if p.is_file()
            }
            self.assertEqual(MODULE.audit(root), [])
            after = {
                str(p.relative_to(root)): p.read_bytes()
                for p in root.rglob("*") if p.is_file()
            }
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
