"""Static regressions for instructions moved out of the model's prose."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def normalized(path):
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8")).casefold()


class InstructionContracts(unittest.TestCase):
    def test_skill_within_context_budget(self):
        skill = ROOT / ".agents/skills/nabla-roadmap-loop/SKILL.md"
        self.assertLess(skill.stat().st_size, 20_000)
        self.assertLess(skill.stat().st_size, 10_511)

    def test_markers_are_whitespace_insensitive(self):
        skill = normalized(".agents/skills/nabla-roadmap-loop/SKILL.md")
        job = normalized("docs/agent-pass-job.message.md")
        for token in ("agents.md", "agent-pass-triage.py start", "agent-pass-triage.py check",
                      "agent-pass-triage.py report", "not_run", "pr en draft", "appel d'outil"):
            self.assertIn(token, skill)
        for token in ("action 1", "action 2", "yieldms: 120000", "en_cours",
                      "appel d'outil", "--run-id", "no_reply", "jamais de merge"):
            self.assertIn(token, job)

    def test_incident_not_retained_as_skill_prose(self):
        skill = normalized(".agents/skills/nabla-roadmap-loop/SKILL.md")
        for dated in ("28/11", "29/11", "22/11", "gpt-4.1 a ignoré",
                      "pg_isready", "root git", "stale stash", "06:17", "pkill -f"):
            self.assertNotIn(dated, skill)

    def test_no_silence_instruction_without_report(self):
        job = normalized("docs/agent-pass-job.message.md")
        self.assertIn("report --repo-root", job)
        self.assertNotIn("sans outil : réponds", job)
        self.assertNotIn("sans x :", job)

    def test_same_clone_path_and_model_routing(self):
        job = normalized("docs/agent-pass-job.message.md")
        for token in ("/home/coder/nabla-compose", "reasoning: true", "--thinking medium",
                      "drop_params", "gpt-5.3-codex", "gpt-6-astra", "gpt-4.1-code", "jamais de modèle claude"):
            self.assertIn(token, job)
        self.assertNotIn("sonnet", job)  # propriétaire, 23/12

    def test_gate_not_falsely_reported_by_narrative(self):
        script = normalized("scripts/agent-pass-triage.py")
        self.assertIn('"✅" if success else', script)
        self.assertIn('no_reply : {label}', script)
        self.assertIn('"not_run"', script)


if __name__ == "__main__":
    unittest.main()
