"""Local-first developer tooling and secret-scan migration contracts."""

from __future__ import annotations

import shutil
import subprocess
import tomllib
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


class DeveloperToolingContractTests(unittest.TestCase):
    def test_developer_tooling_hook_isolates_pyyaml(self) -> None:
        """The Pre-commit environment, not mise's system Python, owns PyYAML."""
        config = yaml.safe_load(
            (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
        hooks = [
            hook
            for repository in config["repos"]
            if repository["repo"] == "local"
            for hook in repository["hooks"]
            if hook["id"] == "developer-tooling-contract"
        ]
        self.assertEqual(len(hooks), 1)
        self.assertEqual(hooks[0]["language"], "python")
        self.assertIn("PyYAML==6.0.5", hooks[0]["additional_dependencies"])

    def test_precommit_manifest_integrity_hook_isolates_pyyaml(self) -> None:
        """Manifest validation must not depend on the caller's mise Python."""
        config = yaml.safe_load(
            (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
        hooks = [
            hook
            for repository in config["repos"]
            if repository["repo"] == "local"
            for hook in repository["hooks"]
            if hook["id"] == "precommit-manifest-integrity"
        ]
        self.assertEqual(len(hooks), 1)
        self.assertEqual(hooks[0]["language"], "python")
        self.assertEqual(
            hooks[0]["entry"], "python scripts/quality/check-precommit-config.py"
        )
        self.assertIn("PyYAML==6.0.5", hooks[0]["additional_dependencies"])

    def test_shellcheck_is_native_and_preserves_source_aware_lint(self) -> None:
        config = yaml.safe_load(
            (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
        self.assertFalse(
            any(
                repo["repo"] == "https://github.com/koalaman/shellcheck-precommit"
                for repo in config["repos"]
            )
        )
        hooks = [
            hook
            for repo in config["repos"]
            if repo["repo"] == "local"
            for hook in repo["hooks"]
            if hook["id"] == "shellcheck"
        ]
        self.assertEqual(len(hooks), 1)
        hook = hooks[0]
        self.assertEqual(hook["language"], "system")
        self.assertEqual(hook["entry"], "shellcheck")
        self.assertEqual(hook["args"], ["-x", "-P", "SCRIPTDIR"])
        self.assertEqual(hook["types"], ["shell"])

    def test_betterleaks_is_the_only_active_precommit_secrets_scanner(self) -> None:
        config = yaml.safe_load(
            (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
        repositories = config["repos"]
        betterleaks = [
            repo
            for repo in repositories
            if repo["repo"] == "https://github.com/betterleaks/betterleaks"
        ]
        self.assertEqual(len(betterleaks), 1)
        self.assertEqual(betterleaks[0]["rev"], "v2.0.0-rc.5")
        hooks = betterleaks[0]["hooks"]
        self.assertEqual(len(hooks), 1)
        self.assertEqual(hooks[0]["id"], "betterleaks")
        self.assertIn("--config=.gitleaks.toml", hooks[0]["args"])
        self.assertFalse(
            any(
                repo["repo"] == "https://github.com/zricethezav/gitleaks"
                or any(hook["id"] == "gitleaks" for hook in repo.get("hooks", []))
                for repo in repositories
            ),
            "Gitleaks must not run alongside Betterleaks in Pre-commit",
        )

    def test_betterleaks_preserves_reviewed_detection_policy(self) -> None:
        legacy_policy = tomllib.loads(
            (ROOT / ".gitleaks.toml").read_text(encoding="utf-8")
        )
        self.assertTrue(legacy_policy["extend"]["useDefault"])
        self.assertTrue(legacy_policy["allowlist"]["regexes"])
        self.assertTrue(legacy_policy["allowlist"]["paths"])
        self.assertTrue(
            any(
                rule["id"] == "generic-api-key"
                for rule in legacy_policy["rules"]
            )
        )

    def test_justfile_coexists_with_makefile_and_mise(self) -> None:
        self.assertTrue((ROOT / "Makefile").is_file())
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        for recipe in (
            "default",
            "hooks",
            "context",
            "preflight",
            "loop",
            "quality",
            "fix",
            "pre-push",
            "publish",
            "quality-gate",
            "tooling-test",
            "secrets",
            "secrets-staged",
            "secrets-history",
            "make-help",
        ):
            with self.subTest(recipe=recipe):
                self.assertRegex(justfile, rf"(?m)^{recipe}:$")

        self.assertIn("mise run agent-context", justfile)
        self.assertIn("mise run agent-preflight", justfile)
        self.assertIn("mise run agent-loop", justfile)
        self.assertIn("mise run agent-quality", justfile)
        self.assertIn("mise run agent-fix", justfile)
        self.assertIn("mise run agent-pre-push", justfile)
        self.assertIn("mise run agent-publish", justfile)
        self.assertIn("make help", justfile)
        self.assertNotIn("make build", justfile)
        self.assertNotIn("docker system prune", justfile)

        mise = tomllib.loads((ROOT / "mise.toml").read_text(encoding="utf-8"))
        self.assertEqual(mise["tools"]["just"], "1.60.0")
        self.assertEqual(mise["tools"]["go"], "1.27.5")
        self.assertEqual(
            mise["tools"]["go:github.com/betterleaks/betterleaks"], "v1.10.1"
        )

        lock = tomllib.loads((ROOT / "mise.lock").read_text(encoding="utf-8"))
        self.assertEqual(lock["tools"]["just"][0]["version"], "1.60.0")
        self.assertEqual(lock["tools"]["go"][0]["version"], "1.27.5")
        self.assertEqual(
            lock["tools"]["go:github.com/betterleaks/betterleaks"][0]["version"],
            "1.10.1",
        )

    def test_ansible_group_caps_core_for_dependabot_resolution(self) -> None:
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        ansible_group = pyproject["dependency-groups"]["ansible"]
        # #541: advisory floor 2.18.18 and minor cap; ansible-playbook-grapher capped
        # core below 2.18.3 and blocked the Dependabot security update, so it stays out.
        self.assertIn("ansible-core>=2.18.18,<2.19", ansible_group)
        self.assertFalse(any(dep.startswith("ansible-playbook-grapher") for dep in ansible_group))

    def test_ruff_config_is_standalone(self) -> None:
        config = tomllib.loads((ROOT / ".ruff.toml").read_text(encoding="utf-8"))

        self.assertNotIn("extend", config)
        self.assertEqual(config["line-length"], 180)
        self.assertIn("F", config["lint"]["select"])
        self.assertIn("S101", config["lint"]["per-file-ignores"]["tests/*"])

    @unittest.skipUnless(shutil.which("just"), "just CLI unavailable")
    def test_justfile_parses_without_running_a_recipe(self) -> None:
        result = subprocess.run(
            ["just", "--list"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("quality", result.stdout)
        self.assertIn("secrets", result.stdout)

    def test_security_control_ownership_stays_explicit_and_blocking(self) -> None:
        production = (
            ROOT / ".github" / "workflows" / "master-security.yml"
        ).read_text(encoding="utf-8")
        codeql = (ROOT / ".github" / "workflows" / "codeql.yml").read_text(
            encoding="utf-8"
        )
        package = (ROOT / "package.json").read_text(encoding="utf-8")

        self.assertIn("AlbanAndrieu/fastapi-sample", production)
        self.assertIn(
            "Playwright: .github/workflows/production-smoke.yml",
            production,
        )
        self.assertIn(
            "OWASP ZAP Web/OpenAPI: .github/workflows/security-zap.yml",
            production,
        )
        self.assertIn(
            "replace them here with continue-on-error, soft-fail wrappers",
            production,
        )
        self.assertNotIn('"playwright"', package.lower())
        self.assertIn("SAST / CodeQL (Python)", codeql)
        self.assertIn("github/codeql-action/analyze@", codeql)
        self.assertNotIn("continue-on-error:", codeql)

    def test_legacy_megalinter_secrets_scanner_remains_disabled(self) -> None:
        config = yaml.safe_load(
            (ROOT / ".mega-linter.yml").read_text(encoding="utf-8")
        )
        self.assertIn("REPOSITORY_GITLEAKS", config["DISABLE_LINTERS"])

    def test_ci_takes_python_and_node_from_mise(self) -> None:
        # Mêmes versions qu'en local : pas de setup-python/setup-node ni de pins pip recopiés.
        for workflow in (ROOT / ".github/workflows").glob("*.yml"):
            text = workflow.read_text(encoding="utf-8")
            self.assertNotIn("actions/setup-python@", text, workflow.name)
            self.assertNotIn("actions/setup-node@", text, workflow.name)
            self.assertNotIn("pip install --disable-pip-version-check --quiet pre-commit", text)
        precommit = (ROOT / ".github/workflows/pre-commit.yml").read_text(encoding="utf-8")
        self.assertIn("jdx/mise-action@", precommit)
        self.assertIn("uv sync --frozen", precommit)
        self.assertIn("install_args: python uv node pre-commit ruff", precommit)
        mise = tomllib.loads((ROOT / "mise.toml").read_text(encoding="utf-8"))
        lock = tomllib.loads((ROOT / "mise.lock").read_text(encoding="utf-8"))
        uv = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
        for tool in ("python", "node", "uv", "pre-commit", "ruff"):
            locked = lock["tools"][tool][0]
            self.assertEqual(mise["tools"][tool], locked["version"])
            self.assertIn(mise["tools"][tool], locked["specifiers"])
        pre_commit = next(pkg for pkg in uv["package"] if pkg["name"] == "pre-commit")
        self.assertEqual(mise["tools"]["pre-commit"], pre_commit["version"])
        gate = (ROOT / "scripts/agent-quality-gate.sh").read_text(encoding="utf-8")
        self.assertLess(
            gate.index('${ROOT}/.venv/bin/pre-commit'),
            gate.index('${DEV_VENV}/bin'),
        )

    def test_biome_leaves_yaml_and_markdown_to_their_contracts(self) -> None:
        # Biome 2.6 formate YAML et Markdown : il réalignait les tableaux de la
        # roadmap, dont le contrat exige des lignes `| Hxx | Px |` compactes.
        import json

        config = json.loads((ROOT / "biome.json").read_text(encoding="utf-8"))
        for language in ("yaml", "markdown"):
            self.assertFalse(config[language]["formatter"]["enabled"], language)


if __name__ == "__main__":
    unittest.main()
