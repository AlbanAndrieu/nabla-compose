"""LiteLLM runtime keys from stdin: append missing, refuse silent rotation, never print values."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/truenas/add-litellm-runtime-keys.py"
spec = importlib.util.spec_from_file_location("add_litellm_runtime_keys", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

FREE = "sk-proj-FREE-SYNTHETIC-0123456789"
PLUS = "sk-proj-PLUS-SYNTHETIC-0123456789"


class AddLitellmRuntimeKeys(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = Path(self.temp.name) / ".env.secrets"
        self.env.write_text("LITELLM_MASTER_KEY=sk-MASTER-SYNTHETIC\nANTHROPIC_API_KEY=placeholder-value-0123456\n")
        self.env.chmod(0o600)

    def run_script(self, stdin, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main(list(argv), io.StringIO(stdin), self.env)
        return code, out.getvalue()

    def test_plan_then_apply_appends_missing_keys_with_backup(self):
        stdin = f"NABLA_FREE_OPENAI_API_KEY={FREE}\nNABLA_PLUS_OPENAI_API_KEY={PLUS}\n"
        code, out = self.run_script(stdin)
        self.assertEqual(code, 0)
        self.assertIn("plan_only", out)
        self.assertNotIn(FREE, self.env.read_text())
        code, out = self.run_script(stdin, "--apply")
        self.assertEqual(code, 0)
        text = self.env.read_text()
        self.assertTrue(text.startswith("LITELLM_MASTER_KEY=sk-MASTER-SYNTHETIC\n"))
        self.assertIn(f"NABLA_FREE_OPENAI_API_KEY={FREE}\n", text)
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        backups = list(self.env.parent.glob(".env.secrets.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)
        self.assertNotIn(FREE, out + self.run_script(stdin, "--apply")[1])
        self.assertIn("already_aligned", self.run_script(stdin, "--apply")[1])

    def test_different_existing_value_needs_explicit_replace(self):
        stdin = f"ANTHROPIC_API_KEY={PLUS}\n"
        code, out = self.run_script(stdin, "--apply")
        self.assertEqual((code, "differs_refused" in out), (2, True))
        self.assertIn("placeholder-value-0123456", self.env.read_text())
        code, _ = self.run_script(stdin, "--apply", "--replace", "ANTHROPIC_API_KEY")
        self.assertEqual(code, 0)
        self.assertEqual(self.env.read_text().count("ANTHROPIC_API_KEY="), 1)
        self.assertIn(f"ANTHROPIC_API_KEY={PLUS}\n", self.env.read_text())

    def test_remove_plans_then_drops_only_that_key_with_backup(self):
        code, out = self.run_script("", "--remove", "ANTHROPIC_API_KEY")
        self.assertEqual((code, "plan_only" in out), (0, True))
        self.assertIn("ANTHROPIC_API_KEY=", self.env.read_text())
        code, out = self.run_script("", "--remove", "ANTHROPIC_API_KEY", "--apply")
        self.assertEqual(code, 0)
        self.assertEqual(self.env.read_text(), "LITELLM_MASTER_KEY=sk-MASTER-SYNTHETIC\n")
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("placeholder-value-0123456", out)
        self.assertEqual(len(list(self.env.parent.glob(".env.secrets.bak-*"))), 1)
        self.assertIn("already_aligned", self.run_script("", "--remove", "ANTHROPIC_API_KEY", "--apply")[1])

    def test_unexpected_name_or_value_is_refused(self):
        for stdin in (f"LITELLM_MASTER_KEY={FREE}\n", "NABLA_FREE_OPENAI_API_KEY=has space\n", ""):
            code, out = self.run_script(stdin, "--apply")
            self.assertEqual(code, 2)
            self.assertIn("input=refused", out)
        self.assertNotIn("NABLA", self.env.read_text())


if __name__ == "__main__":
    unittest.main()
