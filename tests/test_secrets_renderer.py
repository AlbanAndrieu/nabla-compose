from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
from unittest import TestCase, main, mock

from tests.git_test_env import sanitized_git_environment

ROOT = Path(__file__).parents[1]
MODULE_PATH = ROOT / "scripts" / "secrets" / "render_from_bitwarden.py"
SPEC = importlib.util.spec_from_file_location("render_from_bitwarden", MODULE_PATH)
assert SPEC and SPEC.loader
renderer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(renderer)

IMPORT_PATH = ROOT / "scripts" / "secrets" / "import_env_to_bitwarden.py"
IMPORT_SPEC = importlib.util.spec_from_file_location("import_env_to_bitwarden", IMPORT_PATH)
assert IMPORT_SPEC and IMPORT_SPEC.loader
with mock.patch.dict("sys.modules", {"render_from_bitwarden": renderer}):
    importer = importlib.util.module_from_spec(IMPORT_SPEC)
    IMPORT_SPEC.loader.exec_module(importer)


class SecretsRendererTests(TestCase):
    def test_repository_manifest_is_metadata_only_and_valid(self) -> None:
        manifest_path = ROOT / "config" / "secrets" / "manifest.json"
        manifest = renderer.load_manifest(manifest_path)

        self.assertEqual(manifest["schemaVersion"], 1)
        self.assertEqual(manifest["folder"]["name"], "TrueNAS")
        self.assertEqual(
            manifest["folder"]["id"],
            "44a92b83-2762-4fa5-a238-f84396fd26f9",
        )
        managed_apps = {item["app"] for item in manifest["items"]}
        required_apps = {
            "infrastructure-bootstrap",
            "truenas-csi",
            "nexus-infrastructure",
            "mcp-grafana",
            "pfsense-observability",
            "n8n",
            "2fauth",
            "scanopy",
            "joplin",
            "autokuma",
            "cyberbro",
            "plumber",
            "netbox",
            "dependency-track",
            "defectdojo",
            "neo4j",
            "cartography",
            "scorecard",
            "dsomm",
        }
        self.assertTrue(
            required_apps <= managed_apps,
            f"missing required manifest apps: {sorted(required_apps - managed_apps)}",
        )
        serialized = json.dumps(manifest)
        self.assertNotIn('"value"', serialized)
        self.assertNotIn('"secretValue"', serialized)

    def test_manifest_json_schema_preserves_secret_source_contract(self) -> None:
        schema = json.loads(renderer.MANIFEST_SCHEMA.read_text(encoding="utf-8"))
        renderer.Draft202012Validator.check_schema(schema)

        manifest = {
            "schemaVersion": 1,
            "server": "https://vaultwarden.example.test",
            "folder": {"name": "TrueNAS", "id": "folder-id"},
            "items": [
                {
                    "app": "demo",
                    "item": "nabla/prod/demo",
                    "secrets": [
                        {"env": "LOGIN_TOKEN", "source": "login.password"},
                    ],
                }
            ],
        }
        renderer.validate_manifest(manifest)

        manifest["items"][0]["secrets"][0]["value"] = "must-never-live-here"
        with self.assertRaises(renderer.SecretsError):
            renderer.validate_manifest(manifest)

    def test_manifest_json_schema_rejects_non_https_server(self) -> None:
        manifest = {
            "schemaVersion": 1,
            "server": "http://vaultwarden.example.test",
            "folder": {"name": "TrueNAS", "id": "folder-id"},
            "items": [
                {
                    "app": "demo",
                    "item": "nabla/prod/demo",
                    "secrets": [{"env": "TOKEN", "field": "TOKEN"}],
                }
            ],
        }

        with self.assertRaises(renderer.SecretsError):
            renderer.validate_manifest(manifest)

    def test_infrastructure_truenas_key_is_namespaced(self) -> None:
        manifest = renderer.load_manifest(ROOT / "config" / "secrets" / "manifest.json")
        infra = next(
            item for item in manifest["items"]
            if item["app"] == "infrastructure-bootstrap"
        )
        by_env = {secret["env"]: secret for secret in infra["secrets"]}

        self.assertIn("TRUENAS_INFRA_API_KEY", by_env)
        self.assertNotIn("TRUENAS_API_KEY", by_env)
        self.assertEqual(
            by_env["TRUENAS_INFRA_API_KEY"]["importEnv"],
            "TRUENAS_INFRA_API_KEY",
        )

    def test_manifest_allows_same_target_env_in_different_apps(self) -> None:
        manifest = {
            "schemaVersion": 1,
            "server": "https://vaultwarden.example.test",
            "folder": {"name": "TrueNAS", "id": "folder-id"},
            "items": [
                {
                    "app": "one",
                    "item": "one",
                    "secrets": [
                        {
                            "env": "POSTGRES_PASSWORD",
                            "importEnv": "ONE_POSTGRES_PASSWORD",
                            "field": "POSTGRES_PASSWORD",
                        }
                    ],
                },
                {
                    "app": "two",
                    "item": "two",
                    "secrets": [
                        {
                            "env": "POSTGRES_PASSWORD",
                            "importEnv": "TWO_POSTGRES_PASSWORD",
                            "field": "POSTGRES_PASSWORD",
                        }
                    ],
                },
            ],
        }

        renderer.validate_manifest(manifest)

    def test_manifest_rejects_duplicate_import_environment_variables(self) -> None:
        manifest = {
            "schemaVersion": 1,
            "server": "https://vaultwarden.example.test",
            "folder": {"name": "TrueNAS", "id": "folder-id"},
            "items": [
                {
                    "app": "one",
                    "item": "one",
                    "secrets": [
                        {
                            "env": "ONE_TOKEN",
                            "importEnv": "SHARED_SOURCE_TOKEN",
                            "field": "TOKEN",
                        }
                    ],
                },
                {
                    "app": "two",
                    "item": "two",
                    "secrets": [
                        {
                            "env": "TWO_TOKEN",
                            "importEnv": "SHARED_SOURCE_TOKEN",
                            "field": "TOKEN",
                        }
                    ],
                },
            ],
        }

        with self.assertRaises(renderer.SecretsError):
            renderer.validate_manifest(manifest)

    def test_repository_manifest_import_names_are_globally_unique(self) -> None:
        """Shared provider keys must not silently cross app import boundaries."""
        manifest = renderer.load_manifest(ROOT / "config" / "secrets" / "manifest.json")
        owners: dict[str, str] = {}
        by_app = {entry["app"]: entry for entry in manifest["items"]}
        for entry in manifest["items"]:
            for secret in entry["secrets"]:
                name = secret.get("importEnv", secret["env"])
                self.assertNotIn(name, owners, f"{name} shared by {owners.get(name)} and {entry['app']}")
                owners[name] = entry["app"]

        def source(app: str, env: str) -> str:
            secret = next(
                s for s in by_app[app]["secrets"] if s["env"] == env
            )
            return secret.get("importEnv", secret["env"])

        self.assertEqual(source("openrag", "OPENSEARCH_PASSWORD"), "OPENRAG_OPENSEARCH_PASSWORD")
        self.assertEqual(source("opensearch", "OPENSEARCH_PASSWORD"), "OPENSEARCH_PASSWORD")
        self.assertEqual(source("openrag", "LITELLM_IDE_API_KEY"), "OPENRAG_LITELLM_IDE_API_KEY")
        self.assertEqual(source("litellm", "LITELLM_IDE_API_KEY"), "LITELLM_IDE_API_KEY")
        self.assertEqual(source("karakeep", "KARAKEEP_OPENAI_API_KEY"), "KARAKEEP_OPENAI_API_KEY")
        self.assertEqual(source("litellm", "OPENAI_API_KEY"), "OPENAI_API_KEY")

    def test_dotenv_literal_disables_compose_interpolation(self) -> None:
        self.assertEqual(renderer.dotenv_literal("a$B${C}"), "'a$B${C}'")
        self.assertEqual(renderer.dotenv_literal("let's\\go"), "'let\\'s\\\\go'")

    def test_dotenv_literal_adds_no_needless_quotes(self) -> None:
        self.assertEqual(renderer.dotenv_literal("sk-AbC_1.2/x:y@z+w=,%"), "sk-AbC_1.2/x:y@z+w=,%")
        self.assertEqual(renderer.dotenv_literal("two words"), "'two words'")
        self.assertEqual(renderer.dotenv_literal(""), "''")

    def test_extract_secret_requires_exact_field(self) -> None:
        item = {
            "name": "nabla/prod/app",
            "fields": [
                {"name": "TOKEN", "value": "first"},
                {"name": "TOKEN", "value": "second"},
            ],
        }

        with self.assertRaises(renderer.SecretsError):
            renderer.extract_secret(item, {"env": "TOKEN", "field": "TOKEN"})

    def test_render_app_is_atomic_and_mode_0600(self) -> None:
        app_spec = {
            "app": "example",
            "item": "nabla/prod/example",
            "secrets": [
                {
                    "env": "EXAMPLE_TOKEN",
                    "field": "TOKEN",
                    "rotation": "preserve",
                }
            ],
        }
        item = {
            "name": "nabla/prod/example",
            "fields": [{"name": "TOKEN", "value": "abc$123"}],
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "runtime-secrets"
            target = renderer.render_app(
                app_spec=app_spec,
                item=item,
                output_dir=output_dir,
            )

            self.assertEqual(
                target.read_text(encoding="utf-8").splitlines()[-1],
                "EXAMPLE_TOKEN='abc$123'",
            )
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(output_dir.stat().st_mode), 0o700)

    def test_existing_output_directory_permissions_are_preserved(self) -> None:
        app_spec = {
            "app": "example",
            "item": "nabla/prod/example",
            "secrets": [{"env": "EXAMPLE_TOKEN", "field": "TOKEN"}],
        }
        item = {
            "name": "nabla/prod/example",
            "fields": [{"name": "TOKEN", "value": "secret"}],
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "shared-output"
            output_dir.mkdir(mode=0o755)
            output_dir.chmod(0o755)
            target = renderer.write_env_file(
                app_spec=app_spec,
                item=item,
                target=output_dir / "example.env.secrets",
            )

            self.assertEqual(stat.S_IMODE(output_dir.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

    def test_git_trackable_output_is_rejected(self) -> None:
        app_spec = {
            "app": "example",
            "item": "nabla/prod/example",
            "secrets": [{"env": "EXAMPLE_TOKEN", "field": "TOKEN"}],
        }
        item = {
            "name": "nabla/prod/example",
            "fields": [{"name": "TOKEN", "value": "secret"}],
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            repo = Path(temp_dir) / "repo"
            repo.mkdir()
            renderer.subprocess.run(
                ["git", "init", "-q", str(repo)],
                check=True,
                capture_output=True,
                text=True,
                env=sanitized_git_environment(),
            )
            target = repo / "cyberbro.env.secrets"

            with self.assertRaisesRegex(renderer.SecretsError, "Git-trackable path"):
                renderer.write_env_file(
                    app_spec=app_spec,
                    item=item,
                    target=target,
                )

            self.assertFalse(target.exists())

    def test_git_ignored_output_is_allowed(self) -> None:
        app_spec = {
            "app": "example",
            "item": "nabla/prod/example",
            "secrets": [{"env": "EXAMPLE_TOKEN", "field": "TOKEN"}],
        }
        item = {
            "name": "nabla/prod/example",
            "fields": [{"name": "TOKEN", "value": "secret"}],
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            repo = Path(temp_dir) / "repo"
            repo.mkdir()
            renderer.subprocess.run(
                ["git", "init", "-q", str(repo)],
                check=True,
                capture_output=True,
                text=True,
                env=sanitized_git_environment(),
            )
            (repo / ".gitignore").write_text(".env.secrets\n", encoding="utf-8")
            target = repo / ".env.secrets"

            rendered = renderer.write_env_file(
                app_spec=app_spec,
                item=item,
                target=target,
            )

            self.assertEqual(rendered, target)
            self.assertTrue(target.exists())
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

    def test_multiline_secret_is_rejected(self) -> None:
        item = {
            "name": "nabla/prod/app",
            "fields": [{"name": "TOKEN", "value": "line1\nline2"}],
        }

        with self.assertRaises(renderer.SecretsError):
            renderer.extract_secret(item, {"env": "TOKEN", "field": "TOKEN"})

    @mock.patch.object(renderer.subprocess, "run")
    def test_bw_session_is_passed_in_environment_not_argv(self, run: mock.Mock) -> None:
        run.return_value.stdout = "ok\n"
        client = renderer.BitwardenClient(
            session="session-secret",
            server="https://vaultwarden.example.test",
        )

        client._run("sync", with_session=True)

        command = run.call_args.args[0]
        child_env = run.call_args.kwargs["env"]
        self.assertEqual(command, ["bw", "sync"])
        self.assertNotIn("session-secret", command)
        self.assertEqual(child_env["BW_SESSION"], "session-secret")

    @mock.patch.object(renderer.subprocess, "run")
    def test_bw_metadata_call_does_not_inherit_session(self, run: mock.Mock) -> None:
        run.return_value.stdout = "https://vaultwarden.example.test"
        client = renderer.BitwardenClient(
            session="operator-session", server="https://vaultwarden.example.test",
        )
        with mock.patch.dict(os.environ, {"BW_SESSION": "ambient-session"}):
            client._run("config", "server")
        self.assertNotIn("BW_SESSION", run.call_args.kwargs["env"])
        self.assertEqual(run.call_args.kwargs["timeout"], 60)

    @mock.patch.object(renderer.subprocess, "run")
    def test_bw_failure_does_not_repeat_sensitive_stderr(self, run: mock.Mock) -> None:
        failure = renderer.subprocess.CalledProcessError(
            14, ["bw", "list", "items"],
            output="login.password=PRIVATE",
            stderr="SECRET_URL=https://secret PRIVATE_BW_SESSION",
        )
        run.side_effect = failure
        client = renderer.BitwardenClient(
            session="operator-session", server="https://vaultwarden.example.test",
        )
        with self.assertRaises(renderer.SecretsError) as caught:
            client._run("list", "items", with_session=True)
        self.assertEqual(str(caught.exception), "Bitwarden CLI list failed; exit=14")
        self.assertNotIn("PRIVATE", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    @mock.patch.object(renderer.subprocess, "run")
    def test_bw_timeout_returns_sanitized_status(self, run: mock.Mock) -> None:
        run.side_effect = renderer.subprocess.TimeoutExpired(
            ["bw", "sync"], 60, output="PASSWORD=PRIVATE", stderr="PRIVATE",
        )
        client = renderer.BitwardenClient(
            session="operator-session", server="https://vaultwarden.example.test",
        )
        with self.assertRaises(renderer.SecretsError) as caught:
            client._run("sync", with_session=True)
        self.assertEqual(str(caught.exception), "Bitwarden CLI sync timed out")
        self.assertIsNone(caught.exception.__cause__)

    @mock.patch.object(renderer.subprocess, "run")
    def test_item_lookup_is_scoped_to_folder(self, run: mock.Mock) -> None:
        run.return_value.stdout = json.dumps(
            [{"name": "TOKEN", "folderId": "folder-id", "login": {"password": "x"}}]
        )
        client = renderer.BitwardenClient(
            session="session-secret",
            server="https://vaultwarden.example.test",
        )

        client.get_exact_item("TOKEN", "folder-id")
        command = run.call_args.args[0]
        self.assertEqual(
            command,
            ["bw", "list", "items", "--search", "TOKEN", "--folderid", "folder-id"],
        )

    def test_importer_reads_current_environment_without_parsing_shell_files(self) -> None:
        app_spec = {
            "app": "example",
            "item": "example",
            "secrets": [
                {
                    "env": "TARGET_TOKEN",
                    "importEnv": "LEGACY_EXPORTED_TOKEN",
                    "field": "TOKEN",
                }
            ],
        }
        with mock.patch.dict(os.environ, {"LEGACY_EXPORTED_TOKEN": "secret-value"}, clear=False):
            values = importer.collect_values(app_spec)
        self.assertEqual(values, {"TARGET_TOKEN": "secret-value"})

    def test_importer_defaults_missing_allow_empty_source_to_empty_string(self) -> None:
        app_spec = {
            "app": "example",
            "item": "example",
            "secrets": [
                {
                    "env": "OPTIONAL_TOKEN",
                    "importEnv": "OPTIONAL_SOURCE_TOKEN",
                    "field": "OPTIONAL_TOKEN",
                    "allowEmpty": True,
                }
            ],
        }
        with mock.patch.dict(os.environ, {}, clear=True):
            values = importer.collect_values(app_spec)
        self.assertEqual(values, {"OPTIONAL_TOKEN": ""})

    def test_importer_only_updates_named_fields_of_existing_item(self) -> None:
        app_spec = {
            "app": "example",
            "item": "example",
            "secrets": [
                {"env": "MASTER", "field": "MASTER"},
                {"env": "NEW_KEY", "field": "NEW_KEY"},
            ],
        }
        # MASTER is exported with another value: --only must neither require nor write it.
        with mock.patch.dict(os.environ, {"MASTER": "other-host", "NEW_KEY": "new-value"}, clear=True):
            values = importer.collect_values(app_spec, {"NEW_KEY"})
            with self.assertRaises(importer.SecretsError):
                importer.collect_values(app_spec, {"UNMAPPED"})
        self.assertEqual(values, {"NEW_KEY": "new-value"})
        existing = {"id": "item-id", "fields": [{"name": "MASTER", "type": 1, "value": "kept"}]}
        item = importer.make_item(app_spec=app_spec, folder_id="folder-id", values=values,
                                  existing=existing, supplied_source_names={"MASTER", "NEW_KEY"})
        self.assertEqual({f["name"]: f["value"] for f in item["fields"]},
                         {"MASTER": "kept", "NEW_KEY": "new-value"})

    def test_importer_builds_hidden_custom_fields(self) -> None:
        app_spec = {
            "app": "example",
            "item": "example",
            "secrets": [{"env": "TOKEN", "field": "TOKEN"}],
        }
        item = importer.make_item(
            app_spec=app_spec,
            folder_id="folder-id",
            values={"TOKEN": "secret-value"},
        )
        self.assertEqual(item["folderId"], "folder-id")
        self.assertEqual(item["fields"][0]["name"], "TOKEN")
        self.assertEqual(item["fields"][0]["type"], 1)
        self.assertEqual(item["fields"][0]["value"], "secret-value")


if __name__ == "__main__":
    main()
