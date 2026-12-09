# audit-agent-usage

Find what makes the AI coding agents on a machine spend tokens without improving answers, and rank the fixes by savings.

- **Any agent**: Claude Code, Claude Desktop, Codex, Gemini CLI, Antigravity, Cursor, Warp, VS Code / Copilot, Windsurf, opencode.
- **Read-only**: it reports; it changes nothing until you pick the fixes.
- **CLI only**: one Python script (standard library plus PyYAML), no MCP server — the audit itself costs few tokens.

## Run it

From the agent (any runtime that reads `.agents/skills`): *"audit my agents"*, *"why so many tokens"*, or `/audit-agent-usage` in Claude Code.

From a terminal, at the repository root:

```bash
python3 .agents/skills/audit-agent-usage/scripts/audit_agent_usage.py . --format md
```

| Option | Effect |
|---|---|
| `<roots…>` | Repositories to scan for `AGENTS.md`, skills and `.mcp.json` (none: settings and sessions only) |
| `--format md\|json` | Markdown table for people, JSON for agents and scripts (default) |
| `--sessions N` | Recent sessions analysed per agent (default 50) |
| `--home PATH` | Audit another profile |

Exit code `1` when a finding is an `error`, `0` otherwise.

## What it checks

| Area | Check | Finding |
|---|---|---|
| Settings | `brevity` | Short-answer setting off. Claude Code: `outputStyle` must be `Concise`, checked in `~/.claude/settings.json` and in each project (`.claude/settings.local.json` wins over `.claude/settings.json`, which wins over the user file). Codex: `model_verbosity = "low"`. Others: a rule line in their global instructions |
| | `auto-compact`, `effort`, `codex-effort`, `model` | Very late compaction (user file and each project `.claude/settings{,.local}.json`, which override it), high default effort, 1M-context model by default |
| | `session-start-hook` | `SessionStart` / `UserPromptSubmit` hooks: their output enters the cached prefix |
| | `tool-search` | Deferred MCP tool loading off (explicitly, or through a non first-party `ANTHROPIC_BASE_URL`) |
| | `codex-doc-budget`, `gemini-context-files`, `gemini-compression` | Codex `AGENTS.md` truncation limit, Gemini loading two context files, late Gemini compression |
| | `ignore-noise` | No read deny rules for `bin/`, `obj/`, `node_modules/`; no `.cursorignore` |
| | `background-calls` | Claude Code prompt suggestions or away summaries left on: each re-reads the whole context |
| | `hook-scope`, `hook-async`, `stop-hook` | A tool hook with no matcher or no `if` filter on Bash; a synchronous `Notification` hook; a `Stop` hook running a build on every turn |
| | `deny-rules`, `denied-mcp` | A deny list over 20 rules, Bash deny rules that give no reason; a configured MCP server whose tools a deny rule refuses |
| | `subagent-model` | `CLAUDE_CODE_SUBAGENT_MODEL` unset (warn when subagents take over 15 % of input); a custom agent without `model:` |
| Instructions | `home-agents-md` | No `~/AGENTS.md`, or several diverging global instruction files |
| | `instruction-size` | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`… over the token threshold |
| | `instruction-chain`, `codex-doc-budget` | The files loaded from the root down to a folder over 15,000 tokens; Codex `AGENTS.md` chain over `project_doc_max_bytes` |
| | `stale-reference` | A backticked path whose folder exists but the file does not |
| | `agnix` | `agnix` findings, when it is installed |
| Skills | `skill-frontmatter`, `skill-description`, `skill-body`, `skill-listing` | Missing or long descriptions, long bodies, a listing over the per-session budget |
| MCP | `mcp-count`, `mcp-to-cli` | Too many servers; a server with a CLI equivalent (`gh`, `az`, `pup`, `playwright`, `snow`…) |
| Sessions | `cache-hit`, `cache-rewrite` | Prompt cache read too little, or an already-cached prefix written again (cache busting) |
| | `baseline-context` | Context already large on the first turn |
| | `tool-output`, `repeated-reads` | Tool results over 20,000 chars; the same file read 3+ times |
| | `tool-loop` | 5+ identical tool calls in a row |
| | `rework` | 5+ short prompts in a row ("again", "shorter") answered without a tool call |
| | `session-outlier` | A session far above your own usual sessions |
| | `io-ratio` | Over 1,000 input tokens per output token |
| | `refusals` | Tool calls refused by a permission rule, a hook or auto mode; prompts refused 3+ times |
| | `read-size` | `Read` refused for size; `Read` results over 20,000 chars on average |
| | `hook-latency` | A hook averaging 1,000 ms or more (`durationMs` in the transcripts) |
| | `unused-mcp`, `unused-skill` | A configured MCP server or a model-invoked skill with 0 calls in the last 20+ Claude Code sessions, subagents included |
| | `sessions-unreadable` | An agent's session store exists but cannot be read (format change) |

Every threshold, with its reason and source: [references/thresholds.md](references/thresholds.md). Savings that no check can measure (session hygiene, subagents, cache-safe hooks…): [references/ideas.md](references/ideas.md).

## Read the report

The script prints a summary line, then one row per finding, ranked and grouped (more than 3 findings of one check become one row with the count and the worst three). Each finding has a **saving** (`high` / `medium` / `low`, estimated tokens saved per session), a **severity** (`error` / `warn` / `info`), what was measured, the threshold and the fix. and a **quality risk** (`none` / `low` / `medium`). The list is sorted by saving, then severity. The agent adds only what no script can read (`/context`, app-only settings) and asks which fixes to apply.

A fix that trades quality for tokens (lower effort, smaller window, cheaper model) is never applied by default.

## Compatibility

The skill lives in `.agents/skills/`, which every supported runtime reads. Claude Code reads it through the `.claude/skills` link.

| Agent | Finds the skill | Settings audited | MCP config read | Global rules read | Sessions analysed |
|---|---|---|---|---|---|
| Claude Code | `.claude/skills` link | `~/.claude/settings.json`, project `.claude/settings{,.local}.json` | `~/.claude.json`, `.mcp.json` | `~/.claude/CLAUDE.md` | `~/.claude/projects/*/*.jsonl` |
| Codex | `.agents/skills` | `~/.codex/config.toml` (verbosity, effort, auto-compact, doc budget) | `[mcp_servers]` | `~/.codex/AGENTS.md`, `AGENTS.override.md` | `~/.codex/sessions/**/rollout-*.jsonl` |
| opencode | `.agents/skills` | — | `~/.config/opencode/opencode.json[c]` → `mcp` | `~/.config/opencode/AGENTS.md` | `~/.local/share/opencode/opencode.db` (`session_v2`) |
| Cursor | `.agents/skills` | `.cursorignore` present | `~/.cursor/mcp.json`, `.cursor/mcp.json` | User Rules are in the app UI only | not parsed (SQLite, undocumented) |
| Antigravity | `.agents/skills` | — | `~/.gemini/config/mcp_config.json` (and the older `~/.gemini/antigravity/`) | `~/.gemini/GEMINI.md` | not parsed (protobuf) |
| Warp | `.agents/skills` | — | `~/.warp/.mcp.json`, `~/.warp_cli/.mcp.json` | `~/.agents/AGENTS.md`; Global Rules are in the cloud | not parsed (SQLite, undocumented) |
| Gemini CLI, Copilot, Claude Desktop, Windsurf | — | Gemini `settings.json` | their MCP file | `~/.gemini/GEMINI.md` | not parsed |

It prints counts, sizes and paths only — never a prompt, an answer or a secret.

**Session metrics**: one Claude Code API response is logged as several lines sharing a `message.id`; the script counts it once. Subagent transcripts (`<session>/subagents/*.jsonl`) add to their session's tokens and tools. Cache hit ratio = cache read ÷ (input + cache read + cache write), weighted by session input. File tokens are estimated at 4 characters per token.

## Prior art

| Tool | Scope | Relation |
|---|---|---|
| [Google Agent Anomaly Detection](https://developers.googleblog.com/catch-token-misuse-with-agent-anomaly-detection/) | ADK agents in production, cloud | Source of the loop, rework and outlier checks: compare to normal usage, not a fixed cap |
| [Gemini CLI loop detection](https://docs.rs/koda-core/0.3.2/src/koda_core/loop_guard.rs.html) | Gemini CLI runtime | Source of the 5-identical-calls threshold |
| [agnix](https://github.com/agent-sh/agnix) | Cross-vendor agent file linter, CLI | Complementary: the skill merges its findings when installed |
| [Token Optimizer](https://skills.sh/alexgreensh/token-optimizer/token-optimizer), [audit-agent-overhead](https://tessl.io/registry/skills/github/belchman/claude-skills/audit-agent-overhead) | Claude Code only | Same goal, single vendor |
| [ccusage](https://npmjs.com/package/ccusage), [tokscale](https://github.com/junhoyeo/tokscale) | Usage history | Trends over weeks; no configuration audit |

## Extend it

Rule: whatever can be checked deterministically is checked by the script, never by the agent.

1. Write the failing test in `scripts/test_audit_agent_usage.py` (Given / When / Then).
2. Add the threshold as a named constant at the top of `scripts/audit_agent_usage.py`, and the check as a function that calls `report.add(...)`.
3. Add its row to [references/thresholds.md](references/thresholds.md) with the source, and to the table above.
4. Commit: the `audit-agent-usage-tests` pre-commit hook runs the tests.

A new agent: add its paths to `detect_agents`, its settings to `check_brevity` / `check_settings`, its MCP config to `mcp_configs`, and a session parser next to `analyse_codex_session`.
