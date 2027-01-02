from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(
    subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
)


def git(*args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=check,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def comparison_base() -> str:
    configured = os.environ.get("QUALITY_BASE_REF")
    if configured:
        return configured
    for candidate in ("origin/master", "master"):
        if subprocess.run(
            ["git", "rev-parse", "--verify", candidate],
            cwd=ROOT,
            capture_output=True,
            text=True,
        ).returncode == 0:
            return candidate
    return "HEAD"


def changed_paths() -> list[str]:
    paths: set[str] = set()
    base = comparison_base()
    # A cached base may exist without sharing history with the local HEAD.
    # Missing/divergent history is not a reason to try a network fetch here.
    if base and subprocess.run(
        ["git", "merge-base", base, "HEAD"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    ).returncode == 0:
        paths.update(
            path
            for path in git("diff", "--name-only", f"{base}...HEAD").splitlines()
            if path
        )

    for args in (
        ("diff", "--name-only"),
        ("diff", "--cached", "--name-only"),
        ("ls-files", "--others", "--exclude-standard"),
    ):
        paths.update(path for path in git(*args).splitlines() if path)

    return sorted(paths)


def suggested_skills(paths: list[str]) -> list[str]:
    skills: set[str] = set()
    # Skill authoring and its references are not themselves a runtime task.
    # Do not route a documentation edit into every domain named by its path.
    domain_paths = [
        path.lower() for path in paths
        if not path.startswith((".agents/skills/", ".claude/skills/", "skills/"))
    ]
    joined = "\n".join(domain_paths)

    if any(
        token in joined
        for token in ("config/secrets/", "scripts/secrets/", ".env", "env_file")
    ):
        skills.add("homelab-secrets")

    if any(
        path.startswith("apps/")
        and (
            path.endswith("/compose.yml")
            or "/compose." in path
            or "/docker-compose" in path
        )
        for path in domain_paths
    ):
        skills.update({"docker-compose-orchestration", "nabla-service-catalog"})

    if any(
        token in joined
        for token in (
            "catalog-info.yaml",
            "catalog/",
            "service-catalog",
            "catalog_v2",
            "catalog-v2",
        )
    ):
        skills.add("nabla-service-catalog")

    # pfSense is historical. Generic Suricata, HAProxy, Unbound, etc. may
    # run elsewhere; only explicit pfSense/Netgate evidence routes this skill.
    if any("pfsense" in path or "netgate" in path for path in domain_paths):
        skills.add("pfsense-api-debugging")

    if any(token in joined for token in ("kill-switch", "incident-response", "incident-snapshot")):
        skills.add("homelab-incident-response")

    if any(
        path.startswith("scripts/truenas/")
        or path.startswith("docs/truenas")
        for path in domain_paths
    ):
        skills.add("homelab-runtime-status")

    if any(
        path in {
            "justfile",
            "mise.toml",
            "AGENTS.md",
            "CLAUDE.md",
            ".claude/CLAUDE.md",
            "agent.md",
            "opencode.json",
            ".pre-commit-config.yaml",
            ".pre-commit-pre-push.yaml",
            "dagger.toml",
            "renovate.json",
            ".gitattributes",
        }
        or path.startswith("scripts/git/")
        or path.startswith("scripts/agent-")
        or path.startswith("scripts/quality/agent-")
        or path.startswith("tests/test_agent_")
        or path.startswith("docs/agent-")
        or path.startswith(".agents/skills/")
        or path.startswith((".claude/skills/", "skills/"))
        or path.startswith(".claude/rules/")
        or path.startswith(".github/workflows/")
        or path.startswith(".opencode/")
        for path in paths
    ):
        skills.add("local-first-quality")

    if any(
        path == "dagger.toml" or path.startswith(".dagger/")
        for path in paths
    ):
        skills.add("context7-docs")

    if any(path in {"docs/roadmap.md", "docs/roadmap-portfolio.md"} for path in paths):
        skills.add("nabla-roadmap-loop")

    # The first two are the initial read, not a hard cap on required skills.
    # Always preserve domain obligations; other candidates are conditional.
    order = (
        "homelab-incident-response", "homelab-secrets",
        "nabla-service-catalog", "docker-compose-orchestration",
        "pfsense-api-debugging", "local-first-quality",
        "nabla-roadmap-loop", "homelab-runtime-status", "context7-docs",
    )
    return [skill for skill in order if skill in skills]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bounded local repository context")
    parser.add_argument("--verbose", action="store_true",
                        help="show historical full path/status output")
    args = parser.parse_args(argv)

    branch = git("branch", "--show-current")
    head = git("rev-parse", "--verify", "HEAD", check=False) or "<unborn>"
    base = comparison_base()
    status = git("status", "--short")
    paths = changed_paths()
    skills = suggested_skills(paths)

    if not args.verbose:
        limit = int(os.environ.get("AGENT_CONTEXT_MAX_PATHS", "8"))
        if not 1 <= limit <= 100:
            raise ValueError("AGENT_CONTEXT_MAX_PATHS must be 1..100")
        limit = min(limit, 8)
        preview = paths[:limit]
        print(f"branch: {branch or '<detached>'}")
        print(f"head: {head}")
        print(f"base: {base} | changed: {len(paths)} | dirty: {bool(status)}")
        print("paths: " + (", ".join(preview) if preview else "none"))
        if len(paths) > limit:
            print(f"paths-remaining: {len(paths) - limit}")
        print("skills: " + (", ".join(skills[:2]) if skills else "none"))
        if len(skills) > 2:
            print("conditional skills (load when relevant/required): " + ", ".join(skills[2:]))
        print("remote-pr-state: NOT_CHECKED; verify exact PR HEAD")
        print("mode: capability-dependent; see docs/agent-execution-modes.md")
        print("next: scoped L1; local agent-loop/agent-fix/agent-pre-push; "
              "remote checkout L2/L3 and runtime NOT_RUN")
        return 0

    print(f"branch: {branch or '<detached>'}")
    print(f"head: {head}")
    print(f"comparison-base: {base}")
    print("remote-pr-state: NOT_CHECKED (verify the selected PR before editing)")
    print("default-branch-protected: " + ("NO" if branch == "master" else "YES"))
    max_paths = int(os.environ.get("AGENT_CONTEXT_MAX_PATHS", "25"))
    if max_paths < 1:
        raise ValueError("AGENT_CONTEXT_MAX_PATHS must be positive")
    print(f"changed-paths: {len(paths)}")
    for path in paths[:max_paths]:
        print(f"  - {path}")
    if len(paths) > max_paths:
        print(f"  ... {len(paths) - max_paths} more; use git diff --name-only")

    print("suggested-skills:")
    if skills:
        for skill in skills:
            print(f"  - {skill}")
    else:
        print("  - none inferred; inspect the task before loading a skill")

    print("working-tree:")
    if status:
        lines = status.splitlines()
        for line in lines[:max_paths]:
            print(f"  {line}")
        if len(lines) > max_paths:
            print(f"  ... {len(lines) - max_paths} more; use git status --short")
    else:
        print("  clean")

    print("next:")
    print("  1. verify the selected PR state, branch and remote HEAD")
    print("  2. read AGENTS.md and load only the suggested/relevant skills")
    print("  3. run the narrowest contract, then agent-loop")
    print("  4. run agent-fix once for branch-wide convergence")
    print("  5. commit, then run agent-pre-push once for the complete gate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
