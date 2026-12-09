# Other savings to propose

Not checkable by a script (habits, not settings); the checks that used to be listed here now run in `scripts/audit_agent_usage.py`. Propose only those that apply, each with its quality risk.

| Idea | Saving | Quality risk |
|---|---|---|
| `/clear` (or a new session) between unrelated tasks instead of one long session | high | none |
| Delegate wide searches and log reading to a subagent (its model: check `subagent-model`) | high | low |
| Mark runbook skills manual-only (`disable-model-invocation: true`): they leave the always-on listing | medium | none |
| No timestamps or volatile values in system prompts and hooks: they break the prompt cache | high | none |
| Quiet flags in commands the agents run (`--quiet`, `-q`, `--no-progress`, `| tail -50`) | medium | low |
| Status line showing context size, to notice drift before compaction | low | none |
| Usage history: `ccusage` (Claude Code), `tokscale` (many agents) for trends over weeks | — | none |
