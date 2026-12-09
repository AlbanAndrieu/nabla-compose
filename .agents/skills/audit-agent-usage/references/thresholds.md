# Thresholds

Constants of `scripts/audit_agent_usage.py`. Change both together.

| Check | Warn | Error | Why / source |
|---|---|---|---|
| Instruction file (AGENTS.md, CLAUDE.md, GEMINI.md…) | > 1,500 tokens | > 3,000 tokens | Loaded every turn of every session. Claude Code docs advise CLAUDE.md under ~200 lines (≈ 1,500–2,000 tokens). |
| Instruction chain (AGENTS.md / CLAUDE.md from the root down to a folder) | — | > 15,000 tokens | Always-on budget for instructions loaded on every turn; this check counts only the instruction files, not skills. |
| Codex AGENTS.md chain | > `project_doc_max_bytes` (32 KiB default) | — | Codex silently truncates the deepest file — https://github.com/openai/codex (`config_toml.rs`), checked 2026-12-08. |
| Skill description | > 500 chars (aim 300) | > 1,024 chars | Agent Skills spec max 1,024; warn at 500 to keep the listing short. |
| All skill descriptions of a collection | > 8,000 chars | — | Claude Code skill listing: 1 % of the context window (≈ 2,000 tokens on 200k, `skillListingBudgetFraction`); the least-used are dropped silently — https://code.claude.com/docs/en/skills, checked 2026-12-08. |
| SKILL.md body | > 200 lines | > 500 lines | Keep skills short (< 200); Anthropic skill-creator (< 500). Body only, frontmatter excluded. |
| MCP servers per agent | > 5 | — | Each server adds tool names (with tool search) or full schemas (without). |
| MCP with a CLI equivalent | any | — | A CLI costs no schema and its output can be trimmed (`jq`, `head`). |
| Cache hit ratio | < 80 % | — | No vendor threshold; healthy Claude Code sessions sit > 90 %. |
| Baseline context (first turn) | > 40,000 tokens | — | Paid on every session start and re-read every turn. |
| Cached prefix written again | > 25 % of input | — | Tokens of a prefix already cached that a later turn writes again (cache bust: TTL expiry, model/effort switch, tool list change, compaction). New turns' own writes do not count. |
| Tool result | > 20,000 chars | — | One unbounded `cat`/log/query stays in context for the rest of the session. |
| Same file read in one session | ≥ 3 times | — | Usually avoidable. |
| `autoCompactWindow` | > 400,000 tokens | — | Each turn re-reads the whole context: cost grows with its length. Checked in the user settings and in every project settings file, which override them. |
| Gemini `model.compressionThreshold` | > 0.8 | — | Default 0.5 — https://github.com/google-gemini/gemini-cli `docs/reference/configuration.md`; later compression re-reads a near-full window every turn. |
| Identical tool calls in a row | ≥ 5 | — | Gemini CLI `TOOL_CALL_LOOP_THRESHOLD`; loop guards in Koda, pydantic-deep, sgr-agent. |
| Short prompts (≤ 80 chars) answered without a tool call, in a row | ≥ 5 | — | Google Agent Anomaly Detection "recursive meta-summary" (2026-12-03): "again", "shorter", "another one" rework the last answer instead of a source. |
| Session input vs your own sessions | > max(median + 3·MAD, 3× median), ≥ 5 sessions | — | Google's choice: compare to normal usage, not a fixed cap that flags power users. |
| Input tokens per output token | > 1,000:1 | — | Cached input dominates agent sessions (~300:1 is common); far above it, a big context serves short answers. |
| `promptSuggestionEnabled`, `awaySummaryEnabled` | not `false` | — | Each call re-reads the whole context in the background, for no answer the user asked for. Checked in the user file; a project file turning them back on is reported too. |
| `PreToolUse` / `PostToolUse` hook | no matcher (warn); a Bash matcher without an `if` filter (info) | — | Synchronous hooks on every tool call: even ~100 ms each adds up to hours of waiting a month. |
| `Notification` hook | not `"async": true` | — | Nothing waits for a notification. |
| Hook duration in transcripts (`hook_success.durationMs`), except `SessionStart` / `SessionEnd` | ≥ 1,000 ms average over ≥ 10 runs | — | Flag only clearly slow hooks; per-call hooks of 100–300 ms already add up over a month. |
| `Stop` / `SubagentStop` hook | runs a build or check (`just`, `npm`, `dotnet`, `pytest`, `lefthook`…) without a `git diff --quiet` guard | — | Runs at the end of every turn, even one that only answered. Scripts named by the command are read too. |
| Refused tool calls (permission rule, hook, auto mode) | any (info); a prompt refused ≥ 3 times (warn) | — | A prompt refused 3+ times is a sign the agent got no reason and retried. |
| `permissions.deny` per settings file | > 20 rules (warn); Bash deny rules (info) | — | A deny rule gives no reason, so the agent retries other ways; a long list is the trace of bypass attempts. `Read` rules on generated folders stay recommended (`ignore-noise`). |
| Configured MCP server denied by `mcp__<server>__*` | any | — | Its tools are still offered, so the agent calls them and is refused. |
| `CLAUDE_CODE_SUBAGENT_MODEL` | unset (info); unset and subagents > 15 % of input (warn) | — | Subagents run on the main model by default; a smaller model costs a fraction for searches. |
| Custom agent (`.claude/agents/*.md`) | no `model:` or `model: inherit` | — | It runs on the main model. |
| `Read` refused for size (`MaxFileReadTokenExceededError`, `FileTooLargeError`, "exceeds maximum allowed") | any | — | Each refusal is a wasted turn. |
| `Read` result, average size | > 20,000 chars | — | Same as the tool result threshold: large reads are re-read on every later turn. |
