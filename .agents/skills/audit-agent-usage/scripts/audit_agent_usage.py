#!/usr/bin/env python3
"""Audit the AI coding agents installed on this machine for token waste.

Read-only, stdlib only, agent-agnostic. Prints a JSON report (default) or a
Markdown table (--format md). Every finding carries a severity, an estimated
saving and the fix, so the calling agent only ranks and explains.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tomllib
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

HOME = Path.home()
CHARS_PER_TOKEN = 4


# Thresholds: references/thresholds.md explains each one and its source.
INSTRUCTION_FILE_WARN_TOKENS = 1_500
INSTRUCTION_FILE_ERROR_TOKENS = 3_000
# Skill limits: Agent Skills spec (description ≤ 1,024 chars) and an always-on budget for skill metadata.
ALWAYS_ON_BUDGET_TOKENS = 15_000
SKILL_DESCRIPTION_WARN_CHARS = 500
SKILL_DESCRIPTION_ERROR_CHARS = 1_024
SKILL_DESCRIPTIONS_TOTAL_WARN_CHARS = 8_000  # Claude Code: 1 % of a 200k window ≈ 2,000 tokens
SKILL_BODY_WARN_LINES = 200
SKILL_BODY_ERROR_LINES = 500
MCP_SERVERS_WARN = 5
CACHE_HIT_RATIO_WARN = 0.80
BASELINE_CONTEXT_WARN_TOKENS = 40_000
CACHE_REWRITE_SHARE_WARN = 0.25
TOOL_RESULT_WARN_CHARS = 20_000
REPEATED_READ_WARN = 3
AUTO_COMPACT_WINDOW_WARN = 400_000
SESSIONS_DEFAULT_LIMIT = 50
CODEX_DOC_MAX_BYTES = 32_768
TOOL_LOOP_THRESHOLD = 5
REWORK_STREAK_WARN = 5
REWORK_PROMPT_MAX_CHARS = 80
OUTLIER_MIN_SESSIONS = 5
OUTLIER_MAD_FACTOR = 3
OUTLIER_MEDIAN_FACTOR = 3
IO_RATIO_WARN = 1_000
USAGE_MIN_SESSIONS = 20
GROUP_ABOVE = 3
GEMINI_COMPRESSION_WARN = 0.8
AGNIX_TIMEOUT_SECONDS = 120
PATH_REFERENCE = re.compile(r"`([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]{1,8})`")
# Harness checks: references/thresholds.md gives each source.
BACKGROUND_CALL_SETTINGS = ("promptSuggestionEnabled", "awaySummaryEnabled")
TOOL_HOOK_EVENTS = ("PreToolUse", "PostToolUse")
STOP_HOOK_EVENTS = ("Stop", "SubagentStop")
ONCE_PER_SESSION_HOOK_EVENTS = ("SessionStart", "SessionEnd")
HOOK_AVG_WARN_MS = 1_000
HOOK_MIN_RUNS = 10
HEAVY_HOOK_COMMAND = re.compile(r"\b(just|make|npm|pnpm|yarn|npx|dotnet|pytest|lefthook|pre-commit|cargo|gradle|mvn|"
                                r"tsc|eslint|terraform)\b|\bgo (test|build|vet)\b")
CHEAP_HOOK_GUARD = re.compile(r"git diff (--cached )?--quiet|git status --porcelain")
DENY_RULES_WARN = 20
REFUSED_PROMPT_WARN = 3
REFUSAL_SOURCES = {
    "hook": re.compile(r"^\w+(:\S+)? hook error:|blocked by hook", re.IGNORECASE),
    "auto mode": re.compile(r"denied by the Claude Code auto mode"),
    "permission rule": re.compile(r"^Permission to use \S+.* has been denied"),
}
READ_TOO_LARGE = re.compile(r"MaxFileReadTokenExceededError|FileTooLargeError|exceeds maximum allowed (tokens|size)")
READ_RESULT_AVG_WARN_CHARS = 20_000
SUBAGENT_SHARE_WARN = 0.15
QUALITY_RISK = {"effort": "medium", "codex-effort": "medium", "model": "low", "auto-compact": "low",
                "unused-skill": "low", "unused-mcp": "low", "rework": "low", "io-ratio": "low",
                "background-calls": "low", "subagent-model": "low"}

MCP_CLI_EQUIVALENTS = {
    "github": "gh", "gitlab": "glab", "azure": "az", "datadog": "pup",
    "playwright": "playwright", "snowflake": "snow", "sonar": "sonar",
    "langfuse": "langfuse", "kubernetes": "kubectl", "aws": "aws",
    "gcloud": "gcloud", "postgres": "psql", "jira": "jira", "linear": "linear",
}

INSTRUCTION_FILE_NAMES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "WARP.md", ".cursorrules")


@dataclass
class Finding:
    check: str
    agent: str
    severity: str  # error | warn | info
    subject: str
    measured: str
    threshold: str
    fix: str
    saving: str = "low"  # high | medium | low: tokens saved per session, estimated
    quality_risk: str = "none"  # none | low | medium: risk that the fix lowers answer quality


@dataclass
class Report:
    agents: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    sessions: dict = field(default_factory=dict)

    def add(self, **kwargs) -> None:
        kwargs.setdefault("quality_risk", QUALITY_RISK.get(kwargs["check"], "none"))
        self.findings.append(Finding(**kwargs))


def tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def read_json(path: Path) -> dict:
    try:
        return json.loads(read_text(path)) or {}
    except (json.JSONDecodeError, ValueError):
        return {}


def read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(read_text(path))
    except (tomllib.TOMLDecodeError, ValueError):
        return {}


def strip_jsonc(text: str) -> str:
    return re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)


def read_jsonc(path: Path) -> dict:
    try:
        data = json.loads(strip_jsonc(read_text(path)) or "{}")
    except (json.JSONDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# ---------- inventory ----------

def detect_agents(home: Path) -> dict:
    app_support = home / "Library" / "Application Support"
    candidates = {
        "claude-code": [home / ".claude"],
        "claude-desktop": [app_support / "Claude", home / ".config" / "Claude"],
        "codex": [home / ".codex"],
        "gemini-cli": [home / ".gemini"],
        "antigravity": [app_support / "Antigravity", home / ".antigravity", home / ".gemini" / "antigravity",
                        home / ".gemini" / "antigravity-cli", home / ".gemini" / "antigravity-ide",
                        home / ".gemini" / "config" / "mcp_config.json"],
        "cursor": [home / ".cursor", app_support / "Cursor"],
        "warp": [home / ".warp", home / ".warp_cli", app_support / "dev.warp.Warp-Stable"],
        "vscode-copilot": [app_support / "Code", home / ".config" / "Code"],
        "windsurf": [home / ".codeium" / "windsurf"],
        "opencode": [home / ".config" / "opencode", home / ".local" / "share" / "opencode"],
    }
    found = {}
    for agent, paths in candidates.items():
        present = [str(p) for p in paths if p.exists()]
        if present:
            found[agent] = present
    for cli in ("claude", "codex", "gemini", "cursor-agent", "opencode"):
        if shutil.which(cli):
            found.setdefault({"claude": "claude-code", "gemini": "gemini-cli",
                              "cursor-agent": "cursor"}.get(cli, cli), []).append(f"cli:{cli}")
    return found


# ---------- brevity setting ----------

CONCISE_STYLES = {"concise", "brief", "short"}
CONCISE_FIX = 'set "outputStyle": "Concise" (Claude Code /config → Output style, or the desktop app Code settings)'


def report_output_style(report: Report, source: str, style) -> None:
    if style and str(style).lower() in CONCISE_STYLES:
        report.add(check="brevity", agent="claude-code", severity="info", subject=source,
                   measured=str(style), threshold="Concise", fix="none", saving="low")
        return
    report.add(check="brevity", agent="claude-code", severity="warn", subject=source,
               measured=str(style or "default"), threshold="Concise", fix=CONCISE_FIX, saving="medium")


def project_output_style(root: Path):
    """Claude Code precedence: settings.local.json, then settings.json; unset means the user setting applies."""
    for name in ("settings.local.json", "settings.json"):
        path = root / ".claude" / name
        style = read_json(path).get("outputStyle")
        if style:
            return path, style
    return None, None


def claude_projects(roots: list[Path] | None) -> list[Path]:
    """Each root and first-level folder holding a .claude folder: the projects a session can open."""
    return sorted({d.parent for root in roots or [] for d in [root / ".claude", *root.glob("*/.claude")] if d.is_dir()})


def check_brevity(report: Report, home: Path, roots: list[Path] | None = None) -> None:
    agents = report.agents
    if "claude-code" in agents:
        report_output_style(report, str(home / ".claude" / "settings.json"),
                            read_json(home / ".claude" / "settings.json").get("outputStyle"))
        for project in claude_projects(roots):
            path, style = project_output_style(project)
            if path:
                report_output_style(report, str(path), style)
    if "codex" in agents:
        config = read_toml(home / ".codex" / "config.toml")
        verbosity = config.get("model_verbosity")
        severity = "info" if verbosity == "low" else "warn"
        report.add(check="brevity", agent="codex", severity=severity, subject="~/.codex/config.toml model_verbosity",
                   measured=str(verbosity or "default (medium)"), threshold="low",
                   fix='model_verbosity = "low"' if severity == "warn" else "none", saving="medium")
    if "codex" in agents:
        limit = read_toml(home / ".codex" / "config.toml").get("model_auto_compact_token_limit")
        if isinstance(limit, int) and limit > AUTO_COMPACT_WINDOW_WARN:
            report.add(check="auto-compact", agent="codex", severity="warn", subject="model_auto_compact_token_limit",
                       measured=f"{limit:,} tokens", threshold=f"≤ {AUTO_COMPACT_WINDOW_WARN:,}",
                       fix="lower it: every turn re-reads the whole context until compaction", saving="high")
        effort = read_toml(home / ".codex" / "config.toml").get("model_reasoning_effort")
        if str(effort).lower() in {"high", "xhigh"}:
            report.add(check="codex-effort", agent="codex", severity="info", subject="model_reasoning_effort",
                       measured=str(effort), threshold="medium by default, raise per task",
                       fix='model_reasoning_effort = "medium"; raise it per session for hard tasks', saving="medium")
    if "gemini-cli" in agents:
        threshold = (read_json(home / ".gemini" / "settings.json").get("model") or {}).get("compressionThreshold", 0.5)
        late = isinstance(threshold, (int, float)) and threshold > GEMINI_COMPRESSION_WARN
        report.add(check="gemini-compression", agent="gemini-cli", severity="warn" if late else "info",
                   subject="model.compressionThreshold", measured=str(threshold),
                   threshold=f"≤ {GEMINI_COMPRESSION_WARN} (default 0.5)",
                   fix="lower it: a late compression re-reads a near-full window every turn" if late else "none",
                   saving="high" if late else "low")
    if "gemini-cli" in agents:
        names = (read_json(home / ".gemini" / "settings.json").get("context") or {}).get("fileName")
        if isinstance(names, list) and len(names) > 1:
            report.add(check="gemini-context-files", agent="gemini-cli", severity="warn", subject="context.fileName",
                       measured=", ".join(names), threshold="one name (AGENTS.md)",
                       fix="keep only AGENTS.md: two names load both files where both exist", saving="medium")
    for agent in ("gemini-cli", "antigravity", "cursor", "warp", "vscode-copilot", "windsurf"):
        if agent in agents:
            report.add(check="brevity", agent=agent, severity="info", subject="no native short-answer setting",
                       measured="n/a", threshold="one brevity line in the global rules file",
                       fix="add a one-line 'answer result first, no preamble' rule to the global instructions "
                           "that this agent reads (see check home-agents-md)", saving="low")


# ---------- global instructions ----------

def global_instruction_files(home: Path) -> dict:
    return {
        "home AGENTS.md": home / "AGENTS.md",
        "claude-code": home / ".claude" / "CLAUDE.md",
        "codex": home / ".codex" / "AGENTS.md",
        "gemini-cli": home / ".gemini" / "GEMINI.md",
        "codex override": home / ".codex" / "AGENTS.override.md",
        "opencode": home / ".config" / "opencode" / "AGENTS.md",
        "warp cli": home / ".agents" / "AGENTS.md",
    }


def check_home_agents_md(report: Report, home: Path) -> None:
    files = global_instruction_files(home)
    if not files["home AGENTS.md"].exists():
        report.add(check="home-agents-md", agent="all", severity="warn", subject=str(files["home AGENTS.md"]),
                   measured="missing", threshold="present, ≤ 1,500 tokens",
                   fix="create ~/AGENTS.md as the single cross-agent source, symlink ~/.claude/CLAUDE.md, "
                       "~/.codex/AGENTS.md and ~/.gemini/GEMINI.md to it", saving="low")
    targets = {p.resolve() for p in files.values() if p.exists()}
    present = [k for k, p in files.items() if p.exists()]
    if len(present) > 1 and len(targets) > 1:
        report.add(check="home-agents-md", agent="all", severity="warn", subject=", ".join(present),
                   measured=f"{len(targets)} distinct files", threshold="1 file, symlinked",
                   fix="merge into ~/AGENTS.md and symlink the others: one source, no drift", saving="low")


# ---------- instruction files and skills ----------

def iter_files(root: Path, names: tuple[str, ...], max_depth: int = 6):
    skip = {".git", "node_modules", "bin", "obj", ".venv", "dist", "build", ".terraform", "worktrees"}
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [d for d in dirnames if d not in skip and depth < max_depth]
        for name in filenames:
            if name in names:
                yield Path(dirpath) / name


def check_instruction_files(report: Report, roots: list[Path], home: Path) -> None:
    paths = [p for p in global_instruction_files(home).values() if p.exists()]
    for root in roots:
        paths.extend(iter_files(root, INSTRUCTION_FILE_NAMES))
    for path in sorted(set(paths)):
        if path.is_symlink():
            continue
        text = read_text(path)
        check_stale_references(report, path, text, roots)
        count = tokens(text)
        words = len(text.split())
        if count > INSTRUCTION_FILE_WARN_TOKENS:
            report.add(check="instruction-size", agent="all",
                       severity="error" if count > INSTRUCTION_FILE_ERROR_TOKENS else "warn",
                       subject=str(path), measured=f"{count} tokens / {words} words",
                       threshold=f"warn > {INSTRUCTION_FILE_WARN_TOKENS}, error > {INSTRUCTION_FILE_ERROR_TOKENS} tokens",
                       fix="move procedures to skills or references loaded on demand; keep only always-true rules",
                       saving="high" if count > INSTRUCTION_FILE_ERROR_TOKENS else "medium")


def instruction_chain(path: Path, root: Path, names: tuple[str, ...]) -> list[Path]:
    """The instruction files an agent started in path's folder loads: one per folder from root down, deduplicated."""
    chain, seen = [], set()
    folders = [path.parent, *[d for d in path.parent.parents if d == root or root in d.parents]]
    for folder in reversed(folders):
        for name in names:
            candidate = folder / name
            if candidate.exists() and candidate.resolve() not in seen:
                seen.add(candidate.resolve())
                chain.append(candidate)
    return chain


def check_instruction_chains(report: Report, roots: list[Path], home: Path) -> None:
    codex_limit = read_toml(home / ".codex" / "config.toml").get("project_doc_max_bytes", CODEX_DOC_MAX_BYTES)
    for root in roots:
        for path in sorted(set(iter_files(root, ("AGENTS.md", "CLAUDE.md")))):
            chain = instruction_chain(path, root, ("AGENTS.md", "CLAUDE.md"))
            if chain[-1].resolve() != path.resolve():
                continue
            total = sum(tokens(read_text(p)) for p in chain)
            if total > ALWAYS_ON_BUDGET_TOKENS:
                report.add(check="instruction-chain", agent="all", severity="error", subject=str(path),
                           measured=f"{total:,} tokens over {len(chain)} files",
                           threshold=f"≤ {ALWAYS_ON_BUDGET_TOKENS:,} tokens loaded from root to this folder",
                           fix="move rules down to the folder that needs them, or into skills", saving="high")
            agents_chain = [p for p in instruction_chain(path, root, ("AGENTS.md",))]
            size = sum(len(read_text(p).encode()) for p in agents_chain)
            if "codex" in report.agents and path.name == "AGENTS.md" and size > codex_limit:
                report.add(check="codex-doc-budget", agent="codex", severity="warn", subject=str(path),
                           measured=f"{size:,} bytes over {len(agents_chain)} AGENTS.md",
                           threshold=f"≤ project_doc_max_bytes ({codex_limit:,})",
                           fix="Codex silently truncates the deepest AGENTS.md past the limit: shorten the chain",
                           saving="medium")


def search_dirs(path: Path, roots: list[Path]) -> list[Path]:
    dirs = []
    for directory in [path.parent, *path.parent.parents]:
        dirs.append(directory)
        if directory in roots or directory == directory.parent:
            break
    return dirs + roots


def is_stale(path: Path, reference: str, roots: list[Path]) -> bool:
    """Stale only when the reference's first folder exists but the file does not: illustrative paths are skipped."""
    first = reference.split("/", 1)[0]
    dirs = search_dirs(path, roots)
    return any((d / first).is_dir() for d in dirs) and not any((d / reference).exists() for d in dirs)


def check_stale_references(report: Report, path: Path, text: str, roots: list[Path]) -> None:
    missing = sorted({ref for ref in PATH_REFERENCE.findall(text)
                      if not ref.startswith("~") and is_stale(path, ref, roots)})
    if missing:
        report.add(check="stale-reference", agent="all", severity="warn", subject=str(path),
                   measured=f"{len(missing)} missing: " + ", ".join(missing[:5]), threshold="0",
                   fix="fix or drop the path: agents spend turns looking for it", saving="low")


def parse_frontmatter(text: str) -> tuple[dict, str, str | None]:
    """(fields, body, error). A frontmatter YAML rejects is still measured: each top-level
    `key: value` line is read as is, so another vendor's skill keeps its checks."""
    match = re.match(r"\A---[ \t]*\n(.*?)^---[ \t]*$\n?", text, flags=re.MULTILINE | re.DOTALL)
    if not match:
        return {}, text, "no frontmatter"
    head, body = match.group(1), text[match.end():]
    try:
        fields = yaml.safe_load(head)
    except yaml.YAMLError as error:
        plain = dict(re.findall(r"^([A-Za-z][\w-]*):[ \t]*(.*)$", head, flags=re.MULTILINE))
        return plain, body, " ".join(str(error).split())
    if not isinstance(fields, dict):
        return {}, body, "frontmatter is not a mapping"
    # Checks compare strings (`"true"`, lengths): YAML scalars come back as bool, int or date.
    scalar = lambda v: str(v).lower() if isinstance(v, bool) else v if isinstance(v, (list, dict)) or v is None else str(v)
    return {k: scalar(v) or "" for k, v in fields.items()}, body, None


def skill_dirs(roots: list[Path], home: Path) -> list[Path]:
    dirs = [home / ".claude" / "skills", home / ".codex" / "skills", home / ".gemini" / "skills",
            home / ".cursor" / "skills", home / ".agents" / "skills"]
    for root in roots:
        dirs.extend(p.parent for p in iter_files(root, ("SKILL.md",), max_depth=8)
                    if p.parent.parent.name == "skills")
    return dirs


def check_skills(report: Report, roots: list[Path], home: Path) -> dict:
    seen, descriptions, invocable = {}, {}, set()
    for directory in skill_dirs(roots, home):
        files = [directory / "SKILL.md"] if (directory / "SKILL.md").exists() else list(directory.glob("*/SKILL.md"))
        for skill_md in files:
            real = skill_md.resolve()
            if real in seen:
                continue
            text = read_text(skill_md)
            meta, body, error = parse_frontmatter(text)
            if error:
                report.add(check="skill-frontmatter", agent="all", severity="warn", subject=str(skill_md),
                           measured=error, threshold="valid YAML frontmatter",
                           fix="fix the frontmatter: an agent may fail to read the skill's name or description")
            name = meta.get("name", skill_md.parent.name)
            description = meta.get("description", "")
            seen[real] = name
            if meta.get("disable-model-invocation", "").lower() != "true":
                invocable.add(name)
            descriptions.setdefault(str(skill_md.parent.parent), []).append(len(description))
            if not description:
                report.add(check="skill-frontmatter", agent="all", severity="error", subject=str(skill_md),
                           measured="no description", threshold="name + description",
                           fix="add a description: agents decide to load the skill from it alone")
            elif len(description) > SKILL_DESCRIPTION_WARN_CHARS:
                report.add(check="skill-description", agent="all",
                           severity="error" if len(description) > SKILL_DESCRIPTION_ERROR_CHARS else "warn",
                           subject=name, measured=f"{len(description)} chars",
                           threshold=f"aim 300, warn > {SKILL_DESCRIPTION_WARN_CHARS}, error > {SKILL_DESCRIPTION_ERROR_CHARS}",
                           fix="keep what + when + trigger phrases; move the how to the body", saving="medium")
            lines = len(body.splitlines())
            if lines > SKILL_BODY_WARN_LINES:
                report.add(check="skill-body", agent="all",
                           severity="error" if lines > SKILL_BODY_ERROR_LINES else "warn",
                           subject=name, measured=f"{lines} lines",
                           threshold=f"warn > {SKILL_BODY_WARN_LINES}, error > {SKILL_BODY_ERROR_LINES}",
                           fix="split detail into references/ loaded only by the step that needs it", saving="low")
    for collection, lengths in descriptions.items():
        total = sum(lengths)
        if total > SKILL_DESCRIPTIONS_TOTAL_WARN_CHARS:
            report.add(check="skill-listing", agent="all", severity="warn", subject=collection,
                       measured=f"{len(lengths)} skills, {total} description chars",
                       threshold=f"≤ {SKILL_DESCRIPTIONS_TOTAL_WARN_CHARS} chars per session",
                       fix="shorten descriptions, mark runbooks manual-only, remove never-used skills", saving="high")
    return {"count": len(seen), "names": sorted(seen.values()), "invocable": sorted(invocable)}


# ---------- MCP servers ----------

def mcp_configs(roots: list[Path], home: Path) -> dict:
    sources = {
        "claude-code": [home / ".claude.json", home / ".claude" / "settings.json"],
        "claude-desktop": [home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"],
        "cursor": [home / ".cursor" / "mcp.json"],
        "gemini-cli": [home / ".gemini" / "settings.json"],
        "vscode-copilot": [home / "Library" / "Application Support" / "Code" / "User" / "mcp.json"],
        "antigravity": [home / ".gemini" / "config" / "mcp_config.json",
                        home / ".gemini" / "antigravity" / "mcp_config.json"],
        "warp": [home / ".warp" / ".mcp.json", home / ".warp_cli" / ".mcp.json"],
        "opencode": [home / ".config" / "opencode" / "opencode.json", home / ".config" / "opencode" / "opencode.jsonc"],
    }
    for root in roots:
        sources.setdefault("project", []).extend(iter_files(root, (".mcp.json", "mcp.json"), max_depth=3))
    servers: dict[str, set] = {}
    for agent, paths in sources.items():
        for path in paths:
            data = read_jsonc(path) if path.suffix in {".json", ".jsonc"} else {}
            opencode = data.get("mcp") if isinstance(data.get("mcp"), dict) else {}
            blocks = [data.get("mcpServers") or data.get("servers") or {},
                      opencode.get("servers") if isinstance(opencode.get("servers"), dict) else opencode]
            blocks += [p.get("mcpServers") or {} for p in (data.get("projects") or {}).values() if isinstance(p, dict)]
            for block in blocks:
                for name in block:
                    servers.setdefault(agent, set()).add(name)
    codex = read_toml(home / ".codex" / "config.toml").get("mcp_servers") or {}
    if codex:
        servers["codex"] = set(codex)
    return {k: sorted(v) for k, v in servers.items()}


def check_mcp(report: Report, roots: list[Path], home: Path) -> dict:
    servers = mcp_configs(roots, home)
    for agent, names in servers.items():
        if len(names) > MCP_SERVERS_WARN:
            report.add(check="mcp-count", agent=agent, severity="warn", subject=", ".join(names),
                       measured=f"{len(names)} servers", threshold=f"≤ {MCP_SERVERS_WARN} always loaded",
                       fix="disable per project the servers a task does not need; keep deferred tool loading on",
                       saving="high")
        for name in names:
            cli = next((c for key, c in MCP_CLI_EQUIVALENTS.items() if key in name.lower()), None)
            if cli:
                installed = "installed" if shutil.which(cli) else "not installed"
                report.add(check="mcp-to-cli", agent=agent, severity="warn", subject=name,
                           measured=f"MCP server; CLI `{cli}` {installed}", threshold="CLI when one exists",
                           fix=f"use `{cli}` through the shell (schema-free, output trimmable with jq/head) "
                               "and drop the server", saving="medium")
    return servers


# ---------- settings anomalies ----------

def largest_compact_window(settings: dict) -> int:
    windows = [settings.get("autoCompactWindow")] + [
        v.get("autoCompactWindow") for v in (settings.get("modelSettings") or {}).values() if isinstance(v, dict)]
    return max((w for w in windows if isinstance(w, int)), default=0)


def claude_settings_files(home: Path, roots: list[Path] | None) -> list[Path]:
    """The user settings, then each project's local and shared settings, which override them."""
    return [home / ".claude" / "settings.json"] + [
        project / ".claude" / name for project in claude_projects(roots)
        for name in ("settings.local.json", "settings.json")]


def check_auto_compact(report: Report, home: Path, roots: list[Path] | None) -> None:
    """A project or local settings file overrides the user one, so each file is checked on its own."""
    for path in claude_settings_files(home, roots):
        largest = largest_compact_window(read_json(path))
        if largest > AUTO_COMPACT_WINDOW_WARN:
            report.add(check="auto-compact", agent="claude-code", severity="warn", subject=str(path),
                       measured=f"autoCompactWindow {largest:,} tokens", threshold=f"≤ {AUTO_COMPACT_WINDOW_WARN:,}",
                       fix=f"lower it to {AUTO_COMPACT_WINDOW_WARN:,} or less: every turn re-reads the whole context, "
                           "so a late compaction multiplies cached input; /clear between unrelated tasks",
                       saving="high")


def check_settings(report: Report, home: Path, roots: list[Path] | None = None) -> None:
    check_auto_compact(report, home, roots)
    settings = read_json(home / ".claude" / "settings.json")
    if not settings:
        return
    if str(settings.get("effortLevel", "")).lower() in {"high", "xhigh", "max"}:
        report.add(check="effort", agent="claude-code", severity="info", subject="effortLevel",
                   measured=settings["effortLevel"], threshold="medium by default, raise per task",
                   fix="default to medium; raise for design or debugging sessions only", saving="medium")
    if "[1m]" in str(settings.get("model", "")):
        report.add(check="model", agent="claude-code", severity="info", subject="model",
                   measured=settings["model"], threshold="standard window unless needed",
                   fix="use the 1M-context variant only for tasks that need it", saving="medium")
    env = settings.get("env") or {}
    base_url = env.get("ANTHROPIC_BASE_URL") or os.environ.get("ANTHROPIC_BASE_URL", "")
    if base_url and "anthropic.com" not in base_url and not env.get("ENABLE_TOOL_SEARCH"):
        report.add(check="tool-search", agent="claude-code", severity="warn", subject="ANTHROPIC_BASE_URL",
                   measured="non first-party host: tool search off by default", threshold="tool search on",
                   fix='set "ENABLE_TOOL_SEARCH": "true" if the gateway supports it', saving="high")
    if str(env.get("ENABLE_TOOL_SEARCH", "")).lower() in {"false", "0"}:
        report.add(check="tool-search", agent="claude-code", severity="error", subject="ENABLE_TOOL_SEARCH",
                   measured="disabled", threshold="enabled",
                   fix="remove the override: deferred tools keep MCP schemas out of the context", saving="high")
    for event in ("SessionStart", "UserPromptSubmit"):
        if (settings.get("hooks") or {}).get(event):
            report.add(check="session-start-hook", agent="claude-code", severity="info", subject=f"hooks.{event}",
                       measured="configured", threshold="static, short output",
                       fix="its output enters the context (every prompt for UserPromptSubmit): keep it short and "
                           "identical between runs, or the prompt cache misses", saving="medium")
    if not settings.get("permissions", {}).get("deny"):
        report.add(check="ignore-noise", agent="claude-code", severity="info", subject="permissions.deny",
                   measured="none", threshold="deny reads of generated folders",
                   fix='add "Read(**/bin/**)", "Read(**/obj/**)", "Read(**/node_modules/**)" (and .cursorignore '
                       "for Cursor) so searches never pull build output", saving="low")


# ---------- harness: background calls, hooks, permissions, subagents ----------

def check_background_calls(report: Report, home: Path, roots: list[Path] | None) -> None:
    """Prompt suggestions and away summaries re-read the whole context in the background (audit #2)."""
    if "claude-code" not in report.agents:
        return
    fix = ('set "promptSuggestionEnabled": false and "awaySummaryEnabled": false (user or managed settings): '
           "each background call re-reads the whole context")
    user_file, *project_files = claude_settings_files(home, roots)
    settings = read_json(user_file)
    left_on = [key for key in BACKGROUND_CALL_SETTINGS if settings.get(key) is not False]
    if left_on:
        report.add(check="background-calls", agent="claude-code", severity="warn", subject=str(user_file),
                   measured=", ".join(f"{k}: {json.dumps(settings[k]) if k in settings else 'default (on)'}"
                                      for k in left_on),
                   threshold="false", fix=fix, saving="high")
    for path in project_files:
        turned_on = [key for key in BACKGROUND_CALL_SETTINGS if read_json(path).get(key) is True]
        if turned_on:
            report.add(check="background-calls", agent="claude-code", severity="warn", subject=str(path),
                       measured=", ".join(f"{k}: true" for k in turned_on), threshold="false", fix=fix,
                       saving="high")


def hook_entries(settings: dict):
    """(event, matcher, hook) for every hook of a settings file."""
    for event, groups in (settings.get("hooks") or {}).items():
        for group in groups if isinstance(groups, list) else []:
            if isinstance(group, dict):
                for hook in group.get("hooks") or []:
                    if isinstance(hook, dict):
                        yield event, str(group.get("matcher") or ""), hook


def hook_name(command: str) -> str:
    """The script a hook runs, never its arguments (they may hold a secret)."""
    script = re.search(r"[\w.$/{}-]+\.(?:sh|py|js|mjs|ts|ps1|rb)\b", command)
    return Path(script.group()).name if script else "inline command"


def hook_script_text(command: str, project: Path, home: Path) -> str:
    """The command and the text of the scripts it names, so a build hidden in a script is seen."""
    expanded = (command.replace("${CLAUDE_PROJECT_DIR}", str(project)).replace("$CLAUDE_PROJECT_DIR", str(project))
                .replace("$HOME", str(home)).replace("~/", f"{home}/"))
    try:
        words = shlex.split(expanded)
    except ValueError:
        words = expanded.split()
    return command + "\n" + "\n".join(read_text(Path(w)) for w in words if Path(w).is_file())


def check_hooks(report: Report, home: Path, roots: list[Path] | None) -> None:
    """Synchronous hooks on every tool call or every turn: latency on each call (audit #3, #20)."""
    for path in claude_settings_files(home, roots):
        project = path.parent.parent
        for event, matcher, hook in hook_entries(read_json(path)):
            command = str(hook.get("command") or hook.get("type") or "")
            subject = f"{path} hooks.{event}{f'[{matcher}]' if matcher else ''}: {hook_name(command)}"
            if event in TOOL_HOOK_EVENTS and matcher in ("", "*"):
                report.add(check="hook-scope", agent="claude-code", severity="warn", subject=subject,
                           measured="no matcher: runs on every tool call", threshold="a matcher and an `if` filter",
                           fix="set the matcher to the tools it guards (Bash, Edit|Write) and an `if` filter",
                           saving="medium")
            elif event in TOOL_HOOK_EVENTS and re.search(r"\bBash\b", matcher) and not hook.get("if"):
                report.add(check="hook-scope", agent="claude-code", severity="info", subject=subject,
                           measured="no `if` filter: spawns on every Bash call", threshold="an `if` filter",
                           fix='add "if": "Bash(<command> *)" so it starts only for the commands it guards',
                           saving="low")
            if event == "Notification" and hook.get("async") is not True:
                report.add(check="hook-async", agent="claude-code", severity="warn", subject=subject,
                           measured="synchronous", threshold='"async": true',
                           fix='add "async": true: nothing waits for a notification', saving="low")
            text = hook_script_text(command, project, home)
            if event in STOP_HOOK_EVENTS and HEAVY_HOOK_COMMAND.search(text) and not CHEAP_HOOK_GUARD.search(text):
                report.add(check="stop-hook", agent="claude-code", severity="warn", subject=subject,
                           measured="runs a build or check at the end of every turn",
                           threshold="skipped when nothing changed",
                           fix="exit early when `git diff --quiet` passes, and truncate the output passed back",
                           saving="low")


def check_permissions(report: Report, home: Path, roots: list[Path] | None, servers: dict) -> None:
    """Deny rules give the agent no reason, so it tries another way in (audit #4–#6, #18, #19)."""
    configured = {re.sub(r"[^A-Za-z0-9_-]", "_", name): name
                  for name in set(servers.get("claude-code", [])) | set(servers.get("project", []))}
    for path in claude_settings_files(home, roots):
        deny = [str(rule) for rule in (read_json(path).get("permissions") or {}).get("deny") or []]
        bash = [rule for rule in deny if rule.startswith("Bash(")]
        if len(deny) > DENY_RULES_WARN:
            report.add(check="deny-rules", agent="claude-code", severity="warn", subject=str(path),
                       measured=f"{len(deny)} deny rules", threshold=f"≤ {DENY_RULES_WARN}",
                       fix="a long deny list is the trace of bypass attempts: state the rule in AGENTS.md and keep "
                           "one PreToolUse hook whose message says why and what to do instead", saving="low")
        elif bash:
            report.add(check="deny-rules", agent="claude-code", severity="info", subject=str(path),
                       measured=f"{len(bash)} Bash deny rules, no reason given", threshold="a reason the agent reads",
                       fix="name the allowed command in AGENTS.md, or deny in a PreToolUse hook whose message says "
                           "what to do instead: a bare refusal makes the agent retry another way", saving="low")
        for rule in deny:
            server = re.match(r"^mcp__(.+?)(?:__\*?)?$", rule)
            if server and server.group(1) in configured:
                report.add(check="denied-mcp", agent="claude-code", severity="warn",
                           subject=configured[server.group(1)], measured=f"configured, denied by `{rule}` in {path}",
                           threshold="not loaded where denied",
                           fix="stop loading the server there (.mcp.json, disabledMcpjsonServers): its tools stay "
                               "offered, so the agent calls them and gets refused", saving="medium")


def agent_model(text: str) -> str:
    """The `model:` of a custom agent's frontmatter, empty when it has none."""
    frontmatter = re.match(r"\A---\n(.*?)\n---", text, flags=re.DOTALL)
    model = re.search(r"^model:[ \t]*['\"]?([^'\"\n]*)", frontmatter.group(1) if frontmatter else "", flags=re.MULTILINE)
    return model.group(1).strip() if model else ""


def check_subagents(report: Report, home: Path, roots: list[Path] | None, sessions: list[dict]) -> None:
    """Subagents run on the main model unless told otherwise (audit #13)."""
    if "claude-code" not in report.agents:
        return
    env = read_json(home / ".claude" / "settings.json").get("env") or {}
    if not (env.get("CLAUDE_CODE_SUBAGENT_MODEL") or os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL")):
        total = sum(s["input_total"] for s in sessions)
        share = sum(s["subagent_input"] for s in sessions) / total if total else 0
        heavy = share > SUBAGENT_SHARE_WARN
        report.add(check="subagent-model", agent="claude-code", severity="warn" if heavy else "info",
                   subject="env CLAUDE_CODE_SUBAGENT_MODEL",
                   measured=f"unset; subagents take {share:.0%} of input" if total else "unset",
                   threshold=f"set; subagents ≤ {SUBAGENT_SHARE_WARN:.0%} of input on the main model",
                   fix="set CLAUDE_CODE_SUBAGENT_MODEL=sonnet in the settings env (or managed settings); "
                       "pilot it first, a subagent can still ask for the main model",
                   saving="high" if heavy else "medium")
    folders = [home / ".claude" / "agents"] + [project / ".claude" / "agents" for project in claude_projects(roots)]
    for path in sorted(p for folder in folders for p in folder.glob("*.md")):
        model = agent_model(read_text(path))
        if model in ("", "inherit"):
            report.add(check="subagent-model", agent="claude-code", severity="info", subject=str(path),
                       measured=f"model: {model or 'none'} (main model)", threshold="model: sonnet or haiku",
                       fix="add `model: sonnet` (or haiku) unless this agent needs the main model", saving="medium")


# ---------- sessions ----------

def claude_session_files(home: Path, limit: int) -> list[Path]:
    files = sorted((home / ".claude" / "projects").glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[:limit]


def prompt_text(content) -> str | None:
    """The text a person typed, or None for a tool result turn."""
    if isinstance(content, str):
        return content
    if isinstance(content, list) and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return None


def claude_messages(path: Path, include_sidechain: bool = False) -> tuple[list[dict], Counter]:
    """One entry per API response: Claude Code logs each content block as its own line, same message id."""
    messages: dict[str, dict] = {}
    extra = Counter()
    pending_prompt = None
    for line in read_text(path).splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = entry.get("type")
        message = entry.get("message") or {}
        if kind == "system" and entry.get("subtype") == "compact_boundary":
            extra["compactions"] += 1
        if kind == "user" and prompt_text(message.get("content")) is not None:
            pending_prompt = prompt_text(message.get("content"))
        if kind == "assistant" and message.get("usage") and (include_sidechain or not entry.get("isSidechain")):
            key = message.get("id") or f"line-{len(messages)}"
            if key not in messages:
                messages[key] = {"usage": {}, "content": [], "prompt": pending_prompt}
                pending_prompt = None
            merged = messages[key]
            merged["usage"] = message["usage"]
            merged["content"].extend(b for b in message.get("content") or [] if isinstance(b, dict))
        if kind == "user" and isinstance(message.get("content"), list):
            for block in message["content"]:
                if isinstance(block, dict) and block.get("type") == "tool_result" \
                        and len(json.dumps(block.get("content", ""))) > TOOL_RESULT_WARN_CHARS:
                    extra["oversized_tool_results"] += 1
    return list(messages.values()), extra


def context_of(usage: dict) -> int:
    return sum(usage.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def tool_calls(message: dict) -> list[dict]:
    return [b for b in message["content"] if b.get("type") == "tool_use"]


def count_tool_loops(messages: list[dict]) -> int:
    loops, streak, previous = 0, 0, None
    for call in (c for m in messages for c in tool_calls(m)):
        signature = (call.get("name"), json.dumps(call.get("input"), sort_keys=True))
        streak = streak + 1 if signature == previous else 1
        previous = signature
        if streak == TOOL_LOOP_THRESHOLD:
            loops += 1
    return loops


def longest_rework_streak(messages: list[dict]) -> int:
    """Short prompts ("again", "shorter", "another one") answered without reading anything new."""
    longest, streak = 0, 0
    for message in messages:
        prompt = message.get("prompt")
        if prompt is None:
            continue
        redo = len(prompt.strip()) <= REWORK_PROMPT_MAX_CHARS and not tool_calls(message)
        streak = streak + 1 if redo else 0
        longest = max(longest, streak)
    return longest


def rewritten_prefix(messages: list[dict]) -> int:
    """Tokens of an already-cached prefix that a later turn had to write again (a cache bust).

    A healthy turn reads the whole previous prefix from cache and writes only its new tail.
    """
    rewritten, cached_prefix = 0, 0
    for message in messages:
        usage = message["usage"]
        read = usage.get("cache_read_input_tokens", 0)
        rewritten += max(0, cached_prefix - read)
        cached_prefix = read + usage.get("cache_creation_input_tokens", 0)
    return rewritten


def result_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return json.dumps(content)


def refusal_source(text: str) -> str | None:
    return next((source for source, pattern in REFUSAL_SOURCES.items() if pattern.search(text)), None)


def collect_harness_events(path: Path, events: dict) -> None:
    """Refusals per prompt, Read sizes and hook durations of one transcript."""
    read_ids, refusals_per_prompt, prompt = set(), Counter(), 0
    for line in read_text(path).splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        attachment = entry.get("attachment") if isinstance(entry.get("attachment"), dict) else {}
        duration = str(attachment.get("durationMs", ""))
        if attachment.get("type") == "hook_success" and duration.isdigit():
            runs = events["hooks"].setdefault(str(attachment.get("hookName")), [0, 0])
            runs[0], runs[1] = runs[0] + 1, runs[1] + int(duration)
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "assistant" and isinstance(content, list):
            read_ids.update(b.get("id") for b in content
                            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Read")
        if entry.get("type") != "user":
            continue
        if prompt_text(content) is not None:
            prompt += 1
            continue
        for block in (b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"):
            text = result_text(block.get("content"))
            if block.get("tool_use_id") in read_ids and READ_TOO_LARGE.search(text):
                events["read_too_large"] += 1
            elif block.get("tool_use_id") in read_ids:
                events["reads"] += 1
                events["read_chars"] += len(text)
            source = refusal_source(text) if block.get("is_error") else None
            if source:
                events["refusals"][source] += 1
                refusals_per_prompt[prompt] += 1
    events["refused_prompts"] += sum(1 for n in refusals_per_prompt.values() if n >= REFUSED_PROMPT_WARN)


def harness_events(path: Path) -> dict:
    events = {"refusals": Counter(), "refused_prompts": 0, "read_too_large": 0, "reads": 0, "read_chars": 0,
              "hooks": {}}
    for transcript in [path, *sorted((path.parent / path.stem / "subagents").glob("*.jsonl"))]:
        collect_harness_events(transcript, events)
    return events


def analyse_claude_session(path: Path) -> dict:
    messages, extra = claude_messages(path)
    subagent_messages = [m for sub in sorted((path.parent / path.stem / "subagents").glob("*.jsonl"))
                         for m in claude_messages(sub, include_sidechain=True)[0]]
    stats, ttl, reads = Counter(), Counter(), Counter()
    for message in subagent_messages:
        usage = message["usage"]
        stats["subagent_input"] += context_of(usage)
        stats["input"] += usage.get("input_tokens", 0)
        stats["cache_read"] += usage.get("cache_read_input_tokens", 0)
        stats["cache_write"] += usage.get("cache_creation_input_tokens", 0)
        stats["output"] += usage.get("output_tokens", 0)
    for message in messages:
        usage = message["usage"]
        stats["input"] += usage.get("input_tokens", 0)
        stats["cache_read"] += usage.get("cache_read_input_tokens", 0)
        stats["cache_write"] += usage.get("cache_creation_input_tokens", 0)
        stats["output"] += usage.get("output_tokens", 0)
        stats["peak_context"] = max(stats["peak_context"], context_of(usage))
        ttl.update({k: v for k, v in (usage.get("cache_creation") or {}).items() if isinstance(v, int)})
        reads.update((c.get("input") or {}).get("file_path", "") for c in tool_calls(message) if c.get("name") == "Read")
    first_context = context_of(messages[0]["usage"]) if messages else 0
    total_in = stats["input"] + stats["cache_read"] + stats["cache_write"]
    return {
        "file": str(path), "turns": len(messages), "compactions": extra["compactions"],
        "baseline_context": first_context, "peak_context": stats["peak_context"],
        "input_total": total_in, "output_total": stats["output"],
        "cache_hit_ratio": round(stats["cache_read"] / total_in, 3) if total_in else None,
        "cache_rewrite_share": round(rewritten_prefix(messages) / total_in, 3) if total_in else None,
        "ttl_5m_tokens": ttl.get("ephemeral_5m_input_tokens", 0), "ttl_1h_tokens": ttl.get("ephemeral_1h_input_tokens", 0),
        "oversized_tool_results": extra["oversized_tool_results"],
        "repeated_reads": {p: n for p, n in reads.items() if n >= REPEATED_READ_WARN},
        "subagent_input": stats["subagent_input"],
        "tools_used": sorted({c.get("name", "") for m in messages + subagent_messages for c in tool_calls(m)}),
        "skills_used": sorted({(c.get("input") or {}).get("skill", "") for m in messages + subagent_messages
                               for c in tool_calls(m)
                               if c.get("name") == "Skill"}),
        "tool_loops": count_tool_loops(messages),
        "rework_streak": longest_rework_streak(messages),
        "harness": harness_events(path),
    }


def codex_session_files(home: Path, limit: int) -> list[Path]:
    files = sorted((home / ".codex" / "sessions").glob("**/rollout-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[:limit]


def analyse_codex_session(path: Path) -> dict:
    last = {}
    turns = 0
    for line in read_text(path).splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload = entry.get("payload") or {}
        if payload.get("type") == "token_count" and payload.get("info"):
            turns += 1
            last = payload["info"].get("total_token_usage") or last
    total_in = last.get("input_tokens", 0)
    cached = last.get("cached_input_tokens", 0)
    return {"file": str(path), "turns": turns, "input_total": total_in, "output_total": last.get("output_tokens", 0),
            "cache_hit_ratio": round(cached / total_in, 3) if total_in else None,
            "reasoning_tokens": last.get("reasoning_output_tokens", 0)}


def opencode_sessions(report: Report, home: Path, limit: int) -> list[dict]:
    """opencode keeps one row per session in SQLite (table session_v2, tokens_* columns)."""
    path = Path(os.environ.get("OPENCODE_DB", home / ".local" / "share" / "opencode" / "opencode.db"))
    if not path.exists():
        return []
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
            rows = db.execute("select id, tokens_input, tokens_output, tokens_cache_read, tokens_cache_write "
                              "from session_v2 order by time_updated desc limit ?", (limit,)).fetchall()
    except sqlite3.Error as error:
        report.add(check="sessions-unreadable", agent="opencode", severity="info", subject=str(path),
                   measured=f"not analysed: {error}", threshold="table session_v2 (opencode since 2026-08)",
                   fix="update opencode, or analyse its sessions by hand", saving="low")
        return []
    sessions = []
    for session_id, fresh, output, cache_read, cache_write in rows:
        total_in = (fresh or 0) + (cache_read or 0) + (cache_write or 0)
        sessions.append({"file": f"{path}#{session_id}", "turns": 0, "input_total": total_in,
                         "output_total": output or 0,
                         "cache_hit_ratio": round((cache_read or 0) / total_in, 3) if total_in else None})
    return [s for s in sessions if s["input_total"]]


def check_sessions(report: Report, home: Path, limit: int) -> dict:
    result = {}
    claude = [analyse_claude_session(p) for p in claude_session_files(home, limit)]
    claude = [s for s in claude if s["turns"]]
    codex = [s for s in (analyse_codex_session(p) for p in codex_session_files(home, limit)) if s["turns"]]
    for agent, sessions in (("claude-code", claude), ("codex", codex), ("opencode", opencode_sessions(report, home, limit))):
        if not sessions:
            continue
        total_in = sum(s["input_total"] for s in sessions)
        weighted_hits = sum((s["cache_hit_ratio"] or 0) * s["input_total"] for s in sessions)
        summary = {"sessions": len(sessions), "turns": sum(s["turns"] for s in sessions),
                   "input_total": total_in, "output_total": sum(s["output_total"] for s in sessions),
                   "cache_hit_ratio": round(weighted_hits / total_in, 3) if total_in else None}
        if agent == "claude-code":
            baselines = sorted(s["baseline_context"] for s in sessions)
            summary["median_baseline_context"] = baselines[len(baselines) // 2]
            summary["compactions"] = sum(s["compactions"] for s in sessions)
            summary["max_peak_context"] = max(s["peak_context"] for s in sessions)
            summary["oversized_tool_results"] = sum(s["oversized_tool_results"] for s in sessions)
            summary["ttl_5m_tokens"] = sum(s["ttl_5m_tokens"] for s in sessions)
            summary["ttl_1h_tokens"] = sum(s["ttl_1h_tokens"] for s in sessions)
            check_claude_summary(report, summary, sessions)
            check_harness_sessions(report, sessions)
        check_session_shape(report, agent, sessions)
        if summary["cache_hit_ratio"] is not None and summary["cache_hit_ratio"] < CACHE_HIT_RATIO_WARN:
            report.add(check="cache-hit", agent=agent, severity="warn", subject=f"{len(sessions)} recent sessions",
                       measured=f"{summary['cache_hit_ratio']:.0%} of input read from cache",
                       threshold=f"≥ {CACHE_HIT_RATIO_WARN:.0%}",
                       fix="keep the prompt prefix stable: no timestamps or changing hook output at session start, "
                           "no mid-session model/tool/MCP changes, fewer short sessions", saving="high")
        worst = sorted(sessions, key=lambda s: -s["input_total"])[:5]
        result[agent] = {"summary": summary, "sessions": sessions,
                         "worst": [{k: s[k] for k in ("file", "turns", "input_total", "peak_context") if k in s} for s in worst]}
    return result


def check_claude_summary(report: Report, summary: dict, sessions: list[dict]) -> None:
    if summary["median_baseline_context"] > BASELINE_CONTEXT_WARN_TOKENS:
        report.add(check="baseline-context", agent="claude-code", severity="warn", subject="first turn context",
                   measured=f"median {summary['median_baseline_context']:,} tokens",
                   threshold=f"≤ {BASELINE_CONTEXT_WARN_TOKENS:,}",
                   fix="run /context in a fresh session: trim AGENTS.md chain, skill listing, MCP servers, "
                       "plugins and SessionStart hook output", saving="high")
    rewriters = [s for s in sessions if (s["cache_rewrite_share"] or 0) > CACHE_REWRITE_SHARE_WARN]
    if rewriters:
        report.add(check="cache-rewrite", agent="claude-code", severity="warn",
                   subject=f"{len(rewriters)}/{len(sessions)} sessions",
                   measured="cache written again after the first turn above threshold",
                   threshold=f"≤ {CACHE_REWRITE_SHARE_WARN:.0%} of input",
                   fix="cache busts: idle > TTL between turns, model or effort switch, compaction, "
                       "tool list change; group work, keep one model per session", saving="high")
    if summary["oversized_tool_results"]:
        report.add(check="tool-output", agent="claude-code", severity="warn", subject="tool results",
                   measured=f"{summary['oversized_tool_results']} results > {TOOL_RESULT_WARN_CHARS:,} chars",
                   threshold="0", fix="pipe through head/jq/--quiet, read with offset/limit, "
                                      "delegate wide reads to a subagent", saving="medium")
    repeated = sum(len(s["repeated_reads"]) for s in sessions)
    if repeated:
        report.add(check="repeated-reads", agent="claude-code", severity="info", subject="Read tool",
                   measured=f"{repeated} files read ≥ {REPEATED_READ_WARN} times in one session",
                   threshold="< 3", fix="read the needed range once; avoid re-reading after edits", saving="low")
    loops = [s for s in sessions if s["tool_loops"]]
    if loops:
        report.add(check="tool-loop", agent="claude-code", severity="warn", subject=f"{len(loops)}/{len(sessions)} sessions",
                   measured=f"{sum(s['tool_loops'] for s in loops)} runs of ≥ {TOOL_LOOP_THRESHOLD} identical tool calls",
                   threshold=f"< {TOOL_LOOP_THRESHOLD} in a row (Gemini CLI loop threshold)",
                   fix="stop and re-prompt with what changed; a failing command retried as is will fail again; "
                       "a PostToolUse hook can count repeats and block the next one", saving="high")
    rework = [s for s in sessions if s["rework_streak"] >= REWORK_STREAK_WARN]
    if rework:
        report.add(check="rework", agent="claude-code", severity="info", subject=f"{len(rework)}/{len(sessions)} sessions",
                   measured=f"up to {max(s['rework_streak'] for s in rework)} short prompts in a row answered "
                            "without a tool call",
                   threshold=f"< {REWORK_STREAK_WARN} turns",
                   fix="reworking the previous answer re-reads the whole thread each turn: restate the goal in a "
                       "fresh session, or point back to the source", saving="medium")


def check_harness_sessions(report: Report, sessions: list[dict]) -> None:
    """Refused actions, oversized reads and slow hooks seen in the transcripts (audit #3–#8)."""
    events = [s["harness"] for s in sessions]
    refusals = sum((e["refusals"] for e in events), Counter())
    if refusals:
        repeated = sum(e["refused_prompts"] for e in events)
        report.add(check="refusals", agent="claude-code", severity="warn" if repeated else "info",
                   subject=f"{sum(1 for e in events if e['refusals'])}/{len(sessions)} sessions",
                   measured=f"{sum(refusals.values())} refused tool calls ("
                            + ", ".join(f"{k} {v}" for k, v in sorted(refusals.items()))
                            + f"); {repeated} prompts refused ≥ {REFUSED_PROMPT_WARN} times",
                   threshold=f"< {REFUSED_PROMPT_WARN} refusals per prompt",
                   fix="each refusal costs a turn and a retry: say why and what to do instead (hook message, "
                       "AGENTS.md), allow routine commands, give `claude -p` scripts --allowedTools", saving="medium")
    too_large = sum(e["read_too_large"] for e in events)
    if too_large:
        report.add(check="read-size", agent="claude-code", severity="warn", subject="Read tool",
                   measured=f"{too_large} Read calls refused for size", threshold="0",
                   fix="Grep first, or Read with offset/limit: a refused read costs a turn", saving="medium")
    reads = sum(e["reads"] for e in events)
    average = sum(e["read_chars"] for e in events) // reads if reads else 0
    if average > READ_RESULT_AVG_WARN_CHARS:
        report.add(check="read-size", agent="claude-code", severity="warn", subject="Read tool",
                   measured=f"Read results average {average:,} chars over {reads} reads",
                   threshold=f"≤ {READ_RESULT_AVG_WARN_CHARS:,} chars",
                   fix="read the needed range (offset/limit) after a Grep: whole files stay in context and are "
                       "re-read every turn", saving="medium")
    hooks: dict[str, list[int]] = {}
    for name, (runs, total_ms) in ((n, r) for e in events for n, r in e["hooks"].items()):
        merged = hooks.setdefault(name, [0, 0])
        merged[0], merged[1] = merged[0] + runs, merged[1] + total_ms
    for name, (runs, total_ms) in sorted(hooks.items()):
        if name.split(":")[0] in ONCE_PER_SESSION_HOOK_EVENTS or runs < HOOK_MIN_RUNS:
            continue
        if total_ms / runs >= HOOK_AVG_WARN_MS:
            report.add(check="hook-latency", agent="claude-code", severity="warn", subject=name,
                       measured=f"{total_ms // runs:,} ms on average × {runs} runs ({total_ms / 1000:,.0f} s)",
                       threshold=f"< {HOOK_AVG_WARN_MS} ms",
                       fix="narrow its matcher, add an `if` filter, make it async, or drop it", saving="low")


def median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def outlier_limit(values: list[float]) -> float:
    center = median(values)
    spread = median([abs(v - center) for v in values])
    return max(center + OUTLIER_MAD_FACTOR * 1.4826 * spread, OUTLIER_MEDIAN_FACTOR * center)


OUTLIER_THRESHOLD = f"> max(median + {OUTLIER_MAD_FACTOR}·MAD, {OUTLIER_MEDIAN_FACTOR}× median) of your own sessions"


def check_session_shape(report: Report, agent: str, sessions: list[dict]) -> None:
    if len(sessions) >= OUTLIER_MIN_SESSIONS:
        inputs = [s["input_total"] for s in sessions]
        center = median(inputs)
        limit = outlier_limit(inputs)
        outliers = [s for s in sessions if s["input_total"] > limit]
        if outliers:
            report.add(check="session-outlier", agent=agent, severity="warn",
                       subject=f"{len(outliers)}/{len(sessions)} sessions",
                       measured=f"largest {max(s['input_total'] for s in outliers):,} input tokens; "
                                f"your median {int(center):,}",
                       threshold=OUTLIER_THRESHOLD,
                       fix="open the listed files (sessions.worst): long single sessions are the usual cause; "
                           "split by task and /clear", saving="high")
    skewed = [s for s in sessions if s["output_total"] and s["input_total"] / s["output_total"] > IO_RATIO_WARN]
    if skewed:
        worst = max(s["input_total"] / s["output_total"] for s in skewed)
        report.add(check="io-ratio", agent=agent, severity="info", subject=f"{len(skewed)}/{len(sessions)} sessions",
                   measured=f"up to {worst:,.0f} input tokens per output token",
                   threshold=f"≤ {IO_RATIO_WARN:,}:1",
                   fix="a large context re-read for short answers: trim the context or start fresh", saving="medium")


def check_unused(report: Report, sessions: list[dict], skills: dict, servers: dict) -> None:
    if len(sessions) < USAGE_MIN_SESSIONS:
        return
    tools = {t for s in sessions for t in s["tools_used"]}
    skills_used = {k for s in sessions for k in s["skills_used"]}
    period = f"0 calls in the last {len(sessions)} Claude Code sessions"
    for name in sorted(set(servers.get("claude-code", [])) | set(servers.get("project", []))):
        prefix = "mcp__" + re.sub(r"[^A-Za-z0-9_-]", "_", name) + "__"
        if not any(t.startswith(prefix) for t in tools):
            report.add(check="unused-mcp", agent="claude-code", severity="info", subject=name, measured=period,
                       threshold="used", fix="remove or disable it where it is not needed", saving="medium")
    for name in skills.get("invocable", []):
        if name not in skills_used:
            report.add(check="unused-skill", agent="claude-code", severity="info", subject=name, measured=period,
                       threshold="used", fix="delete it, or mark it manual-only (disable-model-invocation: true) "
                                             "to drop it from the always-on listing", saving="low")


def check_ignore_files(report: Report, roots: list[Path]) -> None:
    if "cursor" not in report.agents:
        return
    for root in roots:
        if not (root / ".cursorignore").exists():
            report.add(check="ignore-noise", agent="cursor", severity="info", subject=str(root / ".cursorignore"),
                       measured="missing", threshold="present",
                       fix="ignore bin/, obj/, node_modules/, lock files and generated code", saving="low")


def run_agnix(report: Report, roots: list[Path]) -> None:
    if not shutil.which("agnix"):
        return
    for root in roots:
        try:
            done = subprocess.run(["agnix", str(root)], capture_output=True, text=True, timeout=AGNIX_TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired) as error:
            report.add(check="agnix", agent="all", severity="info", subject=str(root), measured=f"not run: {error}",
                       threshold="clean", fix="run `agnix` by hand")
            continue
        lines = [line for line in done.stdout.splitlines() if line.strip()]
        if done.returncode:
            report.add(check="agnix", agent="all", severity="warn", subject=str(root),
                       measured=f"exit {done.returncode}, {len(lines)} output lines", threshold="exit 0",
                       fix=f"read `agnix {root}`; `agnix --fix-safe {root}` applies the safe fixes", saving="low")


# ---------- output ----------

SEVERITY_RANK = {"error": 0, "warn": 1, "info": 2}
SAVING_RANK = {"high": 0, "medium": 1, "low": 2}


def ranked(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (SAVING_RANK[f.saving], SEVERITY_RANK[f.severity], f.check))


def first_number(text: str) -> float:
    match = re.search(r"\d[\d,]*", text)
    return float(match.group().replace(",", "")) if match else 0.0


def short(subject: str) -> str:
    parts = Path(subject).parts
    return "/".join(parts[-3:]) if len(parts) > 1 else subject


def grouped(findings: list[Finding]) -> list[Finding]:
    groups: dict[tuple, list[Finding]] = {}
    for finding in findings:
        groups.setdefault((finding.check, finding.agent), []).append(finding)
    rows = []
    for items in groups.values():
        if len(items) <= GROUP_ABOVE:
            rows.extend(items)
            continue
        items.sort(key=lambda f: -first_number(f.measured))
        head = items[0]
        rows.append(Finding(
            check=head.check, agent=head.agent,
            severity=min((f.severity for f in items), key=SEVERITY_RANK.get),
            subject=f"{len(items)} items, worst: " + ", ".join(short(f.subject) for f in items[:3]),
            measured=f"{items[-1].measured} … {head.measured}", threshold=head.threshold, fix=head.fix,
            saving=min((f.saving for f in items), key=SAVING_RANK.get), quality_risk=head.quality_risk))
    return ranked(rows)


def summary_line(report: Report) -> str:
    counts = Counter(f.severity for f in report.findings)
    parts = [f"agents: {', '.join(report.agents) or 'none'}",
             f"{counts['error']} errors, {counts['warn']} warnings, {counts['info']} infos"]
    claude = (report.sessions.get("claude-code") or {}).get("summary")
    if claude:
        parts.append(f"{claude['sessions']} Claude Code sessions: baseline {claude['median_baseline_context']:,} "
                     f"tokens, cache hits {claude['cache_hit_ratio']:.0%}, peak {claude['max_peak_context']:,}, "
                     f"{claude['compactions']} compactions")
    return "**Summary** — " + "; ".join(parts) + "."


def to_markdown(report: Report) -> str:
    lines = ["| # | Saving | Sev | Check | Agent | Subject | Measured | Threshold | Fix | Quality risk |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for i, f in enumerate(grouped(report.findings), 1):
        lines.append(f"| {i} | {f.saving} | {f.severity} | {f.check} | {f.agent} | {f.subject} | "
                     f"{f.measured} | {f.threshold} | {f.fix} | {f.quality_risk} |")
    limits = ("Not parsed: Cursor, Warp, Gemini, Copilot and Claude Desktop histories (SQLite or cloud); "
              "file tokens estimated at 4 chars per token.")
    return summary_line(report) + "\n\n" + "\n".join(lines) + "\n\n" + limits + "\n"


def run(home: Path, roots: list[Path], limit: int) -> Report:
    report = Report(agents=detect_agents(home))
    check_brevity(report, home, roots)
    check_home_agents_md(report, home)
    check_instruction_files(report, roots, home)
    check_instruction_chains(report, roots, home)
    skills = check_skills(report, roots, home)
    servers = check_mcp(report, roots, home)
    check_settings(report, home, roots)
    check_background_calls(report, home, roots)
    check_hooks(report, home, roots)
    check_permissions(report, home, roots, servers)
    check_ignore_files(report, roots)
    run_agnix(report, roots)
    report.sessions = check_sessions(report, home, limit)
    claude_sessions = (report.sessions.get("claude-code") or {}).get("sessions", [])
    check_unused(report, claude_sessions, skills, servers)
    check_subagents(report, home, roots, claude_sessions)
    for agent in report.sessions.values():
        agent.pop("sessions", None)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="*", type=Path, help="repositories to scan for AGENTS.md, skills and .mcp.json")
    parser.add_argument("--home", type=Path, default=HOME)
    parser.add_argument("--sessions", type=int, default=SESSIONS_DEFAULT_LIMIT, help="recent sessions per agent")
    parser.add_argument("--format", choices=("json", "md"), default="json")
    args = parser.parse_args(argv)
    report = run(args.home, [r.resolve() for r in args.roots], args.sessions)
    if args.format == "md":
        print(to_markdown(report))
    else:
        print(json.dumps({"summary": summary_line(report), "agents": report.agents,
                          "rows": [asdict(f) for f in grouped(report.findings)],
                          "findings": [asdict(f) for f in ranked(report.findings)],
                          "sessions": report.sessions}, indent=2))
    return 1 if any(f.severity == "error" for f in report.findings) else 0


if __name__ == "__main__":
    sys.exit(main())
