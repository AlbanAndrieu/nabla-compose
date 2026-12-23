"""Tests hermétiques de scripts/agent-pass-gate.sh : le modèle n'est appelé qu'avec du travail."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GATE = Path(__file__).resolve().parents[1] / "scripts/agent-pass-gate.sh"


class GateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.clone = self.work / "nabla-compose"
        (self.clone / "scripts").mkdir(parents=True)
        self.bin = self.work / "bin"
        self.bin.mkdir()
        self.calls = self.work / "claude-calls.txt"
        # Faux triage : sortie et code fournis par l'environnement du test.
        (self.clone / "scripts/agent-pass-triage.py").write_text(
            "import os,sys\nprint(os.environ['FAKE_TRIAGE_OUT'] if sys.argv[1]=='start' else 'REPORT')\n"
            "sys.exit(int(os.environ.get('FAKE_TRIAGE_RC','0')) if sys.argv[1]=='start' else 0)\n")
        claude = self.bin / "claude"
        claude.write_text("#!" + sys.executable + "\nimport os,sys\n"
                          "open(os.environ['FAKE_CALLS'],'a').write(' '.join(sys.argv[1:])+'\\n')\n")
        claude.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "FAKE_CALLS": str(self.calls),
                    "AGENT_PASS_OPS_DIR": str(self.work / "ops"), "FAKE_TRIAGE_RC": "0"}
        for k in ("AGENT_PASS_MODEL", "AGENT_PASS_DRY_RUN"):
            self.env.pop(k, None)

    def gate(self, out, rc="0"):
        self.env.update(FAKE_TRIAGE_OUT=out, FAKE_TRIAGE_RC=rc)
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True,
                           text=True, timeout=20)
        self.assertEqual(v.returncode, 0, v.stderr)
        return self.calls.read_text() if self.calls.exists() else ""

    def launcher(self, body):
        talos = self.clone / "scripts/talos"
        talos.mkdir(exist_ok=True)
        (talos / "start-openhands-task.sh").write_text(body)

    def launch(self, out):
        self.launcher('cp "$1" "$FAKE_CALLS.task"\necho OPENHANDS_CONVERSATION=abc\necho OPENHANDS_STATUS=finished\n')
        gh = self.bin / "gh"
        gh.write_text("#!/bin/sh\necho https://example.invalid/pr/7\n")
        gh.chmod(0o755)
        self.gate(out)
        return next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text()

    def test_idle_pass_never_calls_the_model(self):
        self.assertEqual(self.gate("ITEMS (1/5) :\n1. ROADMAP_UNCHANGED : echo\nACTIONABLE : non"), "")
        logs = list((self.work / "ops/logs").glob("agent-pass-*.log"))
        self.assertIn("REPORT", logs[0].read_text())

    def test_unusable_triage_never_calls_the_model(self):
        self.assertEqual(self.gate("ITEM : ARBRE_NON_COMMITÉ", rc="2"), "")

    def test_task_goes_to_openhands_and_never_to_claude(self):
        # Propriétaire, 23/12 : aucun modèle Claude pour les passes, même si l'environnement en demande un.
        self.env.update(AGENT_PASS_RUNNER="claude", AGENT_PASS_MODEL="opus")
        log = self.launch("ITEMS (1/2) :\n1. TASK_demo-1-3 : echo contenu\nACTIONABLE : oui")
        self.assertFalse(self.calls.exists())
        task = Path(f"{self.calls}.task").read_text()
        for expected in ("--- 1. TASK_demo-1-3\ncontenu", "openhands/demo-1-3", "Interdits : merge",
                         "Décisions différées", "ne bloque jamais la livraison", "NOT_RUN"):
            self.assertIn(expected, task)
        self.assertIn("LIVRAISON=https://example.invalid/pr/7 branche=openhands/demo-1-3", log)

    def test_dry_run_writes_the_task_without_launching(self):
        self.env["AGENT_PASS_DRY_RUN"] = "1"
        log = self.launch("1. TASK_demo-1-3 : echo contenu\nACTIONABLE : oui")
        self.assertFalse(Path(f"{self.calls}.task").exists())
        self.assertIn("DRY_RUN", log)
        self.assertTrue(list((self.work / "ops/tmp").glob("openhands-*.txt")))

    def test_launcher_refuses_a_claude_profile_before_any_conversation(self):
        # Le profil d'agent actif « p » fait foi : son LLM peut différer de « coder », ou être un agent ACP.
        def agent(kind, ref):
            return json.dumps({"id": "p", "agent_kind": kind, "llm_profile_ref": ref})
        for active, model, code in ((agent("openhands", "autre"), "litellm_proxy/claude-sonnet-5-5", 4),
                                    (agent("acp", None), "litellm_proxy/gpt-4.1-code", 4),
                                    (agent("openhands", "../x"), "litellm_proxy/gpt-4.1-code", 4),
                                    (agent("openhands", "autre"), "litellm_proxy/gpt-4.1-code", 0)):
            posts = self.work / "posts"
            posts.unlink(missing_ok=True)
            (self.bin / "kubectl").write_text("#!/bin/sh\ncase \"$*\" in *jsonpath*) printf c2Vzc2lvbg==;; esac\n")
            (self.bin / "curl").write_text(f"""#!/bin/sh
case "$*" in
  *agent-profiles*) echo '{{"active_agent_profile_id": "p", "profiles": [{active}]}}';;
  *api/profiles/coder*) echo '{{"config": {{"model": "litellm_proxy/coder"}}}}';;
  *api/profiles/autre*) echo '{{"config": {{"model": "{model}"}}}}';;
  *POST*) cat >{posts}; echo '{{"id": "abc"}}';;
  *agent_final_response*) echo '{{"response": "AUCUNE_PR : fini"}}';;
  *conversations/abc*) echo '{{"execution_status": "finished", "stats": {{"usage_to_metrics": {{"a": {{"accumulated_cost": 0.4}}}}}}}}';;
esac
""")
            for name in ("kubectl", "curl"):
                (self.bin / name).chmod(0o755)
            task = self.work / "task.txt"
            task.write_text("x")
            v = subprocess.run(["bash", str(GATE.parent / "talos/start-openhands-task.sh"), str(task)],
                               env=self.env, capture_output=True, text=True, timeout=20)
            self.assertEqual(v.returncode, code, v.stderr)
            self.assertEqual(posts.exists(), code == 0)
        self.assertIn("OPENHANDS_COST_USD=0.4", v.stdout)

    def test_master_or_merged_branch_moves_to_a_pass_branch(self):
        # 23/12 : après fusion de la PR du clone, chaque passe s'arrêtait en PROTECTED_BRANCH.
        origin = self.work / "origin.git"
        git = lambda *a, cwd=self.clone: subprocess.run(["git", *a], cwd=cwd, env=self.env, check=True, capture_output=True)
        self.env.update(GIT_CONFIG_GLOBAL=str(self.work / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (self.work / "gitconfig").write_text("[user]\n name = t\n email = t@example.invalid\n")
        git("init", "-q", "--bare", "--initial-branch=master", str(origin), cwd=self.work)
        git("init", "-q", "--initial-branch=master")
        (self.clone / ".gitignore").write_text("scripts/\n")
        git("add", ".gitignore")
        git("commit", "-qm", "init")
        git("remote", "add", "origin", str(origin))
        git("push", "-q", "origin", "master")
        git("fetch", "-q", "origin")
        self.gate("1. ROADMAP_UNCHANGED : echo\nACTIONABLE : non")
        branch = subprocess.run(["git", "branch", "--show-current"], cwd=self.clone, capture_output=True, text=True).stdout
        self.assertRegex(branch, r"^feat/roadmap-pass-\d{8}$")

    def test_failed_model_call_restores_the_seen_rows(self):
        # 23/12 16:10 : agent-server muet, mais start avait déjà marqué les éléments « vus ».
        subprocess.run(["git", "init", "-q"], cwd=self.clone, check=True, env=self.env)
        seen = self.clone / ".git/agent-pass/roadmap-seen.json"
        seen.parent.mkdir()
        seen.write_text('{"H05": "avant"}')
        (self.clone / "scripts/agent-pass-triage.py").write_text(
            "import os,sys,pathlib\n"
            "pathlib.Path(sys.argv[3], '.git/agent-pass/roadmap-seen.json').write_text('{\"H05\": \"apres\"}')\n"
            "print(os.environ['FAKE_TRIAGE_OUT'])\n")
        self.launcher("echo OPENHANDS_CONVERSATION=abc\necho OPENHANDS_STATUS=error\nexit 1\n")
        self.env.update(FAKE_TRIAGE_OUT="1. ROADMAP_H05 : grep\nACTIONABLE : oui")
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, 1)
        self.assertEqual(seen.read_text(), '{"H05": "avant"}')
        log = next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text()
        self.assertIn("éléments remis à proposer", log)


if __name__ == "__main__":
    unittest.main()
