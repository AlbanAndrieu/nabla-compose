from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAGGER = ROOT / "dagger.toml"
PACKAGE = ROOT / "package.json"
PACKAGE_LOCK = ROOT / "package-lock.json"
PRECOMMIT = ROOT / ".pre-commit-config.yaml"
MISE = ROOT / "mise.toml"
MISE_LOCK = ROOT / "mise.lock"
JUST = ROOT / "justfile"
ROADMAP = ROOT / "docs" / "roadmap.md"
ROADMAP_ARCHIVE = ROOT / "docs" / "archive" / "roadmap-through-2026-10-24.md"
SKILL = ROOT / ".agents" / "skills" / "local-first-quality" / "SKILL.md"
ADVANCED_DIAGNOSTICS = SKILL.parent / "references" / "advanced-diagnostics.md"
TASK_CONTEXT = ROOT / "scripts" / "agent-task-context.py"

DAGGER_STABLE = "0.21.12"
DAGGER_BETA = "v1.0.0-beta.15"
HYPERFINE = "2.0.0"
BIOME_VERSION = "2.6.11"
BIOME_BASE_IMAGE = (
    "node:25-alpine@sha256:"
    "f4769ca6eeb6ebbd15eb9c8233afed856e437b75f486f7fccaa81d7c8ad56007"
)
SHELLCHECK_SOURCE = (
    "github.com/dagger/shellcheck@"
    "756497171e9185db48dc7961649f466b4003cfa9"
)
BIOME_SOURCE = (
    "github.com/dagger/biomejs@"
    "03db7bbf81087918657205c1eace20dfff7e29b3"
)


def test_dagger_workspace_is_bounded_and_secret_safe() -> None:
    config = tomllib.loads(DAGGER.read_text(encoding="utf-8"))

    assert config["defaults_from_dotenv"] is False
    assert config["check-generated"] is False
    assert config["modules"]["shellcheck"]["source"] == SHELLCHECK_SOURCE
    assert config["modules"]["biomejs"]["source"] == BIOME_SOURCE
    shellcheck_exclude = set(
        config["modules"]["shellcheck"]["settings"]["exclude"]
    )
    assert shellcheck_exclude == {
        "biscuitcutter.sh",
        "build.sh",
        "scripts/run-wicked.sh",
        "tests/",
    }

    precommit = PRECOMMIT.read_text(encoding="utf-8")
    for native_exclusion in (
        r"biscuitcutter\.sh",
        r"build\.sh",
        r"scripts/run-wicked\.sh",
        r"tests/.*",
    ):
        assert native_exclusion in precommit
    assert (
        config["modules"]["biomejs"]["settings"]["baseImageAddress"]
        == BIOME_BASE_IMAGE
    )
    assert config["modules"]["biomejs"]["settings"]["packageManager"] == "npm"
    assert config["modules"]["biomejs"]["settings"]["installFlags"] == [
        "--ignore-scripts"
    ]

    sources = [module["source"] for module in config["modules"].values()]
    assert all(re.search(r"@[0-9a-f]{40}$", source) for source in sources)
    assert "pytest" not in config["modules"]
    assert "ruff" not in config["modules"]

    ignored = set(config["ignore"])
    for sensitive_or_heavy in (
        ".env",
        ".env.*",
        ".git/",
        ".ssh/",
        ".talos/",
        ".direnv/",
        ".venv/",
        "node_modules/",
        "reports/",
        "sentry/",
    ):
        assert sensitive_or_heavy in ignored


def test_biome_dependency_matches_native_and_dagger_paths() -> None:
    package = json.loads(PACKAGE.read_text(encoding="utf-8"))
    lock = json.loads(PACKAGE_LOCK.read_text(encoding="utf-8"))

    assert package["devDependencies"]["@biomejs/biome"] == BIOME_VERSION
    precommit = PRECOMMIT.read_text(encoding="utf-8")
    assert f'additional_dependencies: ["@biomejs/biome@{BIOME_VERSION}"]' in precommit
    assert lock["packages"][""]["devDependencies"]["@biomejs/biome"] == BIOME_VERSION

    biome = lock["packages"]["node_modules/@biomejs/biome"]
    assert biome["version"] == BIOME_VERSION
    assert biome["dev"] is True
    assert set(biome["optionalDependencies"].values()) == {BIOME_VERSION}

    platform_entries = [
        key
        for key in lock["packages"]
        if key.startswith("node_modules/@biomejs/cli-")
    ]
    assert len(platform_entries) == 10
    assert all(lock["packages"][key]["version"] == BIOME_VERSION for key in platform_entries)


def test_dagger_cli_and_beta_workspace_are_explicitly_pinned() -> None:
    mise = MISE.read_text(encoding="utf-8")
    lock = tomllib.loads(MISE_LOCK.read_text(encoding="utf-8"))

    assert f'dagger = "{DAGGER_STABLE}"' in mise
    assert f'DAGGER_WORKSPACE_RELEASE = "{DAGGER_BETA}"' in mise
    assert (
        'dagger --x-release="${DAGGER_WORKSPACE_RELEASE}" '
        "workspace update --no-generate"
        in mise
    )
    assert 'dagger --x-release="${DAGGER_WORKSPACE_RELEASE}" check -l' in mise
    assert (
        'dagger --x-release="${DAGGER_WORKSPACE_RELEASE}" check --no-generate'
        in mise
    )
    assert mise.count(DAGGER_BETA) == 1

    dagger_lock = lock["tools"]["dagger"][0]
    assert dagger_lock["version"] == DAGGER_STABLE
    assert dagger_lock["backend"] == "aqua:dagger/dagger"
    assert dagger_lock["specifiers"] == [DAGGER_STABLE]

    hyperfine_lock = lock["tools"]["hyperfine"][0]
    assert hyperfine_lock["version"] == HYPERFINE
    assert hyperfine_lock["backend"] == "aqua:sharkdp/hyperfine"
    assert hyperfine_lock["specifiers"] == [HYPERFINE]
    assert f'hyperfine = "{HYPERFINE}"' in mise


def test_just_keeps_dagger_poc_separate_from_publication_gate() -> None:
    just = JUST.read_text(encoding="utf-8")

    assert "\ndagger-sync:\n    mise run dagger-sync\n" in just
    assert "\ndagger-list:\n    mise run dagger-list\n" in just
    assert "\ndagger-poc:\n    mise run dagger-poc\n" in just
    assert "\ndagger-native-parity:\n    mise run dagger-native-parity\n" in just
    assert "\ndagger-bench:\n    mise run dagger-bench\n" in just
    assert "\npre-push:\n    mise run agent-pre-push\n" in just
    assert "dagger-poc:\n    mise run agent-pre-push" not in just


def test_dagger_requires_reviewed_lock_before_execution() -> None:
    mise = MISE.read_text(encoding="utf-8")

    assert mise.count('test -f dagger.lock || { echo "dagger.lock missing; run: just dagger-sync"; exit 2; }') >= 3
    assert "dagger workspace update did not create dagger.lock" in mise
    assert "git diff -- dagger.lock" in mise
    assert "pre-commit run shellcheck --all-files" in mise
    assert "node_modules/.bin/biome check" in mise
    assert "pinned Biome missing; run: npm ci --ignore-scripts" in mise
    assert "hyperfine --warmup 1 --runs 3" in mise
    assert "'just dagger-native-parity'" in mise
    assert "'just dagger-poc'" in mise
    assert "dagger cache" not in mise
    assert "docker system prune" not in mise


def test_dagger_remains_experimental_until_parity_is_proven() -> None:
    roadmap = ROADMAP.read_text(encoding="utf-8")
    archived_roadmap = ROADMAP_ARCHIVE.read_text(encoding="utf-8")
    skill = SKILL.read_text(encoding="utf-8")
    advanced_diagnostics = ADVANCED_DIAGNOSTICS.read_text(encoding="utf-8")
    normalized_diagnostics = " ".join(advanced_diagnostics.split())

    assert "archive/roadmap-through-2026-10-24.md" in roadmap
    assert "advanced-diagnostics.md" in skill

    for expected in (
        "ShellCheck + Biome",
        "Pytest",
        "root Python project marker",
        "just dagger-sync",
        "just dagger-list",
        "just dagger-poc",
        "just dagger-native-parity",
        "just dagger-bench",
        "agent-pre-push",
        "v1.0.0-beta.15",
        "DAGGER_WORKSPACE_RELEASE",
    ):
        assert expected in archived_roadmap

    assert "Experimental Dagger PoC" in normalized_diagnostics
    assert "just dagger-sync" in normalized_diagnostics
    assert "just dagger-list" in normalized_diagnostics
    assert "just dagger-poc" in normalized_diagnostics
    assert "does not replace the canonical publication gate" in normalized_diagnostics
    assert "L1" in normalized_diagnostics
    assert "explicit Dagger `Secret` input" in normalized_diagnostics
    assert "this PoC never uses them as Dagger module" in normalized_diagnostics


def test_dagger_changes_route_to_local_first_and_current_docs_skills() -> None:
    context = TASK_CONTEXT.read_text(encoding="utf-8")

    assert '"dagger.toml"' in context
    assert 'skills.add("local-first-quality")' in context
    assert 'skills.add("context7-docs")' in context
