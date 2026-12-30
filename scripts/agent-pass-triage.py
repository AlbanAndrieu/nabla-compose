#!/usr/bin/env python3
"""Deterministic, fail-closed agent triage (up to AGENT_PASS_MAX_ITEMS items); Python stdlib only.

Usage from clone: python3 scripts/agent-pass-triage.py start --repo-root "$PWD" --run-id "$RUN_ID"
Use the *same* command on EN_COURS; do not poll or kill it via an agent tool.
All cache and logs live under git-dir, never in the working tree.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import time

# Single authority for per-repository commands, priorities, and agent-readable sources.
PROJECTS = {
    "nabla-compose": {
        "gate": (("uv", "sync", "--frozen"), ("just", "offline")),
        "roadmaps": ("docs/roadmap-portfolio.md", "docs/roadmap.md"),
        "priorities": ("H17", "H05", "H13", "H10", "H16", "H04", "H19", "H18"),
    },
    "fastapi-sample": {
        "gate": (("uv", "sync", "--frozen"), ("just", "test-local-first")),
        "roadmaps": ("docs/engineering-roadmap.md",),
        "priorities": ("P0", "P1"),
    },
}
SOURCES = {
    "AGENTS.md": "all / mandatory",
    "CLAUDE.md": "Claude / adapter",
    ".claude/CLAUDE.md": "Claude / conditional",
    "agent.md": "OpenCode build / adapter",
    ".opencode/agents/build.md": "OpenCode build / gpt-4.1-mini",
    ".opencode/agents/reviewer.md": "OpenCode reviewer / conditional",
    "docs/agent-execution-playbook.md": "all / conditional",
    ".agents/skills/nabla-roadmap-loop/SKILL.md": "all / roadmap only",
    ".agents/skills/local-first-quality/SKILL.md": "all / CI only",
    "docs/agent-pass-rule-audit.md": "all / audit only",
    "docs/agent-pass-job.message.md": "gpt-4.1 / codex / Claude; scheduler installation conditional",
}
RED = {"failure", "timed_out", "startup_failure", "cancelled", "action_required"}
# 110 s par défaut (yieldMs 120000) ; un appel en arrière-plan peut attendre toute la porte.
MAX_WAIT = 1800.0
WAIT = min(MAX_WAIT, max(0.0, float(os.getenv("AGENT_PASS_WAIT", "110"))))
TIMEOUT = max(1.0, float(os.getenv("AGENT_PASS_GATE_TIMEOUT", "900")))
# Éléments traités par passe (16/12, propriétaire : 5 pour commencer) ; borné pour garder une passe revue.
MAX_ITEMS = max(1, min(10, int(os.getenv("AGENT_PASS_MAX_ITEMS", "5") or 5)))
# Une ligne de roadmap déjà proposée et inchangée n'a pas avancé : elle attend le propriétaire.
# `start` la saute pendant ce délai (17/12, passes à vide répétées), puis la repropose.
UNCHANGED_HOURS = max(0.0, float(os.getenv("AGENT_PASS_UNCHANGED_HOURS", "24") or 24))
# Réservations partagées entre sessions (23/12, travail en double sur #723) : une branche de PR
# ou une ligne de roadmap réservée par un autre agent est sautée tant que la réservation vit.
# Format commun avec le moteur pass-triage (nabla-openclaw) : PR réservée par le label GitHub
# `claim:<propriétaire>` (visible des devbox), ligne de roadmap par un fichier du dossier partagé.
CLAIMS = Path(os.getenv("AGENT_PASS_CLAIMS_DIR")
              or Path(os.getenv("PASS_TRIAGE_STATE") or Path.home() / ".pass-triage") / "claims")
CLAIM_HOURS = max(0.0, float(os.getenv("AGENT_PASS_CLAIM_HOURS") or os.getenv("PASS_TRIAGE_CLAIM_HOURS") or 6))
CLAIM_PREFIX = "claim:"
# Défaut : identifiant de la session Claude Code (stable entre les appels Bash d'une session).
OWNER = re.sub(r"[^A-Za-z0-9_.-]", "-", os.getenv("PASS_TRIAGE_OWNER") or os.getenv("AGENT_PASS_OWNER")
               or os.getenv("CLAUDE_CODE_HOST_SESSION_ID") or "")[:40]
# Seuls ces éléments demandent du travail au modèle ; le reste se rapporte sans lui.
IDLE_ITEMS = {"ROADMAP_UNCHANGED"}
# Passe sans runtime (posé par agent-pass-gate.sh) : une réparation au plus et une tâche, rien d'autre.
OFFLINE_PASS = os.getenv("AGENT_PASS_OFFLINE") == "1"
# Une ligne de roadmap attend surtout du runtime : reproposée 7 fois moins souvent qu'une tâche.
ROW_HOURS_FACTOR = 7
# Tâche codable sans TrueNAS, SSH, coffre ni propriétaire : marquée à la main dans tasks.md (23/12).
OFFLINE_TASK = re.compile(r"^- \[ \] (\d+(?:\.\d+)*) \[hors-ligne\] ", re.M)
ROW_CHARS = max(200, int(os.getenv("AGENT_PASS_ROW_CHARS", "1500") or 1500))
# Accès runtime (24/12, passes 27 à 34 vides) : une ligne parquée faute de SSH redevient faisable
# dès que la connexion maître TrueNAS s'ouvre ; son état entre dans l'empreinte de la ligne.
RUNTIME_PROBE = shlex.split(os.getenv("AGENT_PASS_RUNTIME_PROBE", "ssh -O check truenas"))
# Maintenance (24/12, porté du mode AMÉLIORATION du moteur commun) : quand toutes les lignes sont
# parquées, une passe par jour au plus refactorise, accélère ou stabilise le code chaud de master.
MAINTENANCE = "MAINTENANCE"
RENOVATE = "PR_RENOVATE"
MAINTENANCE_FOCUS = "refactoring, déduplication, robustesse, performance (gain mesuré ≥ 10 %)"


def command(argv: list[str], cwd: Path, timeout: float = 25) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, cwd=cwd, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, check=False)
        # Sortie complète : tronquer la tête casse le JSON de `gh pr list` (> 8 000 caractères).
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 124 if isinstance(exc, subprocess.TimeoutExpired) else 127, str(exc)


def git(root: Path, *args: str) -> str:
    rc, out = command(["git", *args], root)
    if rc:
        raise RuntimeError(f"git {' '.join(args)}: exit {rc}")
    return out.strip()


def gh(root: Path, *args: str) -> list[dict] | None:
    rc, out = command(["gh", *args], root)
    if rc:
        return None
    try:
        value = json.loads(out)
        return value if isinstance(value, list) else None
    except json.JSONDecodeError:
        return None


def atomic(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with tmp.open("w", encoding="utf-8") as fp:
        os.fchmod(fp.fileno(), 0o600)
        json.dump(data, fp, ensure_ascii=False)
    os.replace(tmp, path)


def read(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def metadata(root: Path) -> tuple[str, str, Path, str]:
    if not (root / "AGENTS.md").is_file():
        raise RuntimeError("AGENTS.md absent : dépôt non autorisé")
    repo = root.name
    if repo not in PROJECTS:
        raise RuntimeError(f"dépôt inconnu : {repo}")
    branch = git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    sha = git(root, "rev-parse", "HEAD")
    gitdir_text = git(root, "rev-parse", "--absolute-git-dir")
    gitdir = Path(gitdir_text)
    return repo, branch, gitdir / "agent-pass" / sha, sha


def dirty(root: Path) -> bool:
    return bool(git(root, "status", "--porcelain", "--untracked-files=normal"))


def gate_env() -> dict[str, str]:
    # A non-interactive agent/cron shell has not activated mise, so its shims dir
    # is off PATH and a bare `just` raises FileNotFoundError (a false GATE_FAIL on
    # a clean HEAD). Append the shims dir as a fallback, never shadowing a tool
    # already on PATH, so interactive and CI runs keep their own resolution.
    env = dict(os.environ)
    shims = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "mise" / "shims"
    if shims.is_dir():
        env["PATH"] = f"{env.get('PATH', '')}{os.pathsep}{shims}"
    return env


def gate_worker(root: Path, state: Path, repo: str, sha: str) -> None:
    logpath = state / "gate.log"
    result = {"sha": sha, "status": "NOT_RUN", "steps": [], "summary": ""}
    try:
        with logpath.open("w", encoding="utf-8") as log:
            os.fchmod(log.fileno(), 0o600)
            if git(root, "rev-parse", "HEAD") != sha or dirty(root):
                result["summary"] = "HEAD ou arbre modifié pendant le gate"
            else:
                for argv in PROJECTS[repo]["gate"]:
                    log.write("COMMAND " + " ".join(argv) + "\n")
                    log.flush()
                    try:
                        cp = subprocess.run(argv, cwd=root, env=gate_env(),
                                            stdout=log, stderr=subprocess.STDOUT,
                                            timeout=TIMEOUT, check=False)
                        rc = cp.returncode
                    except (OSError, subprocess.TimeoutExpired) as exc:
                        rc = 124 if isinstance(exc, subprocess.TimeoutExpired) else 127
                        log.write(f"ERROR {type(exc).__name__}\n")
                    result["steps"].append({"argv": list(argv), "exit": rc})
                    if rc:
                        result["status"] = "FAIL" if rc != 124 else "NOT_RUN"
                        result["summary"] = f"{' '.join(argv)} : exit={rc}"
                        break
                else:
                    if git(root, "rev-parse", "HEAD") == sha and not dirty(root):
                        result["status"] = "PASS"
                        result["summary"] = "offline gate completed on clean committed HEAD"
                    else:
                        result["summary"] = "HEAD ou arbre modifié pendant le gate"
                # A non-executing test set can never constitute a PASS.
                log.flush()
                if result["status"] == "PASS" and "files=0" in logpath.read_text(encoding="utf-8"):
                    rc, ahead = command(["git", "rev-list", "--count", "origin/master..HEAD"], root)
                    if rc == 0 and ahead.strip() == "0":
                        # Fresh pass branch = origin/master: nothing to gate, go to the roadmap.
                        result["status"] = "NO_CHANGES"
                        result["summary"] = "branche identique à origin/master : rien à valider"
                    else:
                        result["status"] = "NOT_RUN"
                        result["summary"] = "offline command did not exercise any files"
    except Exception as exc:  # Fail closed; do not leak raw tool errors.
        result["status"] = "NOT_RUN"
        result["summary"] = type(exc).__name__
    atomic(state / "result.json", result)


def alive(pid: object) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        status = Path(f"/proc/{pid}/stat")
        return not (status.is_file() and status.read_text().split()[2] == "Z")
    except OSError:
        # Process is gone or inaccessible; treat as not live and allow restart.
        return False


def resume(root: Path, state: Path, repo: str, sha: str) -> dict | None:
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    lockfile = state / "lock"
    with lockfile.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = read(state / "result.json")
        if result.get("sha") == sha:
            return result
        pid = read(state / "worker.json").get("pid", 0)
        if not alive(pid):
            proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                                     "_worker", "--repo-root", str(root), "--sha", sha],
                                    cwd=root, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    start_new_session=True)
            pid = proc.pid
            atomic(state / "worker.json", {"pid": pid, "sha": sha})
    until = time.monotonic() + WAIT
    while time.monotonic() < until:
        running = alive(pid)  # avant la lecture : un résultat écrit juste avant la fin est vu
        result = read(state / "result.json")
        if result.get("sha") == sha:
            return result
        if not running:
            return None  # worker tué sans résultat : ne pas attendre tout le délai
        time.sleep(min(0.15, max(0.0, until - time.monotonic())))
    return None


def pr_status(p: dict) -> str:
    if p.get("mergeable") in ("CONFLICTING", False):
        return "CONFLICT"
    # Une exécution annulée par une relance (concurrency cancel-in-progress) n'est pas
    # rouge : seule la plus récente de chaque contrôle compte ; un contrôle sans nom reste seul.
    latest: dict = {}
    for i, x in enumerate(p.get("statusCheckRollup") or []):
        key = (x.get("workflowName"), x.get("name") or x.get("context") or i)
        if str(x.get("startedAt") or "") >= str(latest.get(key, {}).get("startedAt") or ""):
            latest[key] = x
    for x in latest.values():
        if str(x.get("conclusion") or x.get("state") or "").lower() in RED:
            return "RED"
    if p.get("mergeStateStatus") == "BEHIND":
        return "BEHIND"
    return "OK"


def is_renovate(p: dict) -> bool:
    return str(p.get("headRefName", "")).startswith("renovate/")


def observe(root: Path) -> tuple[list[dict] | None, list[dict] | None]:
    prs = gh(root, "pr", "list", "--state", "open", "--limit", "50", "--json",
             "number,title,headRefName,baseRefName,mergeable,mergeStateStatus,statusCheckRollup,isDraft,url,labels,updatedAt")
    runs = gh(root, "run", "list", "--branch", "master", "--limit", "30",
              "--json", "workflowName,conclusion,databaseId,headSha,event")
    # Les runs « dynamic » (Dependabot Updates, CodeQL par défaut) sont gérés par
    # GitHub, sans workflow ni journal dans le dépôt : ils ne sont pas la CI master.
    if runs is not None:
        runs = [r for r in runs if r.get("event") != "dynamic"]
    return prs, runs


def source_text(root: Path, rel: str) -> str | None:
    """Texte d'une source de triage : origin/master, sauf si la branche l'a modifiée.

    24/12 : deux passes ont lu la roadmap d'une branche déjà fusionnée, en retard de 22 commits.
    """
    if from_master(root, rel):
        return command(["git", "show", f"origin/master:{rel}"], root)[1]
    path = root / rel
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None


def from_master(root: Path, rel: str) -> bool:
    rc, base = command(["git", "merge-base", "origin/master", "HEAD"], root)
    return (rc == 0 and command(["git", "diff", "--quiet", base.strip(), "--", rel], root)[0] == 0
            and command(["git", "cat-file", "-e", f"origin/master:{rel}"], root)[0] == 0)


def reader(root: Path, rel: str) -> str:
    """Commande qui affiche la même version que `source_text`."""
    return (f"git show {shlex.quote('origin/master:' + rel)}" if from_master(root, rel)
            else f"cat {shlex.quote(str(root / rel))}")


def runtime_access(root: Path) -> bool:
    return bool(RUNTIME_PROBE) and command(RUNTIME_PROBE, root, timeout=5)[0] == 0


def roadmap_rows(root: Path, repo: str) -> dict[str, str] | None:
    """Open (non-ACCEPTED) canonical rows by priority item; None if the source is missing."""
    text = source_text(root, PROJECTS[repo]["roadmaps"][0])
    if text is None:
        return None
    lines = text.splitlines()
    rows = {}
    for item in PROJECTS[repo]["priorities"]:
        matches = [line for line in lines if line.startswith(f"| {item} |")]  # canonical table
        if matches and not any("| ACCEPTED |" in line for line in matches):
            rows[item] = "\n".join(matches)
    return rows


def offline_tasks(root: Path) -> dict[str, tuple[str, str]]:
    """Open `[hors-ligne]` OpenSpec tasks, in openspec/README.md order: key -> (task line, tasks path)."""
    index = source_text(root, "openspec/README.md")
    if index is None:
        return {}
    out = {}
    for change in dict.fromkeys(re.findall(r"\(changes/([a-z0-9-]+)/tasks\.md\)", index)):
        rel = f"openspec/changes/{change}/tasks.md"
        text = source_text(root, rel)
        if text is None:
            continue
        for m in OFFLINE_TASK.finditer(text):
            line = text[m.start():].split("\n", 1)[0]
            out[f"{change}-{m[1].replace('.', '-')}"] = (line, rel)
    return out


def claim_file(repo: str, key: str) -> Path:
    return CLAIMS / f"{repo}--{safe_id(key.replace('/', '-'))}.json"


def label_owner(p: dict, now: float) -> str:
    """Propriétaire d'un label claim: récent posé par quelqu'un d'autre, sinon ''."""
    other = next((n for n in (lb.get("name", "") for lb in p.get("labels") or [])
                  if n.startswith(CLAIM_PREFIX) and not (OWNER and n == CLAIM_PREFIX + OWNER)), "")
    try:
        age = now - datetime.fromisoformat(str(p.get("updatedAt")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        age = 0
    return other.removeprefix(CLAIM_PREFIX) if other and age < CLAIM_HOURS * 3600 else ""


def taken(repo: str, now: float) -> dict[str, str]:
    """Live claims by other owners: key (branch or roadmap item) -> owner."""
    out = {}
    for f in CLAIMS.glob(f"{repo}--*.json") if CLAIMS.is_dir() else ():
        c = read(f)
        key, owner = str(c.get("key", "")), str(c.get("owner", "")) or "?"
        if key and now - float(c.get("at", 0) or 0) < CLAIM_HOURS * 3600 and not (OWNER and owner == OWNER):
            out[key] = owner
    return out


def candidates(root: Path, state: Path, repo: str, branch: str, gate: dict, prs: list[dict] | None,
               runs: list[dict] | None, unchanged: frozenset[str] = frozenset(),
               claimed: frozenset[str] = frozenset()):
    """Actions in priority order: fail-closed gate, open PRs, red master, reuse, roadmap.

    A blocking item (gate, observation, source) is yielded alone: nothing else is trustworthy.
    `unchanged` roadmap items are skipped; if nothing else is open, one ROADMAP_UNCHANGED remains.
    """
    if gate["status"] not in ("PASS", "NO_CHANGES"):
        yield "GATE_" + gate["status"], f"tail -n 80 {shlex.quote(str(state / 'gate.log'))}"
        return
    if prs is None or runs is None:
        yield "OBSERVATION_INCOMPLETE", "gh auth status"
        return
    prs = [p for p in prs if p.get("headRefName") not in claimed]
    ours = [p for p in prs if p.get("headRefName") == branch]
    ordered = ours + [p for p in prs if p not in ours]
    # Un simple retard sur master ne vaut pas un appel au modèle dans une passe hors ligne.
    for s in ("CONFLICT", "RED") if OFFLINE_PASS else ("CONFLICT", "RED", "BEHIND"):
        for p in ordered:
            if pr_status(p) == s and not is_renovate(p):
                n = p.get("number")
                yield f"PR_{s}_#{n}", f"gh pr view {int(n)} --json mergeable,headRefName,baseRefName,statusCheckRollup"
    latest = {}
    for r in runs:
        latest.setdefault(r.get("workflowName", "?"), r)
    for r in latest.values():
        if r.get("conclusion") in RED:
            yield "MASTER_CI_RED", f"gh run view {int(r.get('databaseId'))} --log-failed"
    # 28/12 : une centaine de PR Renovate, périmées à chaque fusion, prenaient les cinq places.
    # Un seul élément par jour pour toutes : les regrouper dans une PR, comme #907.
    bots = [p for p in prs if is_renovate(p) and pr_status(p) in ("CONFLICT", "RED")]
    if bots and RENOVATE not in unchanged and not OFFLINE_PASS:
        yield RENOVATE, ("gh pr list --state open --limit 200 --json number,title,headRefName --jq "
                         + shlex.quote('.[] | select(.headRefName | startswith("renovate/")) | "#\\(.number) \\(.title)"'))
    # An already open roadmap/agent PR is the continuation target, never a new micro-PR.
    reuse = [p for p in prs if p.get("headRefName") != branch and
             any(token in str(p.get("title", "")).lower() for token in
                 ("roadmap", "agent pass", "agent instruction"))]
    # Hors ligne, une branche par tâche ; et cette commande changerait la branche du clone de la porte.
    if reuse and not OFFLINE_PASS:
        p = reuse[0]
        name = p.get("headRefName", "")
        if name.startswith(("openclaw/", "feat/", "fix/", "docs/")):
            yield f"REUSE_PR_#{p.get('number')}", f"git fetch origin {shlex.quote(name)} && git switch {shlex.quote(name)}"
    # Une tâche déjà portée par une PR ouverte (branche openhands/<tâche>) attend sa revue : passer à la suivante.
    in_pr = {str(p.get("headRefName")) for p in prs}
    for key, (line, path) in offline_tasks(root).items():
        if key not in unchanged and key not in claimed and f"openhands/{key}" not in in_pr:
            number = line.split()[3]
            # Une seule tâche par passe : contexte court, une PR par tâche.
            yield f"TASK_{key}", f"{reader(root, path)} | grep -nF -- {shlex.quote(f'- [ ] {number} [hors-ligne]')}"
            if OFFLINE_PASS:
                return
            break
    roadmap = reader(root, PROJECTS[repo]["roadmaps"][0])
    rows = roadmap_rows(root, repo)
    if rows is None:
        yield "SOURCE_MISSING", "git status --short"
        return
    fresh = [item for item in rows if item not in unchanged and item not in claimed]
    for item in fresh:
        # Les cellules vont du plus récent au plus ancien et pèsent 4 à 10 ko (23/12) : la tête
        # suffit pour reprendre l'item ; la ligne entière se relit seulement si besoin.
        yield f"ROADMAP_{item}", (f"{roadmap} | grep -nF {shlex.quote('| '+item+' |')}"
                                  f" | cut -c1-{ROW_CHARS}")
    if rows and not fresh and MAINTENANCE not in unchanged:
        yield MAINTENANCE, (f"echo {shlex.quote('focus : ' + MAINTENANCE_FOCUS + ' ; fichiers les plus modifiés sur master en 7 jours :')}"
                            " && git log origin/master --since=7.days --name-only --format= -- scripts tests"
                            " | sort | uniq -c | sort -rn | head -5")
    if rows and not fresh:
        yield "ROADMAP_UNCHANGED", "echo " + shlex.quote("déjà proposées, inchangées récemment ; part faisable sans propriétaire à nommer : " + ", ".join(rows))
    elif not rows:
        yield "ROADMAP_REVIEW", f"{roadmap} | sed -n '1,60p'"


def select(root: Path, state: Path, repo: str, branch: str, gate: dict, prs: list[dict] | None,
           runs: list[dict] | None, limit: int = 1,
           unchanged: frozenset[str] = frozenset(),
           claimed: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    """The first `limit` distinct actions; a blocking item always stands alone."""
    found: dict[str, str] = {}
    for item, action in candidates(root, state, repo, branch, gate, prs, runs, unchanged, claimed):
        found.setdefault(item, action)
    chosen = list(found.items())[:limit]
    # Des PR en conflit ou en retard ne doivent pas occuper toutes les places : garder une livraison.
    task = next(((i, a) for i, a in found.items() if i.startswith("TASK_")), None)
    if task and limit > 1 and task not in chosen:
        chosen[-1] = task
    return chosen


def report(root: Path, state: Path, repo: str, branch: str, sha: str,
           run_id: str) -> str:
    result = read(state / "result.json")
    started = read(state / ("run-" + safe_id(run_id) + ".json")) if run_id else {}
    prs, runs = observe(root)
    incomplete = prs is None or runs is None
    latest = {}
    for r in runs or []:
        latest.setdefault(r.get("workflowName", "?"), r)
    red_ci = any(x.get("conclusion") in RED for x in latest.values())
    ci_verified = bool(latest) and all(x.get("conclusion") == "success" for x in latest.values())
    bad_pr = bool(prs and any(pr_status(x) != "OK" for x in prs))
    ours = [p for p in (prs or []) if p.get("headRefName") == branch]
    pr_verified = bool(ours) and any(
        any(x.get("conclusion") == "SUCCESS" for x in (p.get("statusCheckRollup") or []))
        for p in ours
    )
    branch_ok = branch not in {"master", "main"}
    clean = not dirty(root)
    same_sha = result.get("sha") == sha
    rc, changed = command(["git", "diff", "--name-only", "origin/master...HEAD"], root)
    code_changed = rc == 0 and any(p and not p.startswith(("docs/", ".github/"))
                                   and not p.endswith(".md") for p in changed.splitlines())
    success = (branch_ok and clean and same_sha and result.get("status") == "PASS"
               and not incomplete and ci_verified and pr_verified and not red_ci and not bad_pr and code_changed)
    # Silence is impossible without start and report in the same explicitly bound run.
    silence = (bool(run_id) and started.get("sha") == sha and not incomplete
               and not bad_pr and ci_verified and not red_ci and not code_changed and not prs
               and same_sha and result.get("status") == "PASS" and clean and branch_ok)
    icon = "✅" if success else "⚠️" if same_sha else "AUTOMATION_FAILED"
    label = "permis" if silence else "interdit"
    gate_status = result.get("status", "NOT_RUN") if same_sha else "NOT_RUN"
    return (f"ICONE : {icon}\nNO_REPLY : {label}\n"
            f"SHA : {sha}\nBranche : {branch}\nPorte : {gate_status} ({result.get('summary', 'non exécutée')})\n"
            f"CI master : {'INCONNU' if not ci_verified and not red_ci else 'ROUGE' if red_ci else 'VERT (derniers workflows)'}\n"
            f"PR : {'INCONNU' if prs is None else 'rouge/conflit' if bad_pr else f'{len(prs)} ouvertes'}\n"
            f"CODED : {'oui' if code_changed else 'non'} ; TESTED : {'oui' if gate_status == 'PASS' else 'NOT_RUN'}\n"
            "DEPLOYED : NOT_RUN ; ACCEPTED : NOT_RUN\n"
            "Compte rendu : <modifications effectives>, <test et SHA>, <blocage ou prochaine action>."
            )


def safe_id(x: str) -> str:
    return "".join(c for c in x if c.isalnum() or c in "-_")[:72]


def inventory(root: Path) -> str:
    tracked = git(root, "ls-files").splitlines()
    paths = sorted(set(SOURCES) | {p for p in tracked if p.endswith("/SKILL.md") or
                                    "/prompts/" in p or "template" in p.lower() or
                                    p.endswith(".message.md") or "/prompts/" in p.lower() or
                                    p.startswith((".claude/rules/", ".opencode/commands/",
                                                  ".github/PULL_REQUEST_TEMPLATE", ".github/ISSUE_TEMPLATE"))})
    lines = ["fichier | octets UTF-8 | exécutant / chargement", "--- | ---: | ---"]
    for name in paths:
        p = root / name
        if not p.is_file():
            continue
        family = SOURCES.get(name, "all / conditional; discover exact caller")
        if name.startswith(".claude/rules/"):
            family = "Claude / conditional rules"
        elif name.startswith(".opencode/commands/"):
            family = "OpenCode build / conditional command"
        lines.append(f"{name} | {p.stat().st_size} | {family}")
    lines.append("external:nabla-openclaw/policies/cron/roadmap-pass.message.md | NOT_RUN | scheduler OpenClaw (distinct repo)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "check", "report", "inventory", "claim", "release", "route", "_worker"))
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--lane", choices=("auto", "maintenance", "delivery"), default="auto")
    parser.add_argument("--sha", default="")
    parser.add_argument("--run-id", default="")
    parser.add_argument("--key", default="", help="claim/release : branche ou ligne (H05) ; défaut : branche courante")
    a = parser.parse_args(argv)
    root = a.repo_root.resolve()
    try:
        if os.environ.get("AGENT_PASS_ROUTING", "legacy") != "legacy" and a.action in ("start", "claim", "release"):
            print("PASS_ROUTING=NOT_RUN LEGACY_WRITER_REFUSED", file=sys.stderr)
            return 2
        if a.action == "route":
            return subprocess.call(
                ["bash", str(root / "scripts/agent-pass-routing.sh"), "plan", str(root), a.lane], cwd=root
            )
        repo, branch, state, sha = metadata(root)
        if a.action == "inventory":
            print(inventory(root))
            return 0
        if a.action in ("claim", "release") and a.key.isdigit():
            label = CLAIM_PREFIX + (OWNER or "agent")
            if a.action == "claim":
                rc, out = command(["gh", "pr", "view", a.key, "--json", "labels,updatedAt"], root)
                try:
                    pr = json.loads(out) if rc == 0 else None
                except ValueError:
                    pr = None
                if pr is None or (o := label_owner(pr, time.time())):
                    print(f"RÉSERVÉ : #{a.key} par {o}" if pr is not None else f"RÉSERVATION : NOT_RUN ; PR #{a.key} illisible")
                    return 3 if pr is not None else 2
                command(["gh", "label", "create", label, "--color", "BFD4F2", "--force",
                         "--description", "PR réservée par une session agent"], root)
            rc, out = command(["gh", "pr", "edit", a.key, "--add-label" if a.action == "claim" else "--remove-label", label], root)
            print(f"{'RÉSERVATION' if a.action == 'claim' else 'LIBÉRÉ'} : #{a.key} ({label})" if rc == 0
                  else f"RÉSERVATION : NOT_RUN ; {out.strip()[-200:]}")
            return 0 if rc == 0 else 2
        if a.action in ("claim", "release"):
            key = a.key or branch
            path, owner = claim_file(repo, key), OWNER or f"pid:{os.getppid()}"
            current = read(path)
            if current and current.get("owner") not in (owner, None) and time.time() - float(
                    current.get("at", 0) or 0) < CLAIM_HOURS * 3600:
                print(f"RÉSERVÉ : {key} par {current.get('owner')}")
                return 3
            if a.action == "claim":
                CLAIMS.mkdir(parents=True, mode=0o700, exist_ok=True)
                atomic(path, {"key": key, "owner": owner, "at": time.time()})
                print(f"RÉSERVATION : {key} ({owner}, {CLAIM_HOURS:g} h)")
            else:
                path.unlink(missing_ok=True)
                print(f"LIBÉRÉ : {key}")
            return 0
        if a.action == "_worker":
            if a.sha != sha:
                return 3
            state.mkdir(parents=True, mode=0o700, exist_ok=True)
            gate_worker(root, state, repo, sha)
            return 0
        if branch in {"master", "main"}:
            print("ITEM : PROTECTED_BRANCH\nCOMMAND : git switch -c feat/agent-triage-$(date +%Y%m%d)\nNO_REPLY : interdit")
            return 2
        if dirty(root):
            print("ITEM : ARBRE_NON_COMMITÉ\nCOMMAND : git status --short; review and commit; rerun same action\nNO_REPLY : interdit")
            return 2
        if a.action == "report":
            print(report(root, state, repo, branch, sha, a.run_id))
            return 0
        if a.run_id and a.action == "start":
            state.mkdir(parents=True, mode=0o700, exist_ok=True)
            atomic(state / ("run-" + safe_id(a.run_id) + ".json"), {"sha": sha})
        gate = resume(root, state, repo, sha)
        if gate is None:
            print("EN_COURS : relance exactement la même commande (yieldMs: 120000)")
            return 0
        prs, runs = observe(root)
        # Hors du dossier par SHA : l'historique des propositions survit aux commits.
        seen_path = state.parent / "roadmap-seen.json"
        seen, now = read(seen_path), time.time()
        access = f"\nruntime={runtime_access(root)}"
        rows = {k: hashlib.sha256((v + access).encode()).hexdigest() for k, v in (roadmap_rows(root, repo) or {}).items()}
        tasks = {k: hashlib.sha256(v[0].encode()).hexdigest() for k, v in offline_tasks(root).items()}
        hours = {**{k: UNCHANGED_HOURS * ROW_HOURS_FACTOR for k in rows}, **{k: UNCHANGED_HOURS for k in tasks},
                 MAINTENANCE: UNCHANGED_HOURS, RENOVATE: UNCHANGED_HOURS}
        rows.update(tasks)
        rows.update({MAINTENANCE: MAINTENANCE, RENOVATE: RENOVATE})
        # `check` relit les éléments de la passe en cours : seul `start` les saute.
        unchanged = frozenset(k for k, h in rows.items() if a.action == "start" and isinstance(seen.get(k), dict)
                              and seen[k].get("row") == h and now - float(seen[k].get("at", 0)) < hours[k] * 3600)
        others = taken(repo, now)
        others.update({str(p.get("headRefName")): o for p in prs or [] if (o := label_owner(p, now))})
        chosen = select(root, state, repo, branch, gate, prs, runs, MAX_ITEMS, unchanged, frozenset(others))
        if a.action == "start":
            proposed = {i.removeprefix("ROADMAP_").removeprefix("TASK_") for i, _ in chosen} & rows.keys()
            atomic(seen_path, {**{k: v for k, v in seen.items() if k in rows},
                               **{k: {"row": rows[k], "at": now} for k in proposed}})
        item, action = chosen[0]
        cmd = f"python3 {root / 'scripts/agent-pass-triage.py'} check --repo-root {root}"
        # ITEM/COMMAND restent le premier élément (compatibilité des appelants existants).
        queue = "".join(f"{n}. {i} : cd {shlex.quote(str(root))} && {c}\n"
                        for n, (i, c) in enumerate(chosen, 1))
        print(f"SHA : {sha}\nBranche : {branch}\nPorte : {gate['status']}\n"
              f"ITEM : {item}\nCOMMAND : cd {shlex.quote(str(root))} && {action}\n"
              f"ITEMS ({len(chosen)}/{MAX_ITEMS}) :\n{queue}"
              f"ACTIONABLE : {'non' if {i for i, _ in chosen} <= IDLE_ITEMS else 'oui'}\n"
              + (f"RÉSERVÉS : {', '.join(f'{k} ({o})' for k, o in sorted(others.items()))}\n" if others else "")
              + f"FOLLOW_UP : {cmd}\n"
              f"SOURCES : {', '.join(PROJECTS[repo]['roadmaps'])}")
        return 0
    except RuntimeError as exc:
        print(f"AUTOMATION_FAILED : {exc}\nNO_REPLY : interdit", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
