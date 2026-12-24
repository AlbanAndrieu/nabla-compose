"""Rebase sans arrêt sur les artefacts générés, arrêt sur un vrai conflit, garde-fous de publication."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REBASE = ROOT / "scripts/git/rebase-onto-master.sh"
PUBLISH = ROOT / "scripts/agent-publish-pr.sh"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def repo(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    git(tmp_path, "init", "-q", "--bare", "-b", "master", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(work))
    for key, value in (("user.email", "t@example.invalid"), ("user.name", "t"), ("commit.gpgsign", "false")):
        git(work, "config", key, value)
    (work / ".gitattributes").write_text("catalog/generated/** merge=nabla-generated\n")
    (work / "catalog/generated").mkdir(parents=True)
    (work / "catalog/generated/entities.json").write_text("base\n")
    (work / "src.txt").write_text("base\n")
    git(work, "add", "-A")
    git(work, "commit", "-qm", "base")
    git(work, "push", "-q", "origin", "master")
    git(work, "switch", "-qc", "feat/x")
    return work


def commit(work, path, text, msg):
    (work / path).write_text(text)
    git(work, "commit", "-qam", msg)


def run(script, work, **env):
    import os

    return subprocess.run(["bash", str(script)], cwd=work, capture_output=True, text=True, env={**os.environ, **env})


def test_generated_conflict_is_regenerated_not_stopped(tmp_path):
    work = repo(tmp_path)
    commit(work, "catalog/generated/entities.json", "branch\n", "feat")
    git(work, "switch", "-q", "master")
    commit(work, "catalog/generated/entities.json", "master\n", "upstream")
    git(work, "push", "-q", "origin", "master")
    git(work, "switch", "-q", "feat/x")
    result = run(REBASE, work, REGEN_CMD="echo regenerated > catalog/generated/entities.json")
    assert result.returncode == 0, result.stderr
    assert (work / "catalog/generated/entities.json").read_text() == "regenerated\n"
    assert git(work, "status", "--porcelain") == ""
    assert git(work, "merge-base", "--is-ancestor", "origin/master", "HEAD") == ""
    assert git(work, "rev-parse", "backup/feat/x")


def test_real_conflict_stops_with_code_1(tmp_path):
    work = repo(tmp_path)
    commit(work, "src.txt", "branch\n", "feat")
    git(work, "switch", "-q", "master")
    commit(work, "src.txt", "master\n", "upstream")
    git(work, "push", "-q", "origin", "master")
    git(work, "switch", "-q", "feat/x")
    result = run(REBASE, work, REGEN_CMD="true")
    assert result.returncode == 1 and "src.txt" in result.stderr
    git(work, "rebase", "--abort")


def test_scripts_refuse_master_and_dirty_tree(tmp_path):
    work = repo(tmp_path)
    (work / "src.txt").write_text("dirty\n")
    assert run(REBASE, work).returncode == 2
    git(work, "checkout", "-q", "--", "src.txt")
    git(work, "switch", "-q", "master")
    for script in (REBASE, PUBLISH):
        result = run(script, work)
        assert result.returncode == 2 and "refus" in result.stderr, script
