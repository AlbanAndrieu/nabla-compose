---
name: audit-agent-usage
description: "Audit the AI agents on this machine (any vendor) for token waste — settings, AGENTS.md, skills, MCP, past sessions — and rank fixes by savings. Invoke on 'audit my agents', 'why so many tokens'."
---

# Audit Agent Usage

Find what makes the agents on this machine spend tokens without improving answers, and rank the fixes by savings. Read-only: change nothing until the user picks the fixes. Human documentation: [README.md](README.md).

## Rules

- Everything checkable is checked by the script: never redo by hand what it measures, ranks or groups.
- CLI over MCP: the audit uses only the shell; call no MCP tool for it.
- Never print a secret, a prompt or a session's content: counts, sizes and paths only.
- A fix whose `quality_risk` is not `none` is a trade-off: say so, never apply it without an explicit yes for that fix.
- Thresholds live in [references/thresholds.md](references/thresholds.md); do not invent others.

## Steps

1. **Run** from the repository root (Python with PyYAML, already in the repo `.venv`):

   ```bash
   python3 .agents/skills/audit-agent-usage/scripts/audit_agent_usage.py . --format md
   ```

   `--sessions N` for more history, `--home` for another profile. Exit code 1 means at least one `error`. The output is already ranked by saving, grouped and annotated with the quality risk; it runs `agnix` itself when installed.

2. **Add what no script can read**, only for agents the summary lists:
   - Claude Code: `/context` in a fresh session splits the baseline (system, tools, MCP, memory, skills).
   - Cursor, Warp: user rules and agent settings set in the app UI; ask the user to read them out if needed.
   - Managed settings (claude.ai admin console) can already set `promptSuggestionEnabled`, `awaySummaryEnabled` or `CLAUDE_CODE_SUBAGENT_MODEL`: ask before reporting `background-calls` or `subagent-model` as a gap.

3. **Report**, result first: the script's summary line, then its table unchanged (`# | Saving | Sev | Check | Agent | Subject | Measured | Threshold | Fix | Quality risk`), then the ideas of [references/ideas.md](references/ideas.md) that fit and no check covers, then the script's limits line.

4. **Ask** which fixes to apply (row numbers). Apply only those; a committed file follows the repo's commit rules, a personal setting is shown before and after.
