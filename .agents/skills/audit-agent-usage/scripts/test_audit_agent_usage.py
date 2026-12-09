import io
import json
import sqlite3
from contextlib import closing, redirect_stdout
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import audit_agent_usage as audit  # noqa: E402


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def checks(report) -> set:
    return {f.check for f in report.findings}


class AuditAgentUsageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir(parents=True)
        patcher = mock.patch.object(audit.shutil, "which", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        environment = mock.patch.dict(audit.os.environ, {"CLAUDE_CODE_SUBAGENT_MODEL": ""})
        environment.start()
        self.addCleanup(environment.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_given_no_agent_when_audited_then_only_home_agents_md_is_reported(self):
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual(checks(report), {"home-agents-md"})

    def test_given_default_output_style_when_audited_then_brevity_is_a_warning(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"outputStyle": "default"}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        brevity = [f for f in report.findings if f.check == "brevity"]
        self.assertEqual(brevity[0].severity, "warn")

    def test_given_concise_output_style_when_audited_then_brevity_is_info(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"outputStyle": "Concise"}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.severity for f in report.findings if f.check == "brevity"], ["info"])

    def test_given_no_output_style_when_audited_then_concise_is_recommended(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        brevity = next(f for f in report.findings if f.check == "brevity")
        self.assertIn('"outputStyle": "Concise"', brevity.fix)

    def test_given_a_project_with_a_late_auto_compact_when_audited_then_the_project_file_is_reported(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"autoCompactWindow": 200_000}))
        project = write(self.repo / "apps" / ".claude" / "settings.json", json.dumps({"autoCompactWindow": 500_000}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.subject for f in report.findings if f.check == "auto-compact"], [str(project)])

    def test_given_auto_compact_within_threshold_everywhere_when_audited_then_nothing_is_reported(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"autoCompactWindow": 400_000}))
        write(self.repo / ".claude" / "settings.local.json", json.dumps({"autoCompactWindow": 300_000}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("auto-compact", checks(report))

    def test_given_a_project_overriding_concise_when_audited_then_the_override_is_a_warning(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"outputStyle": "Concise"}))
        write(self.repo / ".claude" / "settings.json", json.dumps({"outputStyle": "Explanatory"}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        warned = [f.subject for f in report.findings if f.check == "brevity" and f.severity == "warn"]
        self.assertEqual(warned, [str(self.repo / ".claude" / "settings.json")])

    def test_given_a_local_setting_when_audited_then_it_wins_over_the_project_one(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"outputStyle": "Concise"}))
        write(self.repo / ".claude" / "settings.json", json.dumps({"outputStyle": "Explanatory"}))
        write(self.repo / ".claude" / "settings.local.json", json.dumps({"outputStyle": "Concise"}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.severity for f in report.findings if f.check == "brevity"], ["info", "info"])

    def test_given_an_agents_md_over_the_error_threshold_when_audited_then_it_is_an_error(self):
        # Given
        write(self.repo / "AGENTS.md", "x" * (audit.INSTRUCTION_FILE_ERROR_TOKENS + 1) * audit.CHARS_PER_TOKEN)
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("error", [f.severity for f in report.findings if f.check == "instruction-size"])

    def test_given_a_long_skill_description_when_audited_then_it_is_reported(self):
        # Given
        write(self.repo / ".agents" / "skills" / "do-thing" / "SKILL.md",
              f'---\nname: do-thing\ndescription: "{"a" * 600}"\n---\nbody\n')
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("skill-description", checks(report))

    def test_given_yaml_typed_frontmatter_values_when_parsed_then_they_are_strings(self):
        # Given
        text = "---\nname: do-thing\ndescription: 2026-12-09\ndisable-model-invocation: true\n---\nbody\n"
        # When
        fields, body, error = audit.parse_frontmatter(text)
        # Then
        self.assertEqual((fields["description"], fields["disable-model-invocation"], body, error),
                         ("2026-12-09", "true", "body\n", None))

    def test_given_an_mcp_server_with_a_cli_equivalent_when_audited_then_cli_is_proposed(self):
        # Given
        write(self.repo / ".mcp.json", json.dumps({"mcpServers": {"github": {}}}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("mcp-to-cli", checks(report))

    def test_given_a_session_with_low_cache_reads_when_audited_then_cache_hit_is_reported(self):
        # Given
        usage = {"input_tokens": 50_000, "cache_read_input_tokens": 1_000, "cache_creation_input_tokens": 1_000,
                 "output_tokens": 10}
        line = json.dumps({"type": "assistant", "message": {"usage": usage, "content": []}})
        write(self.home / ".claude" / "projects" / "p" / "s.jsonl", line + "\n" + line + "\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("cache-hit", checks(report))
        self.assertEqual(report.sessions["claude-code"]["summary"]["turns"], 2)

    def test_given_one_response_logged_as_several_entries_when_audited_then_it_counts_once(self):
        # Given
        given_a_session(self.home, "s", [assistant("m1", text_block()), assistant("m1", tool_block("Read", {"a": 1}))])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual(report.sessions["claude-code"]["summary"]["turns"], 1)

    def test_given_identical_tool_calls_in_a_row_when_audited_then_a_tool_loop_is_reported(self):
        # Given
        calls = [assistant(f"m{i}", tool_block("Bash", {"command": "ls"})) for i in range(audit.TOOL_LOOP_THRESHOLD)]
        given_a_session(self.home, "s", calls)
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("tool-loop", checks(report))

    def test_given_varied_tool_calls_when_audited_then_no_tool_loop_is_reported(self):
        # Given
        calls = [assistant(f"m{i}", tool_block("Bash", {"command": f"ls {i}"})) for i in range(10)]
        given_a_session(self.home, "s", calls)
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("tool-loop", checks(report))

    def test_given_short_redo_prompts_answered_without_a_source_when_audited_then_rework_is_reported(self):
        # Given
        given_a_session(self.home, "s", conversation(["again, shorter"] * audit.REWORK_STREAK_WARN))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("rework", checks(report))

    def test_given_a_plain_question_and_answer_session_when_audited_then_no_rework_is_reported(self):
        # Given
        questions = [f"How does the premium rule {i} apply to fleet contracts with more than ten vehicles registered?"
                     for i in range(audit.REWORK_STREAK_WARN + 1)]
        given_a_session(self.home, "s", conversation(questions))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("rework", checks(report))

    def test_given_a_perfectly_cached_session_when_audited_then_no_cache_rewrite_is_reported(self):
        # Given
        given_a_session(self.home, "s", [cached("m1", read=0, write=10_000), cached("m2", read=10_000, write=10_000),
                                         cached("m3", read=20_000, write=10_000)])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("cache-rewrite", checks(report))

    def test_given_a_session_whose_cached_prefix_is_rewritten_when_audited_then_cache_rewrite_is_reported(self):
        # Given
        given_a_session(self.home, "s", [cached("m1", read=0, write=40_000), cached("m2", read=40_000, write=5_000),
                                         cached("m3", read=0, write=50_000)])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("cache-rewrite", checks(report))

    def test_given_a_block_scalar_description_when_audited_then_its_full_length_is_measured(self):
        # Given
        folded = "\n".join(["  " + "word " * 30] * 5)
        write(self.repo / ".agents" / "skills" / "do-thing" / "SKILL.md",
              f"---\nname: do-thing\ndescription: >-\n{folded}\neffort: low\n---\nbody\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("skill-description", checks(report))

    def test_given_a_frontmatter_yaml_rejects_when_audited_then_its_long_description_is_still_measured(self):
        # Given
        write(self.repo / ".agents" / "skills" / "do-thing" / "SKILL.md",
              f"---\nname: do-thing\ndescription: Use when: {'word ' * 300}\n---\nbody\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("skill-description", checks(report))

    def test_given_a_frontmatter_yaml_rejects_when_audited_then_the_parse_error_is_reported(self):
        # Given
        write(self.repo / ".agents" / "skills" / "do-thing" / "SKILL.md",
              "---\nname: do-thing\ndescription: Use when: asked.\n---\nbody\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("mapping values", " ".join(f.measured for f in report.findings if f.check == "skill-frontmatter"))

    def test_given_a_long_frontmatter_and_a_short_body_when_audited_then_only_the_body_lines_count(self):
        # Given
        sources = "".join(f"  - https://example.org/{i}\n" for i in range(audit.SKILL_BODY_WARN_LINES))
        write(self.repo / ".agents" / "skills" / "do-thing" / "SKILL.md",
              f"---\nname: do-thing\ndescription: \"Do a thing.\"\nsources:\n{sources}---\nbody\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("skill-body", checks(report))

    def test_given_a_subagent_transcript_when_audited_then_its_tokens_and_tools_count(self):
        # Given
        given_a_session(self.home, "s", [assistant("m", text_block(), context=10_000)])
        sub = dict(assistant("x", tool_block("mcp__notion__search", {}), context=30_000), isSidechain=True)
        write(self.home / ".claude" / "projects" / "p" / "s" / "subagents" / "agent-1.jsonl", json.dumps(sub) + "\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        summary = report.sessions["claude-code"]["summary"]
        self.assertEqual((summary["sessions"], summary["input_total"]), (1, 40_000))

    def test_given_an_instruction_chain_over_the_budget_when_audited_then_it_is_an_error(self):
        # Given
        half = "x" * (audit.ALWAYS_ON_BUDGET_TOKENS // 2 + 10) * audit.CHARS_PER_TOKEN
        write(self.repo / "AGENTS.md", half)
        write(self.repo / "app" / "AGENTS.md", half)
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        chains = [f for f in report.findings if f.check == "instruction-chain"]
        self.assertEqual([(f.subject, f.severity) for f in chains], [(str(self.repo / "app" / "AGENTS.md"), "error")])

    def test_given_codex_and_an_agents_md_chain_over_its_byte_limit_when_audited_then_truncation_is_reported(self):
        # Given
        write(self.home / ".codex" / "config.toml", "project_doc_max_bytes = 100\n")
        write(self.repo / "AGENTS.md", "x" * 200)
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        budget = [f for f in report.findings if f.check == "codex-doc-budget"]
        self.assertEqual([f.severity for f in budget], ["warn"])

    def test_given_an_unreadable_opencode_database_when_audited_then_it_is_said(self):
        # Given
        write(self.home / ".local" / "share" / "opencode" / "opencode.db", "not a database")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("sessions-unreadable", checks(report))

    def test_given_one_session_far_above_the_others_when_audited_then_it_is_an_outlier(self):
        # Given
        for i in range(audit.OUTLIER_MIN_SESSIONS):
            given_a_session(self.home, f"s{i}", [assistant("m", tool_block("Read", {"i": i}), context=10_000)])
        given_a_session(self.home, "big", [assistant("m", tool_block("Read", {}), context=5_000_000)])
        # When
        report = audit.run(self.home, [self.repo], 20)
        # Then
        outliers = [f for f in report.findings if f.check == "session-outlier"]
        self.assertIn("1/", outliers[0].subject)

    def test_given_input_far_above_output_when_audited_then_the_ratio_is_reported(self):
        # Given
        given_a_session(self.home, "s", [assistant("m", tool_block("Read", {}), context=audit.IO_RATIO_WARN * 20,
                                                   output=10)])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("io-ratio", checks(report))

    def test_given_many_findings_of_one_check_when_ranked_then_they_are_grouped(self):
        # Given
        for i in range(audit.GROUP_ABOVE + 2):
            write(self.repo / ".agents" / "skills" / f"do-{i}" / "SKILL.md",
                  f'---\nname: do-{i}\ndescription: "{"a" * (600 + i)}"\n---\nbody\n')
        report = audit.run(self.home, [self.repo], 10)
        # When
        rows = audit.grouped(report.findings)
        # Then
        descriptions = [r for r in rows if r.check == "skill-description"]
        self.assertEqual(len(descriptions), 1)
        self.assertIn(f"{audit.GROUP_ABOVE + 2} items", descriptions[0].subject)

    def test_given_a_finding_when_reported_then_it_carries_a_quality_risk(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"effortLevel": "high"}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        effort = next(f for f in report.findings if f.check == "effort")
        self.assertEqual(effort.quality_risk, "medium")

    def test_given_a_configured_mcp_server_never_called_when_audited_then_it_is_unused(self):
        # Given
        write(self.repo / ".mcp.json", json.dumps({"mcpServers": {"notion": {}, "datadog": {}}}))
        calls = [assistant(f"m{i}", tool_block("mcp__datadog__search", {"i": i})) for i in range(3)]
        for i in range(audit.USAGE_MIN_SESSIONS):
            given_a_session(self.home, f"s{i}", calls)
        # When
        report = audit.run(self.home, [self.repo], 50)
        # Then
        unused = [f.subject for f in report.findings if f.check == "unused-mcp"]
        self.assertEqual(unused, ["notion"])

    def test_given_a_skill_never_invoked_when_audited_then_it_is_unused(self):
        # Given
        for name in ("used-one", "never-used"):
            write(self.repo / ".agents" / "skills" / name / "SKILL.md", f'---\nname: {name}\ndescription: "x"\n---\n')
        for i in range(audit.USAGE_MIN_SESSIONS):
            given_a_session(self.home, f"s{i}", [assistant("m", tool_block("Skill", {"skill": "used-one"}))])
        # When
        report = audit.run(self.home, [self.repo], 50)
        # Then
        self.assertEqual([f.subject for f in report.findings if f.check == "unused-skill"], ["never-used"])

    def test_given_too_few_sessions_when_audited_then_nothing_is_called_unused(self):
        # Given
        write(self.repo / ".mcp.json", json.dumps({"mcpServers": {"notion": {}}}))
        given_a_session(self.home, "s", [assistant("m", text_block())])
        # When
        report = audit.run(self.home, [self.repo], 50)
        # Then
        self.assertNotIn("unused-mcp", checks(report))

    def test_given_an_agents_md_naming_a_missing_path_when_audited_then_it_is_stale(self):
        # Given
        write(self.repo / "docs" / "real.md", "x")
        write(self.repo / "AGENTS.md", "See `docs/real.md` and `docs/gone.md`.\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        stale = [f for f in report.findings if f.check == "stale-reference"]
        self.assertEqual(len(stale), 1)
        self.assertIn("docs/gone.md", stale[0].measured)

    def test_given_a_session_start_hook_when_audited_then_its_cache_cost_is_reported(self):
        # Given
        hooks = {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}
        write(self.home / ".claude" / "settings.json", json.dumps({"hooks": hooks}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("session-start-hook", checks(report))

    def test_given_a_repo_without_cursorignore_when_cursor_is_installed_then_it_is_reported(self):
        # Given
        (self.home / ".cursor").mkdir(parents=True)
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("ignore-noise", {f.check for f in report.findings if f.agent == "cursor"})

    def test_given_gemini_settings_when_audited_then_the_compression_threshold_is_reported(self):
        # Given
        write(self.home / ".gemini" / "settings.json", json.dumps({"model": {"compressionThreshold": 0.9}}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("gemini-compression", checks(report))

    def test_given_mcp_servers_of_opencode_antigravity_and_warp_when_audited_then_each_is_listed(self):
        # Given
        write(self.home / ".config" / "opencode" / "opencode.json",
              json.dumps({"mcp": {"servers": {"github": {"type": "local"}}}}))
        write(self.home / ".gemini" / "config" / "mcp_config.json", json.dumps({"mcpServers": {"datadog": {}}}))
        write(self.home / ".warp" / ".mcp.json", json.dumps({"mcpServers": {"notion": {}}}))
        # When
        servers = audit.mcp_configs([self.repo], self.home)
        # Then
        self.assertEqual((servers["opencode"], servers["antigravity"], servers["warp"]),
                         (["github"], ["datadog"], ["notion"]))

    def test_given_opencode_global_rules_when_audited_then_they_count_as_a_global_instruction_file(self):
        # Given
        write(self.home / ".config" / "opencode" / "AGENTS.md", "rules")
        write(self.home / "AGENTS.md", "rules too")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("2 distinct files", [f.measured for f in report.findings if f.check == "home-agents-md"])

    def test_given_an_opencode_database_when_audited_then_its_sessions_are_analysed(self):
        # Given
        given_an_opencode_session(self.home, tokens_input=1_000, cache_read=50_000, cache_write=1_000, output=500)
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        summary = report.sessions["opencode"]["summary"]
        self.assertEqual((summary["sessions"], summary["input_total"]), (1, 52_000))

    def test_given_codex_compacting_late_when_audited_then_it_is_reported(self):
        # Given
        write(self.home / ".codex" / "config.toml", "model_auto_compact_token_limit = 900000\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("auto-compact", {f.check for f in report.findings if f.agent == "codex"})

    def test_given_findings_when_rendered_then_the_report_starts_with_a_summary_line(self):
        # Given
        report = audit.run(self.home, [self.repo], 10)
        # When
        text = audit.to_markdown(report)
        # Then
        self.assertTrue(text.startswith("**Summary**"))


    def test_given_background_calls_left_on_when_audited_then_they_are_reported(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"promptSuggestionEnabled": True}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        background = next(f for f in report.findings if f.check == "background-calls")
        self.assertIn("awaySummaryEnabled", background.measured)

    def test_given_background_calls_turned_off_when_audited_then_nothing_is_reported(self):
        # Given
        write(self.home / ".claude" / "settings.json",
              json.dumps({"promptSuggestionEnabled": False, "awaySummaryEnabled": False}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("background-calls", checks(report))

    def test_given_a_project_turning_background_calls_back_on_when_audited_then_the_project_is_reported(self):
        # Given
        write(self.home / ".claude" / "settings.json",
              json.dumps({"promptSuggestionEnabled": False, "awaySummaryEnabled": False}))
        project = write(self.repo / ".claude" / "settings.json", json.dumps({"awaySummaryEnabled": True}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.subject for f in report.findings if f.check == "background-calls"], [str(project)])

    def test_given_a_tool_hook_without_matcher_when_audited_then_it_runs_on_every_tool(self):
        # Given
        given_hooks(self.repo, "PreToolUse", {"hooks": [command_hook("check.sh")]})
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        scope = [f for f in report.findings if f.check == "hook-scope"]
        self.assertEqual([(f.severity, f.measured) for f in scope], [("warn", "no matcher: runs on every tool call")])

    def test_given_a_bash_hook_without_if_filter_when_audited_then_it_is_reported(self):
        # Given
        given_hooks(self.repo, "PreToolUse", {"matcher": "Bash", "hooks": [command_hook("require-skill.sh")]})
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("require-skill.sh", next(f for f in report.findings if f.check == "hook-scope").subject)

    def test_given_a_bash_hook_with_an_if_filter_when_audited_then_its_scope_is_fine(self):
        # Given
        hook = dict(command_hook("require-skill.sh"), **{"if": "Bash(gh pr create *)"})
        given_hooks(self.repo, "PreToolUse", {"matcher": "Bash", "hooks": [hook]})
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("hook-scope", checks(report))

    def test_given_a_synchronous_notification_hook_when_audited_then_async_is_proposed(self):
        # Given
        given_hooks(self.home, "Notification", {"hooks": [command_hook("notify.sh")]})
        given_hooks(self.repo, "Notification", {"hooks": [dict(command_hook("notify.sh"), **{"async": True})]})
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.subject.split(" ")[0] for f in report.findings if f.check == "hook-async"],
                         [str(self.home / ".claude" / "settings.json")])

    def test_given_a_stop_hook_running_a_build_when_audited_then_it_is_reported(self):
        # Given
        write(self.repo / ".claude" / "hooks" / "on-stop.sh", "#!/bin/sh\njust pre-commit-hooks\n")
        given_hooks(self.repo, "Stop", {"hooks": [command_hook('"$CLAUDE_PROJECT_DIR"/.claude/hooks/on-stop.sh')]})
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("stop-hook", checks(report))

    def test_given_a_stop_hook_skipping_clean_trees_when_audited_then_it_is_fine(self):
        # Given
        given_hooks(self.repo, "Stop", {"hooks": [command_hook("git diff --quiet || just check")]})
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("stop-hook", checks(report))

    def test_given_a_hook_averaging_exactly_1000_ms_when_audited_then_its_latency_is_reported(self):
        # Given
        runs = [hook_run("PostToolUse:Edit", 1_000) for _ in range(audit.HOOK_MIN_RUNS)]
        runs += [hook_run("SessionStart:startup", 5_000) for _ in range(audit.HOOK_MIN_RUNS)]
        given_a_session(self.home, "s", [assistant("m", text_block()), *runs])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.subject for f in report.findings if f.check == "hook-latency"], ["PostToolUse:Edit"])

    def test_given_a_hook_averaging_just_below_1000_ms_when_audited_then_no_latency_is_reported(self):
        # Given
        runs = [hook_run("PostToolUse:Edit", 999) for _ in range(audit.HOOK_MIN_RUNS)]
        given_a_session(self.home, "s", [assistant("m", text_block()), *runs])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("hook-latency", checks(report))

    def test_given_a_prompt_refused_three_times_when_audited_then_refusals_are_a_warning(self):
        # Given
        given_a_session(self.home, "s", [user("open the PR"), assistant("m", text_block()),
                                         refused("PreToolUse:Bash hook error: use the create-pr skill"),
                                         refused("Permission to use Bash with command gh pr create has been denied."),
                                         refused("Permission for this action was denied by the Claude Code auto "
                                                 "mode classifier.")])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        refusals = next(f for f in report.findings if f.check == "refusals")
        self.assertEqual((refusals.severity, refusals.measured),
                         ("warn", "3 refused tool calls (auto mode 1, hook 1, permission rule 1); "
                                  "1 prompts refused ≥ 3 times"))

    def test_given_failed_commands_that_are_not_refusals_when_audited_then_no_refusal_is_reported(self):
        # Given
        given_a_session(self.home, "s", [user("build it"), assistant("m", text_block()),
                                         refused("Exit code 1\nbuild failed")])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertNotIn("refusals", checks(report))

    def test_given_a_long_deny_list_when_audited_then_it_is_reported(self):
        # Given
        rules = [f"Bash(sed * file{i})" for i in range(audit.DENY_RULES_WARN + 1)]
        write(self.repo / ".claude" / "settings.json", json.dumps({"permissions": {"deny": rules}}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.severity for f in report.findings if f.check == "deny-rules"], ["warn"])

    def test_given_bash_deny_rules_when_audited_then_their_missing_reason_is_reported(self):
        # Given
        rules = ["Bash(pnpm *)", "Read(**/bin/**)"]
        write(self.repo / ".claude" / "settings.json", json.dumps({"permissions": {"deny": rules}}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        deny = next(f for f in report.findings if f.check == "deny-rules")
        self.assertEqual((deny.severity, deny.measured), ("info", "1 Bash deny rules, no reason given"))

    def test_given_a_configured_mcp_server_denied_by_a_rule_when_audited_then_it_is_reported(self):
        # Given
        write(self.repo / ".mcp.json", json.dumps({"mcpServers": {"playwright": {}, "notion": {}}}))
        write(self.repo / ".claude" / "settings.json",
              json.dumps({"permissions": {"deny": ["mcp__playwright__*", "mcp__notion__delete_page"]}}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.subject for f in report.findings if f.check == "denied-mcp"], ["playwright"])

    def test_given_no_subagent_model_when_audited_then_subagents_on_the_main_model_are_reported(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({}))
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("CLAUDE_CODE_SUBAGENT_MODEL", next(f for f in report.findings if f.check == "subagent-model").subject)

    def test_given_a_subagent_model_set_when_audited_then_only_custom_agents_without_model_are_reported(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({"env": {"CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}}))
        write(self.repo / ".claude" / "agents" / "reviewer.md", "---\nname: reviewer\nmodel: sonnet\n---\nbody\n")
        bare = write(self.repo / ".claude" / "agents" / "explorer.md", "---\nname: explorer\n---\nbody\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.subject for f in report.findings if f.check == "subagent-model"], [str(bare)])

    def test_given_subagents_taking_most_of_the_input_when_audited_then_their_share_is_a_warning(self):
        # Given
        write(self.home / ".claude" / "settings.json", json.dumps({}))
        given_a_session(self.home, "s", [assistant("m", text_block(), context=10_000)])
        sub = dict(assistant("x", text_block(), context=30_000), isSidechain=True)
        write(self.home / ".claude" / "projects" / "p" / "s" / "subagents" / "agent-1.jsonl", json.dumps(sub) + "\n")
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        subagents = next(f for f in report.findings if f.check == "subagent-model")
        self.assertEqual((subagents.severity, subagents.measured), ("warn", "unset; subagents take 75% of input"))

    def test_given_a_read_refused_for_size_when_audited_then_it_is_reported(self):
        # Given
        given_a_session(self.home, "s", [assistant("m", tool_block("Read", {"file_path": "big.json"}, "r1")),
                                         tool_result("r1", "File content (40000 tokens) exceeds maximum allowed "
                                                           "tokens (25000).")])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertEqual([f.measured for f in report.findings if f.check == "read-size"],
                         ["1 Read calls refused for size"])

    def test_given_large_reads_on_average_when_audited_then_their_average_size_is_reported(self):
        # Given
        given_a_session(self.home, "s", [assistant("m", tool_block("Read", {"file_path": "a.cs"}, "r1")),
                                         tool_result("r1", "x" * (audit.READ_RESULT_AVG_WARN_CHARS + 1))])
        # When
        report = audit.run(self.home, [self.repo], 10)
        # Then
        self.assertIn("average", next(f for f in report.findings if f.check == "read-size").measured)



def text_block() -> dict:
    return {"type": "text", "text": "ok"}


def tool_block(name: str, arguments: dict, block_id: str | None = None) -> dict:
    return {"type": "tool_use", "id": block_id, "name": name, "input": arguments}


def assistant(message_id: str, block: dict, context: int = 10_000, output: int = 100) -> dict:
    usage = {"input_tokens": 0, "cache_read_input_tokens": context, "cache_creation_input_tokens": 0,
             "output_tokens": output}
    return {"type": "assistant", "message": {"id": message_id, "usage": usage, "content": [block]}}


def cached(message_id: str, read: int, write: int) -> dict:
    usage = {"input_tokens": 0, "cache_read_input_tokens": read, "cache_creation_input_tokens": write,
             "output_tokens": 100}
    return {"type": "assistant", "message": {"id": message_id, "usage": usage, "content": [text_block()]}}


def user(text: str) -> dict:
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool_result(block_id: str, text: str, is_error: bool = False) -> dict:
    block = {"type": "tool_result", "tool_use_id": block_id, "content": text, "is_error": is_error}
    return {"type": "user", "message": {"role": "user", "content": [block]}}


def refused(text: str) -> dict:
    return tool_result("t", text, is_error=True)


def hook_run(name: str, duration_ms: int) -> dict:
    return {"type": "attachment", "attachment": {"type": "hook_success", "hookName": name,
                                                 "durationMs": str(duration_ms)}}


def command_hook(command: str) -> dict:
    return {"type": "command", "command": command}


def given_hooks(root: Path, event: str, group: dict) -> None:
    write(root / ".claude" / "settings.json", json.dumps({"hooks": {event: [group]}}))


def conversation(prompts: list[str]) -> list[dict]:
    entries = []
    for i, prompt in enumerate(prompts):
        entries += [user(prompt), assistant(f"m{i}", text_block(), context=10_000 * (i + 1))]
    return entries


def given_a_session(home: Path, name: str, entries: list[dict]) -> None:
    write(home / ".claude" / "projects" / "p" / f"{name}.jsonl", "\n".join(json.dumps(e) for e in entries) + "\n")


def given_an_opencode_session(home: Path, tokens_input: int, cache_read: int, cache_write: int, output: int) -> None:
    path = home / ".local" / "share" / "opencode" / "opencode.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("create table session_v2 (id text, time_updated integer, tokens_input integer, "
                   "tokens_output integer, tokens_reasoning integer, tokens_cache_read integer, "
                   "tokens_cache_write integer)")
        db.execute("insert into session_v2 values ('s', 1, ?, ?, 0, ?, ?)", (tokens_input, output, cache_read, cache_write))
        db.commit()


if __name__ == "__main__":
    unittest.main()
