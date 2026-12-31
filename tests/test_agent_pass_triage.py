"""Hermetic agent-pass-triage regression tests; never touch GitHub or NAS."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/agent-pass-triage.py"


class TriageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.origin = self.work / "origin.git"
        self.clone = self.work / "nabla-compose"
        self.bin = self.work / "bin"
        self.bin.mkdir()
        self.counter = self.work / "count.txt"
        self.global_config = self.work / "empty.gitconfig"
        self.global_config.write_text("")
        self.env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}",
                    "GIT_CONFIG_GLOBAL": str(self.global_config), "GIT_CONFIG_NOSYSTEM": "1",
                    "AGENT_PASS_WAIT": "0.06", "AGENT_PASS_GATE_TIMEOUT": "7",
                    "FAKE_GH_PRS": "[]", "FAKE_GH_RUNS": "[]", "FAKE_COUNTER": str(self.counter),
                    "FAKE_UV_RC": "0", "FAKE_UV_SLEEP": "0", "FAKE_SSH_RC": "255",
                    "AGENT_PASS_CLAIMS_DIR": str(self.work / "claims"), "AGENT_PASS_OWNER": "session-a", "CLAUDE_CODE_HOST_SESSION_ID": ""}
        self.cmd(["git", "init", "--bare", "--initial-branch=master", str(self.origin)], self.work)
        self.cmd(["git", "clone", str(self.origin), str(self.clone)], self.work)
        self.cmd(["git", "config", "user.name", "Triage Test"], self.clone)
        self.cmd(["git", "config", "user.email", "triage@example.invalid"], self.clone)
        (self.clone / "scripts").mkdir()
        shutil.copyfile(SCRIPT, self.clone / "scripts/agent-pass-triage.py")
        (self.clone / "AGENTS.md").write_text("# authoritative\n")
        (self.clone / "docs").mkdir()
        (self.clone / "docs/roadmap.md").write_text("# roadmap\n")
        (self.clone / "docs/roadmap-portfolio.md").write_text("| H17 | P0 | TESTED | NOT_VERIFIED | proof |\n")
        self.cmd(["git", "add", "."], self.clone)
        self.cmd(["git", "commit", "-qm", "initial"], self.clone)
        self.cmd(["git", "push", "-q", "origin", "master"], self.clone)
        self.cmd(["git", "switch", "-qc", "feat/triage-work"], self.clone)
        self.fake("gh", "import json,os,sys\n"
             "print(os.environ['FAKE_GH_PRS'] if sys.argv[1:3]==['pr','list'] "
             "else os.environ['FAKE_GH_RUNS'])\n")
        self.fake("uv", "import os,sys,time,pathlib\n"
             "time.sleep(float(os.environ.get('FAKE_UV_SLEEP','0')))\n"
             "with open(os.environ['FAKE_COUNTER'],'a') as f: f.write('uv\\n')\n"
             "sys.exit(int(os.environ.get('FAKE_UV_RC','0')))\n")
        self.fake("ssh", "import os,sys\nsys.exit(int(os.environ['FAKE_SSH_RC']))\n")
        self.fake("just", "import os,sys\n"
             "with open(os.environ['FAKE_COUNTER'],'a') as f: f.write('just\\n')\n"
             "print('files=' + os.environ.get('FAKE_JUST_FILES', '4'))\n")

    def fake(self, name, body):
        p = self.bin / name
        p.write_text("#!" + sys.executable + "\n" + body)
        p.chmod(0o755)

    def cmd(self, cmd, cwd=None, timeout=15):
        return subprocess.run(cmd, cwd=cwd or self.clone, env=self.env,
                              capture_output=True, text=True, timeout=timeout, check=True).stdout

    def triage(self, action, run_id="run-1"):
        return subprocess.run([sys.executable, str(SCRIPT), action,
                               "--repo-root", str(self.clone), "--run-id", run_id],
                              cwd=self.work, env=self.env, capture_output=True,
                              text=True, timeout=5)

    def finished(self, action="start", run_id="run-1"):
        for _ in range(35):
            v = self.triage(action, run_id)
            if "EN_COURS" not in v.stdout:
                return v
            time.sleep(.04)
        self.fail("worker did not produce bounded result")
        return None

    def test_long_job_is_idempotent_and_same_command_resumes(self):
        self.env["FAKE_UV_SLEEP"] = ".6"
        first = self.triage("start")
        self.assertIn("EN_COURS", first.stdout)
        second = self.finished("start")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(second.stdout.count("ITEM :"), 1)
        self.assertIn("ITEM : ROADMAP_H17", second.stdout)
        self.assertEqual(self.counter.read_text().splitlines(), ["uv", "just"])
        self.assertIn("Porte : PASS", self.triage("check").stdout)
        self.assertEqual(self.counter.read_text().splitlines(), ["uv", "just"])

    def test_master_is_refused_even_when_ci_red(self):
        self.cmd(["git", "switch", "-q", "master"], self.clone)
        v = self.triage("start")
        self.assertEqual(v.returncode, 2)
        self.assertIn("PROTECTED_BRANCH", v.stdout)
        self.assertFalse(self.counter.exists())

    def test_red_gate_dominates_and_never_green_report(self):
        self.env["FAKE_UV_RC"] = "1"
        v = self.finished()
        self.assertIn("ITEM : GATE_FAIL", v.stdout)
        self.assertIn("Porte : FAIL", self.triage("report").stdout)
        self.assertNotIn("ICONE : ✅", self.triage("report").stdout)
        self.assertIn("NO_REPLY : interdit", self.triage("report").stdout)

    def test_gate_finds_just_via_mise_shims_when_off_path(self):
        # Non-interactive agent/cron shell: `just` is only a mise shim, off PATH.
        # Without the shims fallback the bare `just` raises FileNotFoundError and
        # the gate falsely FAILs on a clean HEAD.
        shims = self.work / "xdg" / "mise" / "shims"
        shims.mkdir(parents=True)
        shutil.move(str(self.bin / "just"), str(shims / "just"))
        # The ambient PATH may already expose a real `just` (mise shims, cargo,
        # /usr/local/bin); drop every entry that has one so the moved fake is
        # reachable only through the gate_env() shims fallback under test.
        # Préserver Git si son répertoire contient aussi just (cas devbox).
        git_executable = shutil.which("git", path=self.env["PATH"])
        self.assertIsNotNone(git_executable)
        (self.bin / "git").symlink_to(str(git_executable))
        self.env["PATH"] = os.pathsep.join(
            p for p in self.env["PATH"].split(os.pathsep)
            if p and not (Path(p) / "just").exists())
        self.assertIsNone(shutil.which("just", path=self.env["PATH"]))
        self.assertIsNotNone(shutil.which("git", path=self.env["PATH"]))
        self.env["XDG_DATA_HOME"] = str(self.work / "xdg")
        v = self.finished()
        self.assertIn("ITEM : ROADMAP_H17", v.stdout)
        self.assertIn("Porte : PASS", self.triage("check").stdout)
        self.assertEqual(self.counter.read_text().splitlines(), ["uv", "just"])

    def test_fresh_branch_without_diff_reaches_the_roadmap(self):
        # 11-12/12/2026: three scheduled passes looped on GATE_NOT_RUN because a
        # fresh branch equal to origin/master gives the offline gate no file.
        self.env["FAKE_JUST_FILES"] = "0"
        v = self.finished()
        self.assertIn("Porte : NO_CHANGES", v.stdout)
        self.assertIn("ITEM : ROADMAP_H17", v.stdout)
        self.assertIn("TESTED : NOT_RUN", self.triage("report").stdout)

    def test_commit_without_exercised_files_stays_not_run(self):
        self.env["FAKE_JUST_FILES"] = "0"
        (self.clone / "notes.txt").write_text("change\n")
        self.cmd(["git", "add", "notes.txt"], self.clone)
        self.cmd(["git", "commit", "-qm", "change"], self.clone)
        self.assertIn("ITEM : GATE_NOT_RUN", self.finished().stdout)

    def test_red_master_ci_is_item_not_a_proposal(self):
        self.env["FAKE_GH_RUNS"] = json.dumps([{"workflowName": "test", "conclusion": "failure", "databaseId": 123}])
        self.assertIn("ITEM : MASTER_CI_RED", self.finished().stdout)
        self.assertIn("gh run view 123 --log-failed", self.triage("start").stdout)
        self.assertIn("CI master : ROUGE", self.triage("report").stdout)
        self.assertIn("NO_REPLY : interdit", self.triage("report").stdout)

    def test_github_managed_dynamic_run_is_not_master_ci(self):
        # 16/12 : un run « Dependabot Updates » (event dynamic, sans journal) bloquait
        # chaque passe sur MASTER_CI_RED sans rien de corrigeable dans le dépôt.
        self.env["FAKE_GH_RUNS"] = json.dumps([
            {"workflowName": "Dependabot Updates", "conclusion": "failure", "databaseId": 7, "event": "dynamic"},
            {"workflowName": "test", "conclusion": "success", "databaseId": 8, "event": "push"}])
        self.assertNotIn("MASTER_CI_RED", self.finished().stdout)
        self.assertNotIn("CI master : ROUGE", self.triage("report").stdout)

    def test_pass_lists_up_to_five_items_in_priority_order(self):
        # 16/12, propriétaire : plusieurs éléments par passe, 5 pour commencer.
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 513, "headRefName": "feature", "baseRefName": "master", "mergeable": "CONFLICTING", "statusCheckRollup": []}])
        self.env["FAKE_GH_RUNS"] = json.dumps([{"workflowName": "test", "conclusion": "failure", "databaseId": 1}])
        out = self.finished().stdout
        self.assertIn("ITEM : PR_CONFLICT_#513", out)  # premier élément inchangé
        self.assertIn("1. PR_CONFLICT_#513", out)
        self.assertIn("2. MASTER_CI_RED", out)
        self.assertIn("3. ROADMAP_H17", out)
        self.assertRegex(out, r"ITEMS \(\d/5\)")
        self.env["AGENT_PASS_MAX_ITEMS"] = "1"
        out = self.triage("start").stdout
        self.assertIn("ITEMS (1/1)", out)
        self.assertNotIn("2. ", out)

    def test_red_renovate_prs_share_one_daily_item(self):
        # 28/12 : cent PR Renovate en retard sur master masquaient toute la roadmap.
        red = [{"name": "pre-commit", "conclusion": "FAILURE"}]
        self.env["FAKE_GH_PRS"] = json.dumps(
            [{"number": n, "headRefName": f"renovate/x{n}", "baseRefName": "master", "statusCheckRollup": red} for n in range(6)]
            + [{"number": 50, "headRefName": "feature", "baseRefName": "master", "statusCheckRollup": red}])
        out = self.finished().stdout
        self.assertIn("1. PR_RED_#50", out)
        self.assertEqual(out.count("PR_RENOVATE :"), 1)
        self.assertNotIn("PR_RED_#0", out)
        self.assertIn("ROADMAP_H17", out)
        self.assertNotIn("PR_RENOVATE", self.triage("start").stdout)  # une fois par jour
        self.assertIn("PR_RED_#50", self.triage("start").stdout)

    def offline_backlog(self):
        change = self.clone / "openspec/changes/demo"
        change.mkdir(parents=True)
        (self.clone / "openspec/README.md").write_text("| H05 | [demo](changes/demo/tasks.md) |\n")
        (change / "tasks.md").write_text(
            "- [x] 1.1 [hors-ligne] Faite\n- [ ] 1.2 Réception runtime\n"
            "- [ ] 1.3 [hors-ligne] Coder A\n- [ ] 1.4 [hors-ligne] Coder B\n")
        self.cmd(["git", "add", "."])
        self.cmd(["git", "commit", "-qm", "docs: tasks"])

    def test_offline_pass_gets_one_codable_task_despite_conflicts(self):
        # 23/12 : trois passes OpenHands sur des lignes de réception runtime, aucune PR.
        self.offline_backlog()
        self.env.update(AGENT_PASS_OFFLINE="1", AGENT_PASS_MAX_ITEMS="2")
        pr = lambda n, **k: {"number": n, "headRefName": f"b{n}", "baseRefName": "master", "statusCheckRollup": [], **k}
        self.env["FAKE_GH_PRS"] = json.dumps([pr(1, mergeable="CONFLICTING"), pr(2, mergeable="CONFLICTING"),
                                              pr(3, mergeStateStatus="BEHIND")])
        out = self.finished().stdout
        self.assertIn("1. PR_CONFLICT_#1", out)
        self.assertIn("2. TASK_demo-1-3", out)
        for absent in ("PR_CONFLICT_#2", "PR_BEHIND", "ROADMAP_", "demo-1-1", "demo-1-2", "demo-1-4"):
            self.assertNotIn(absent, out)
        command = next(x for x in out.splitlines() if x.startswith("2. ")).split(" : ", 1)[1]
        self.assertIn("Coder A", self.cmd(["bash", "-c", command]))

    def test_task_already_in_an_open_pr_gives_way_to_the_next(self):
        self.offline_backlog()
        self.env.update(AGENT_PASS_OFFLINE="1")
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 9, "headRefName": "openhands/demo-1-3", "baseRefName": "master",
                                               "statusCheckRollup": []},
                                              {"number": 10, "title": "roadmap", "headRefName": "feat/x", "statusCheckRollup": []}])
        out = self.finished().stdout
        self.assertIn("1. TASK_demo-1-4", out)
        self.assertNotIn("git switch", out)  # la porte exécute ces commandes : lecture seule
        self.assertNotIn("TASK_demo-1-4", self.triage("start").stdout)  # déjà proposée : pas de boucle payante

    def test_unchanged_roadmap_item_is_skipped_until_row_changes(self):
        # 17/12 : trois passes à vide sur les mêmes lignes en attente du propriétaire.
        self.assertIn("1. ROADMAP_H17", self.finished().stdout)
        out = self.triage("start").stdout
        self.assertIn("1. MAINTENANCE", out)
        self.assertIn("2. ROADMAP_UNCHANGED", out)
        self.assertNotIn("ROADMAP_H17", out)
        self.assertIn("ROADMAP_H17", self.triage("check").stdout)  # la passe en cours garde ses éléments
        (self.clone / "docs/roadmap-portfolio.md").write_text("| H17 | P0 | TESTED | NOT_VERIFIED | new proof |\n")
        self.cmd(["git", "commit", "-qam", "docs: H17"], self.clone)
        self.assertIn("1. ROADMAP_H17", self.finished().stdout)
        self.env["AGENT_PASS_UNCHANGED_HOURS"] = "0"
        self.assertIn("1. ROADMAP_H17", self.triage("start").stdout)

    def test_roadmap_item_command_reads_only_the_head_of_the_row(self):
        # 23/12 : cinq lignes de 4 à 10 ko relues à chaque passe.
        self.assertIn("| cut -c1-1500", self.finished().stdout)

    def test_idle_pass_is_not_actionable(self):
        # 23/12 : une passe sans travail ne doit pas réveiller le modèle.
        self.assertIn("ACTIONABLE : oui", self.finished().stdout)
        self.assertIn("ACTIONABLE : oui", self.triage("start").stdout)  # maintenance du jour
        self.assertIn("ACTIONABLE : non", self.triage("start").stdout)

    def test_maintenance_is_proposed_once_a_day_when_rows_are_parked(self):
        # 24/12 : passes 30 à 34 vides ; le moteur commun propose déjà une AMÉLIORATION.
        self.finished()
        out = self.triage("start").stdout
        self.assertIn("ITEM : MAINTENANCE", out)
        self.assertIn("git log origin/master --since=7.days", out)
        self.assertNotIn("MAINTENANCE", self.triage("start").stdout)
        self.env["AGENT_PASS_UNCHANGED_HOURS"] = "0"
        self.assertIn("ROADMAP_H17", self.triage("start").stdout)

    def test_parked_row_returns_when_runtime_access_opens(self):
        # 24/12 : H05 et H18 attendaient SSH ; la ligne inchangée restait masquée 7 jours.
        self.finished()
        self.triage("start")
        self.assertNotIn("ROADMAP_H17", self.triage("start").stdout)
        self.env["FAKE_SSH_RC"] = "0"
        self.assertIn("1. ROADMAP_H17", self.triage("start").stdout)

    def test_stale_branch_reads_the_roadmap_of_master(self):
        # 24/12 : deux passes sur une branche fusionnée, roadmap en retard de 22 commits.
        other = self.work / "other"
        self.cmd(["git", "clone", "-q", str(self.origin), str(other)], self.work)
        for key in ("user.name", "user.email"):
            self.cmd(["git", "config", key, "x@example.invalid"], other)
        (other / "docs/roadmap-portfolio.md").write_text("| H17 | P0 | ACCEPTED | ACCEPTED | done |\n| H18 | P1 | TESTED | NOT_VERIFIED | new |\n")
        self.cmd(["git", "commit", "-qam", "docs: H18"], other)
        self.cmd(["git", "push", "-q", "origin", "master"], other)
        self.cmd(["git", "fetch", "-q", "origin"])
        out = self.finished().stdout
        self.assertIn("1. ROADMAP_H18", out)
        self.assertNotIn("ROADMAP_H17", out)
        command = next(x for x in out.splitlines() if x.startswith("1. ")).split(" : ", 1)[1]
        self.assertIn("| new |", self.cmd(["bash", "-c", command]))
        (self.clone / "docs/roadmap-portfolio.md").write_text("| H19 | P1 | TESTED | NOT_VERIFIED | branch |\n")
        self.cmd(["git", "commit", "-qam", "docs: H19"])
        self.assertIn("1. ROADMAP_H19", self.finished().stdout)  # la branche a modifié la source : elle prime

    def test_pr_and_row_claimed_by_other_session_are_skipped(self):
        # 22/12 : #723 développée deux fois par deux sessions.
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 723, "headRefName": "feat/roadmap", "baseRefName": "master",
                                               "mergeable": "CONFLICTING", "statusCheckRollup": []}])
        self.env["AGENT_PASS_OWNER"] = "homelab"
        for key in ("feat/roadmap", "H17"):
            self.assertEqual(self.triage_key("claim", key).returncode, 0)
        self.env["AGENT_PASS_OWNER"] = "session-a"
        self.assertEqual(self.triage_key("claim", "H17").returncode, 3)  # pas de vol de réservation
        out = self.finished().stdout
        self.assertNotIn("PR_CONFLICT_#723", out)
        self.assertNotIn("ROADMAP_H17", out)
        self.assertIn("RÉSERVÉS : H17 (homelab), feat/roadmap (homelab)", out)
        self.assertIn("1. MAINTENANCE", out)  # lignes prises ailleurs : la maintenance reste à faire
        self.env["AGENT_PASS_OWNER"] = "homelab"  # le propriétaire de la réservation voit son travail
        self.assertIn("1. PR_CONFLICT_#723", self.triage("check").stdout)
        self.assertEqual(self.triage_key("release", "H17").returncode, 0)
        self.env["AGENT_PASS_OWNER"] = "session-a"
        self.assertIn("ROADMAP_H17", self.triage("check").stdout)
        self.env["AGENT_PASS_CLAIM_HOURS"] = "0"  # réservation expirée : l'élément revient
        self.assertIn("PR_CONFLICT_#723", self.triage("check").stdout)

    def test_pr_labelled_claim_by_other_owner_is_skipped(self):
        # Même format que pass-triage (devbox) : label GitHub claim:<propriétaire>.
        recent = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60))
        pr = {"number": 726, "headRefName": "fix/x", "baseRefName": "master", "mergeable": "CONFLICTING",
              "statusCheckRollup": [], "labels": [{"name": "claim:devbox-1"}], "updatedAt": recent}
        self.env["FAKE_GH_PRS"] = json.dumps([pr])
        out = self.finished().stdout
        self.assertNotIn("PR_CONFLICT_#726", out)
        self.assertIn("RÉSERVÉS : fix/x (devbox-1)", out)
        self.env["FAKE_GH_PRS"] = json.dumps([{**pr, "labels": [{"name": "claim:session-a"}]}])
        self.assertIn("PR_CONFLICT_#726", self.triage("check").stdout)  # sa propre réservation

    def triage_key(self, action, key):
        return subprocess.run([sys.executable, str(SCRIPT), action, "--repo-root", str(self.clone), "--key", key],
                              cwd=self.work, env=self.env, capture_output=True, text=True, timeout=5)

    def test_blocking_gate_item_stands_alone(self):
        self.env["FAKE_JUST_FILES"] = "0"
        (self.clone / "notes.txt").write_text("change\n")
        self.cmd(["git", "add", "notes.txt"], self.clone)
        self.cmd(["git", "commit", "-qm", "change"], self.clone)
        out = self.finished().stdout
        self.assertIn("ITEMS (1/5)", out)
        self.assertIn("1. GATE_NOT_RUN", out)

    def test_pr_conflict_outranks_red_master(self):
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 513, "headRefName": "feature", "baseRefName": "master", "mergeable": "CONFLICTING", "statusCheckRollup": []}])
        self.env["FAKE_GH_RUNS"] = json.dumps([{"workflowName": "test", "conclusion": "failure", "databaseId": 1}])
        self.assertIn("ITEM : PR_CONFLICT_#513", self.finished().stdout)

    def test_large_pr_list_json_is_parsed_not_truncated(self):
        # Régression du 11/12 : au-delà de 8 000 caractères, la sortie tronquée
        # rendait le JSON illisible et la passe tombait en OBSERVATION_INCOMPLETE.
        checks = [{"conclusion": "SUCCESS", "name": "check-" + "x" * 200}] * 40
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 567, "headRefName": "feature", "baseRefName": "master",
                                               "mergeable": "CONFLICTING", "statusCheckRollup": checks}])
        self.assertGreater(len(self.env["FAKE_GH_PRS"]), 8000)
        self.assertIn("ITEM : PR_CONFLICT_#567", self.finished().stdout)

    def test_superseded_cancelled_check_is_not_red(self):
        # Régression du 18/12 (#661) : concurrency cancel-in-progress annule l'ancienne
        # exécution ; seule la plus récente de chaque contrôle compte.
        checks = [{"workflowName": "Pre-commit", "name": "pre-commit", "status": "COMPLETED",
                   "conclusion": "CANCELLED", "startedAt": "2026-12-18T19:02:10Z"},
                  {"workflowName": "Pre-commit", "name": "pre-commit", "status": "IN_PROGRESS",
                   "conclusion": "", "startedAt": "2026-12-18T19:02:59Z"}]
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 661, "headRefName": "feature", "baseRefName": "master",
                                               "mergeable": "MERGEABLE", "statusCheckRollup": checks}])
        self.assertNotIn("PR_RED_#661", self.finished().stdout)

    def test_latest_cancelled_check_stays_red(self):
        checks = [{"workflowName": "Pre-commit", "name": "pre-commit", "conclusion": "SUCCESS",
                   "startedAt": "2026-12-18T19:02:10Z"},
                  {"workflowName": "Pre-commit", "name": "pre-commit", "conclusion": "CANCELLED",
                   "startedAt": "2026-12-18T19:02:59Z"}]
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 661, "headRefName": "feature", "baseRefName": "master",
                                               "mergeable": "MERGEABLE", "statusCheckRollup": checks}])
        self.assertIn("ITEM : PR_RED_#661", self.finished().stdout)

    def test_dirty_worktree_is_rejected_without_gate(self):
        (self.clone / "untracked.txt").write_text("unsafe")
        v = self.triage("start")
        self.assertEqual(v.returncode, 2)
        self.assertIn("ARBRE_NON_COMMITÉ", v.stdout)
        self.assertFalse(self.counter.exists())

    def test_cache_scoped_to_commit_sha(self):
        self.finished()
        (self.clone / "src.py").write_text("x = 1\n")
        self.cmd(["git", "add", "src.py"], self.clone)
        self.cmd(["git", "commit", "-qm", "feat: logic"], self.clone)
        self.finished(action="check")
        self.assertEqual(self.counter.read_text().splitlines(), ["uv", "just", "uv", "just"])

    def test_report_silence_only_after_same_run_start_and_no_pr(self):
        self.env["FAKE_GH_RUNS"] = json.dumps([{"workflowName": "CI", "conclusion": "success"}])
        self.finished(run_id="scheduled-123")
        self.assertIn("NO_REPLY : permis", self.triage("report", "scheduled-123").stdout)
        self.assertIn("NO_REPLY : interdit", self.triage("report", "other-run").stdout)

    def test_report_success_requires_code_commit_and_green_evidence(self):
        (self.clone / "fix.py").write_text("x = 1\n")
        self.cmd(["git", "add", "fix.py"], self.clone)
        self.cmd(["git", "commit", "-qm", "fix: test"], self.clone)
        self.finished(action="check")
        self.env["FAKE_GH_RUNS"] = json.dumps([{"workflowName": "CI", "conclusion": "success"}])
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 42, "headRefName": "feat/triage-work", "mergeable": "MERGEABLE", "statusCheckRollup": [{"conclusion": "SUCCESS"}]}])
        report = self.triage("report")
        self.assertIn("ICONE : ✅", report.stdout)
        self.env["FAKE_GH_PRS"] = json.dumps([{"number": 42, "headRefName": "feat/triage-work", "mergeable": "MERGEABLE", "statusCheckRollup": [{"conclusion": "FAILURE"}]}])
        self.assertNotIn("ICONE : ✅", self.triage("report").stdout)

    def test_inventory_lists_sizes_and_execution_family(self):
        v = self.triage("inventory")
        self.assertEqual(v.returncode, 0, v.stderr)
        self.assertIn("AGENTS.md |", v.stdout)
        self.assertIn("all / mandatory", v.stdout)
        self.assertIn("external:nabla-openclaw", v.stdout)


if __name__ == "__main__":
    unittest.main()
