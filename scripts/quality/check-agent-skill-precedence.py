#!/usr/bin/env python3
"""Fail-closed, read-only check of Nabla agent skill and architecture policy.

Read a small fixed set of tracked Markdown/Just files. Do not load secrets,
run shell commands, install skills or contact services.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
from pathlib import Path
import posixpath
import sys

ROOT = Path(__file__).resolve().parents[2]

# Path -> (exact policy heading or None, markers that must remain together).
# Check only the relevant section; a keyword elsewhere must not mask drift.
REQUIRED: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "AGENTS.md": (
        "## Required skill precedence for the Nabla homelab",
        (
            "docs/agent-skills-architecture.md",
            "Nabla project skills",
            "externally installed skills",
            "docker-compose-patterns",
            "kubernetes-specialist",
            "/mnt/cpool/<service>",
            "/mnt/cpool/secrets/runtime/<service>/",
            "Vaultwarden",
            "democratic-csi",
            "Do not run",
            "Ask the user before installing",
        ),
    ),
    "docs/agent-execution-modes.md": (
        None,
        ("FastAPI Cloud", "TrueNAS", "fastapi-sample.fastapicloud.dev/sickz",
         "NOT_RUN"),
    ),
    "docs/agent-skills-architecture.md": (
        None,
        (
            "## Instruction precedence inside this repository",
            "## Decisions: TrueNAS and Docker Compose",
            "## Decisions: Talos/Kubernetes target",
            "## Catalog ownership and site/API DTOs",
            "## Deferred external skills: explicit approval required",
            "docker-compose-patterns",
            "kubernetes-specialist",
            "democratic-csi",
            "Vaultwarden",
            "Do not duplicate the service catalog",
        ),
    ),
    ".agents/skills/docker-compose-orchestration/SKILL.md": (
        "## Precedence over external Docker Compose skills",
        (
            "AGENTS.md",
            "docker-compose-patterns",
            "TrueNAS-managed ZFS datasets",
            "/mnt/cpool/<service>/",
            "/mnt/cpool/secrets/runtime/<service>/",
            "Vaultwarden",
            "shared networks",
            "never treat",
        ),
    ),
    ".agents/skills/nabla-service-catalog/SKILL.md": (
        "## Backstage catalog authority with external skills",
        (
            "AGENTS.md",
            "Backstage",
            "entityRef",
            "catalogRevision",
            "democratic-csi",
            "unknown",
        ),
    ),
    ".agents/skills/homelab-secrets/SKILL.md": (
        None,
        ("Vaultwarden", "/mnt/cpool/secrets/runtime", ".env.compose"),
    ),
    ".agents/skills/local-first-quality/SKILL.md": (
        "## Skills externes : contrôle local avant installation",
        (
            "AGENTS.md",
            "docs/agent-skills-architecture.md",
            "accord explicite",
            "agent-skills-check",
        ),
    ),
    "docs/roadmap.md": (
        None,
        (
            # The current active plan is intentionally compact. Assert the
            # current operator-approved gate sequence without pinning superseded headings.
            # The unique H01-H21 backlog remains in roadmap-portfolio.md.
            "## Règles d'acceptation",
            "## Priorités exécutables — décision du 13 décembre",
            "## Maintenance et réconciliation",
            "roadmap-portfolio.md",
            "runbooks/2026-12-04-roadmap-loop-state.md",
            "CODED",
            "ACCEPTED",
            "NOT_VERIFIED",
            "entityRef",
            "catalogRevision",
        ),
    ),
    # The historical skill-policy decision moved verbatim with the roadmap
    # archive. Require both the current index and the original scoped policy.
    "docs/archive/roadmap-through-2026-10-24.md": (
        "## P0 — Agent skill precedence and Compose/FastAPI/Site convergence (2026-10-24)",
        (
            "Ask the user",
            "docker-compose-patterns",
            "kubernetes-specialist",
            "Talos",
            "democratic-csi",
            "entityRef",
            "catalogRevision",
        ),
    ),
    # Keep all supported agent entry files routed through the same policy.
    "CLAUDE.md": (None, ("AGENTS.md",)),
    ".claude/CLAUDE.md": (None, ("AGENTS.md",)),
    ".github/copilot-instructions.md": (None, ("AGENTS.md",)),
    "agent.md": (None, ("AGENTS.md", "docs/agent-execution-modes.md")),
    "scripts/agent-quality-gate.sh": (
        None,
        (
            "Nabla agent skill precedence is intact",
            "scripts/quality/check-agent-skill-precedence.py",
            "scripts/quality/check-site-catalog-convergence.py",
        ),
    ),
    "justfile": (
        None,
        ("agent-skills-check:", "check-agent-skill-precedence.py"),
    ),
}


def _section(source: str, heading: str | None) -> str:
    if heading is None:
        return source
    lines = source.splitlines()
    try:
        start = lines.index(heading)
    except ValueError:
        return ""
    for end in range(start + 1, len(lines)):
        if lines[end].startswith("## "):
            return "\n".join(lines[start:end])
    return "\n".join(lines[start:])


def audit(root: Path) -> list[str]:
    """Return bounded explanations; no mutation or third-party command calls."""
    issues: list[str] = []
    for relative, (heading, required) in REQUIRED.items():
        path = root / relative
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            issues.append(f"{relative}: missing or unreadable policy file")
            continue
        scoped = _section(content, heading)
        if heading and not scoped:
            issues.append(f"{relative}: missing section: {heading}")
            continue
        for marker in required:
            if marker not in scoped:
                issues.append(f"{relative}: missing policy marker: {marker}")
    issues.extend(_audit_opencode_wiring(root))
    return issues


def _opencode_duplicates_root_instruction(raw: str) -> bool:
    """Detect direct or glob-indirect reloads of OpenCode's root policy.

    Normalize harmless ./ and ../ segments; do not resolve links or read
    arbitrary paths. '**/' can match zero directories in glob syntax.
    """
    normalized = posixpath.normpath(raw.replace("\\", "/"))
    for candidate in ("AGENTS.md", "agent.md"):
        if normalized == candidate:
            return True
        if any(fnmatch.fnmatchcase(candidate, pattern)
               for pattern in (normalized, normalized.replace("**/", ""))):
            return True
    return False


def _audit_opencode_wiring(root: Path) -> list[str]:
    """Verify actual OpenCode loading paths, not merely text mentions."""
    issues: list[str] = []
    try:
        config = json.loads((root / "opencode.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        issues.append("opencode.json: missing or invalid JSON configuration")
    else:
        if not isinstance(config, dict):
            issues.append("opencode.json: expected an object")
        else:
            configured = config.get("instructions", [])
            if not isinstance(configured, list) or not all(
                isinstance(path, str) for path in configured
            ):
                issues.append("opencode.json: instructions must be a string array")
            elif any(
                _opencode_duplicates_root_instruction(path)
                for path in configured
            ):
                issues.append("opencode.json: duplicate canonical/build instructions")

    for relative, needs_adapter in (
        (".opencode/agents/build.md", True),
        (".opencode/agents/reviewer.md", False),
    ):
        try:
            content = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            issues.append(f"{relative}: missing or unreadable agent entry")
            continue
        if not content.startswith("---\n") or "\n---\n" not in content[4:]:
            issues.append(f"{relative}: missing agent frontmatter")
            continue
        body = content.split("\n---\n", 1)[1]
        if "AGENTS.md" not in body:
            issues.append(f"{relative}: missing canonical AGENTS.md reference")
        if needs_adapter and "agent.md" not in body:
            issues.append(f"{relative}: build must load compact agent.md")
        if not needs_adapter and "agent.md" in body:
            issues.append(f"{relative}: reviewer must not preload agent.md")

    try:
        adapter = (root / "agent.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        pass  # The REQUIRED file audit already reports this absence.
    else:
        if len(adapter.encode("utf-8")) > 2200:
            issues.append("agent.md: build adapter exceeds 2200-byte context budget")
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    issues = audit(args.root)
    if issues:
        for issue in issues:
            print("FAIL " + issue, file=sys.stderr)
        return 1
    print(f"PASS agent skill precedence: {len(REQUIRED)} policy sources")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
