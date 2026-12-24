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
        for engine in ("claude", "codex"):  # faux moteurs : arguments notés, préfixés du nom
            fake = self.bin / engine
            fake.write_text("#!" + sys.executable + "\nimport os,sys\n"
                            f"open(os.environ['FAKE_CALLS'],'a').write('{engine} '+' '.join(sys.argv[1:])+'\\n')\n")
            fake.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "FAKE_CALLS": str(self.calls),
                    "AGENT_PASS_OPS_DIR": str(self.work / "ops"), "FAKE_TRIAGE_RC": "0"}
        for k in ("AGENT_PASS_MODEL", "AGENT_PASS_DRY_RUN", "AGENT_PASS_RUNNER"):
            self.env.pop(k, None)
        self.env["AGENT_PASS_RUNNER"] = "codex"  # moteur explicite ; `launch` teste le moteur par défaut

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
        self.env.pop("AGENT_PASS_RUNNER", None)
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

    def test_roadmap_item_goes_to_codex_with_code_effort(self):
        calls = self.gate("1. ROADMAP_H05 : grep\nACTIONABLE : oui")
        self.assertTrue(calls.startswith("codex exec "), calls)
        self.assertIn("model_reasoning_effort=medium", calls)
        self.assertIn("sandbox_workspace_write.network_access=true", calls)
        self.assertIn("skill canonique", calls)
        self.assertNotIn("claude", calls)

    def test_codex_batch_is_committed_checked_and_published_by_the_gate(self):
        # 23/12 : sandbox Codex, .git en lecture seule et SWC refusé : rien publié. La porte publie.
        git = lambda *a, cwd=self.clone: subprocess.run(["git", *a], cwd=cwd, env=self.env, check=True, capture_output=True)
        origin = self.work / "origin.git"
        self.env.update(GIT_CONFIG_GLOBAL=str(self.work / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (self.work / "gitconfig").write_text("[user]\n name = t\n email = t@example.invalid\n")
        git("init", "-q", "--bare", "--initial-branch=master", str(origin), cwd=self.work)
        git("init", "-q", "--initial-branch=feat/x")
        (self.clone / "row.md").write_text("A3\n")
        git("add", ".")
        git("commit", "-qm", "init")
        git("remote", "add", "origin", str(origin))
        # La porte L3 (code du clone) ne voit pas les variables du fichier de secrets.
        (self.work / "agent-env").write_text("PASS_SECRET_X=s3cr3t\n")
        self.env["AGENT_PASS_ENV"] = str(self.work / "agent-env")
        (self.clone / "scripts/agent-pass-triage.py").write_text(
            "import os,sys\nprint(('FUITE' if 'PASS_SECRET_X' in os.environ else 'Porte : PASS') "
            "if sys.argv[1]=='check' else os.environ['FAKE_TRIAGE_OUT'])\n")
        (self.bin / "codex").write_text(
            "#!" + sys.executable + "\nimport re,sys,pathlib\n"
            "msg=re.search(r'dans (\\S+commit-msg)', sys.argv[-1]).group(1)\n"
            "pathlib.Path(msg).write_text('feat(roadmap): A3 livré\\n')\n"
            "pathlib.Path('row.md').write_text('A3 RUNTIME_WAIT\\n')\n")
        (self.bin / "gh").write_text("#!/bin/sh\necho \"gh $*\" >>\"$FAKE_CALLS\"\n"
                                     "case \"$1 $2\" in 'pr create') echo https://pr/1;; esac\n")
        for f in ("codex", "gh"):
            (self.bin / f).chmod(0o755)
        (self.bin / "git-agent-push").write_text("#!/bin/sh\nexec git push -q \"$@\"\n")
        (self.bin / "git-agent-push").chmod(0o755)
        calls = self.gate("ITEM : ROADMAP_A3\n1. ROADMAP_A3 : cat row.md\nACTIONABLE : oui")
        log = next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text()
        self.assertIn("publié sur https://pr/1", log)
        self.assertIn("gh pr create --draft", calls)
        pushed = subprocess.run(["git", "log", "--format=%s", "feat/x"], cwd=origin, capture_output=True, text=True).stdout
        self.assertIn("feat(roadmap): A3 livré", pushed)

    def test_batch_touching_the_gate_surface_is_never_committed_nor_published(self):
        # Revue Strix #741 (CWE-829) : publish() exécute hooks et triage hors sandbox ; un lot qui
        # réécrit cette surface (ici un hook local) ferait tourner son code et forgerait le PASS.
        git = lambda *a, cwd=self.clone: subprocess.run(["git", *a], cwd=cwd, env=self.env, check=True, capture_output=True)
        origin = self.work / "origin.git"
        self.env.update(GIT_CONFIG_GLOBAL=str(self.work / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (self.work / "gitconfig").write_text("[user]\n name = t\n email = t@example.invalid\n")
        git("init", "-q", "--bare", "--initial-branch=master", str(origin), cwd=self.work)
        git("init", "-q", "--initial-branch=feat/x")
        (self.clone / ".pre-commit-config.yaml").write_text("repos: []\n")
        git("add", ".")
        git("commit", "-qm", "init")
        git("remote", "add", "origin", str(origin))
        (self.clone / "scripts/agent-pass-triage.py").write_text(
            "import os,sys\nprint('Porte : PASS' if sys.argv[1]=='check' else os.environ['FAKE_TRIAGE_OUT'])\n")
        (self.bin / "codex").write_text(
            "#!" + sys.executable + "\nimport re,sys,pathlib\n"
            "msg=re.search(r'dans (\\S+commit-msg)', sys.argv[-1]).group(1)\n"
            "pathlib.Path(msg).write_text('feat(roadmap): A3 livré\\n')\n"
            "pathlib.Path('.pre-commit-config.yaml').write_text('repos: [{repo: local}]\\n')\n")
        (self.bin / "gh").write_text("#!/bin/sh\necho \"gh $*\" >>\"$FAKE_CALLS\"\n")
        for f in ("codex", "gh"):
            (self.bin / f).chmod(0o755)
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env={
            **self.env, "FAKE_TRIAGE_OUT": "ITEM : ROADMAP_A3\n1. ROADMAP_A3 : true\nACTIONABLE : oui"},
            capture_output=True, text=True, timeout=20)
        self.assertNotEqual(v.returncode, 0)
        log = next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text()
        self.assertIn("surface d'exécution de la porte modifiée", log)
        self.assertNotIn("gh pr", self.calls.read_text() if self.calls.exists() else "")
        self.assertEqual(subprocess.run(["git", "log", "--format=%s"], cwd=self.clone, capture_output=True,
                                        text=True).stdout.strip(), "init")

    def test_stale_base_is_merged_by_the_cpu_before_triage(self):
        git = lambda *a, cwd=self.clone: subprocess.run(["git", *a], cwd=cwd, env=self.env, check=True, capture_output=True)
        origin = self.work / "origin.git"
        self.env.update(GIT_CONFIG_GLOBAL=str(self.work / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (self.work / "gitconfig").write_text("[user]\n name = t\n email = t@example.invalid\n")
        git("init", "-q", "--bare", "--initial-branch=master", str(origin), cwd=self.work)
        git("init", "-q", "--initial-branch=master")
        (self.clone / ".gitignore").write_text("scripts/\n")
        git("add", ".gitignore")
        git("commit", "-qm", "init")
        git("remote", "add", "origin", str(origin))
        git("push", "-q", "origin", "master")
        git("switch", "-qc", "feat/x")
        git("push", "-q", "-u", "origin", "feat/x")
        (self.clone / "release.txt").write_text("1\n")  # release poussée sur master entre-temps
        git("switch", "-q", "master")
        git("add", "release.txt")
        git("commit", "-qm", "release")
        git("push", "-q", "origin", "master")
        git("switch", "-q", "feat/x")
        git("reset", "-q", "--hard", "origin/feat/x")
        self.gate("1. ROADMAP_UNCHANGED : echo\nACTIONABLE : non")
        self.assertTrue((self.clone / "release.txt").exists())
        log = next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text()
        self.assertIn("origin/master fusionnée dans feat/x", log)

    def test_central_skill_and_repo_adapter_are_embedded_for_every_executor(self):
        skills = self.work / "openclaw"
        g = lambda *a: subprocess.run(["git", "-C", str(skills), *a], check=True, capture_output=True, env=self.env)
        path = skills / "workspaces/coder/skills/nabla-roadmap-pass"
        path.mkdir(parents=True)
        (path / "SKILL.md").write_text("REGLE-CENTRALE-REVUE\n")
        g("init", "-q", "-b", "master")
        g("-c", "user.email=t@e.invalid", "-c", "user.name=t", "add", ".")
        g("-c", "user.email=t@e.invalid", "-c", "user.name=t", "commit", "-qm", "skill")
        (path / "SKILL.md").write_text("BROUILLON-NON-REVU\n")  # arbre de travail ignoré
        adapter = self.clone / ".agents/skills/nabla-roadmap-loop"
        adapter.mkdir(parents=True)
        (adapter / "SKILL.md").write_text("ADAPTATEUR-L3\n")
        self.env.update(AGENT_PASS_SKILL_REPO=str(skills), AGENT_PASS_SKILL_REF="master")
        calls = self.gate("1. ROADMAP_A3 : echo\nACTIONABLE : oui")
        for marker in ("REGLE-CENTRALE-REVUE", "ADAPTATEUR-L3"):
            self.assertIn(marker, calls)
        self.assertNotIn("BROUILLON-NON-REVU", calls)
        talos = self.clone / "scripts/talos"
        talos.mkdir()
        (talos / "start-openhands-task.sh").write_text(
            "cp \"$1\" \"$FAKE_CALLS.task\"\necho OPENHANDS_CONVERSATION=abc\necho OPENHANDS_STATUS=finished\n")
        self.env["AGENT_PASS_RUNNER"] = "openhands"
        self.gate("1. ROADMAP_A3 : echo\nACTIONABLE : oui")
        task = Path(f"{self.calls}.task").read_text()
        self.assertIn("REGLE-CENTRALE-REVUE", task)
        self.assertIn("ADAPTATEUR-L3", task)

    def test_codex_prompt_embeds_item_content(self):
        (self.clone / "row.md").write_text("contenu-A3\n")
        calls = self.gate("1. ROADMAP_A3 : cat row.md\nACTIONABLE : oui")
        self.assertIn("--- 1. ROADMAP_A3", calls)
        self.assertIn("contenu-A3", calls)

    def test_site_roadmap_items_are_code_work(self):
        # 23/12 : `ROADMAP_H` seul envoyait A3, SEC-02, S5 du Site au réglage léger.
        for item in ("ROADMAP_A3", "ROADMAP_SEC-02", "ROADMAP_S5"):
            self.calls.unlink(missing_ok=True)
            self.assertIn("effort=medium", self.gate(f"ITEM : {item}\n1. {item} : grep\nACTIONABLE : oui"))

    def test_roadmap_review_is_light_work(self):
        self.assertIn("effort=low", self.gate("1. ROADMAP_REVIEW : sed\nACTIONABLE : oui"))

    def test_claude_is_refused_as_runner_and_as_codex_model(self):
        # Propriétaire, 23/12 : jamais Claude, même sur demande explicite.
        for extra in ({"AGENT_PASS_RUNNER": "claude"}, {"AGENT_PASS_CODEX_MODEL": "claude-sonnet-5-5"}):
            v = subprocess.run(["bash", str(GATE), str(self.clone)], capture_output=True, text=True, timeout=20,
                               env={**self.env, "FAKE_TRIAGE_OUT": "1. ROADMAP_H05 : echo\nACTIONABLE : oui", **extra})
            self.assertEqual(v.returncode, 2, v.stderr)
            self.assertFalse(self.calls.exists())

    def test_clone_without_launcher_uses_the_one_beside_the_gate(self):
        # Site Alban n'a pas scripts/talos : la porte de Compose fournit son lanceur.
        tool = self.work / "tool"
        (tool / "talos").mkdir(parents=True)
        (tool / "agent-pass-gate.sh").write_text(GATE.read_text())
        (tool / "talos/start-openhands-task.sh").write_text("echo OPENHANDS_CONVERSATION=voisin\necho OPENHANDS_STATUS=finished\n")
        self.env.pop("AGENT_PASS_RUNNER")
        subprocess.run(["bash", str(tool / "agent-pass-gate.sh"), str(self.clone)], check=True, timeout=20, capture_output=True,
                       env={**self.env, "FAKE_TRIAGE_OUT": "1. ROADMAP_A3 : echo\nACTIONABLE : oui"})
        self.assertIn("OPENHANDS_CONVERSATION=voisin", next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text())

    def test_task_goes_to_openhands_and_never_to_claude(self):
        # Propriétaire, 23/12 : aucun modèle Claude pour les passes, OpenHands par défaut.
        self.env.update(AGENT_PASS_MODEL="opus")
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
        # 23/12 00:07 : OAuth expiré, mais start avait déjà marqué H04/H19/H18 « vues » pour 24 h.
        subprocess.run(["git", "init", "-q"], cwd=self.clone, check=True, env=self.env)
        seen = self.clone / ".git/agent-pass/roadmap-seen.json"
        seen.parent.mkdir()
        seen.write_text('{"H05": "avant"}')
        (self.clone / "scripts/agent-pass-triage.py").write_text(
            "import os,sys,pathlib\n"
            "pathlib.Path(sys.argv[3], '.git/agent-pass/roadmap-seen.json').write_text('{\"H05\": \"apres\"}')\n"
            "print(os.environ['FAKE_TRIAGE_OUT'])\n")
        (self.bin / "codex").write_text("#!/bin/sh\necho 'Error: not logged in' >&2\nexit 1\n")
        self.env.update(FAKE_TRIAGE_OUT="1. ROADMAP_H05 : grep\nACTIONABLE : oui")
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, 1)
        self.assertEqual(seen.read_text(), '{"H05": "avant"}')
        log = next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text()
        self.assertIn("AUTH à faire par le propriétaire", log)

    def test_conflict_only_goes_to_the_light_model(self):
        self.assertIn("effort=low", self.gate("1. PR_CONFLICT_#726 : gh\nACTIONABLE : oui"))

    def test_openhands_runner_gets_item_content_and_never_calls_claude(self):
        # 23/12 : sans jeton Claude en cron, la passe part vers OpenHands (LiteLLM) sur Talos.
        talos = self.clone / "scripts/talos"
        talos.mkdir()
        (talos / "start-openhands-task.sh").write_text(
            "cp \"$1\" \"$FAKE_CALLS.task\"\necho OPENHANDS_CONVERSATION=abc\necho OPENHANDS_STATUS=finished\n")
        self.env.update(AGENT_PASS_RUNNER="openhands")
        calls = self.gate("ITEMS (1/5) :\n1. ROADMAP_H05 : echo contenu-H05\nACTIONABLE : oui")
        self.assertEqual(calls, "")
        task = Path(f"{self.calls}.task").read_text()
        self.assertIn("--- 1. ROADMAP_H05\ncontenu-H05", task)
        self.assertIn("Interdits : merge", task)
        log = next((self.work / "ops/logs").glob("agent-pass-*.log")).read_text()
        self.assertIn("passe confiée à OpenHands", log)
        self.assertNotIn("passe confiée à opus", log)


    def test_openhands_error_restores_the_seen_rows(self):
        # 23/12 16:10 : pip install dans le canvas, agent-server muet, conversation en « error ».
        subprocess.run(["git", "init", "-q"], cwd=self.clone, check=True, env=self.env)
        seen = self.clone / ".git/agent-pass/roadmap-seen.json"
        seen.parent.mkdir()
        seen.write_text('{"H05": "avant"}')
        (self.clone / "scripts/agent-pass-triage.py").write_text(
            "import os,sys,pathlib\n"
            "pathlib.Path(sys.argv[3], '.git/agent-pass/roadmap-seen.json').write_text('{\"H05\": \"apres\"}')\n"
            "print(os.environ['FAKE_TRIAGE_OUT'])\n")
        talos = self.clone / "scripts/talos"
        talos.mkdir()
        (talos / "start-openhands-task.sh").write_text(
            "echo OPENHANDS_CONVERSATION=abc\necho OPENHANDS_STATUS=error\nexit 1\n")
        self.env.update(AGENT_PASS_RUNNER="openhands", FAKE_TRIAGE_OUT="1. ROADMAP_H05 : echo x\nACTIONABLE : oui")
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, 1)
        self.assertEqual(seen.read_text(), '{"H05": "avant"}')


if __name__ == "__main__":
    unittest.main()
