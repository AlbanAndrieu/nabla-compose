"""Offline contracts for native TrueNAS versus Workstation OpenClaw operations."""
import contextlib
import importlib.util
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import types
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/truenas/dispatch-openclaw-litellm-keys.py"
spec = importlib.util.spec_from_file_location("openclaw_litellm_dispatch", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.provisioner = Path(self.temp.name) / "provisioner.py"
        self.provisioner.write_text("pass\n", encoding="utf-8")
        self.patch_script = patch.object(module, "PROVISIONER", self.provisioner)
        self.patch_script.start()
        self.addCleanup(self.patch_script.stop)

    def test_canonical_truenas_checkout_is_local(self):
        self.assertEqual(module.execution_target(module.TRUENAS_ROOT), "truenas_local")
        self.assertEqual(module.execution_target(Path("/home/dev/w/nabla-compose")),
                         "workstation_ssh")

    def test_local_apply_never_opens_ssh(self):
        with patch.object(module, "execution_target", return_value="truenas_local"), \
             patch.object(module.subprocess, "run",
                          return_value=types.SimpleNamespace(returncode=0)) as runner, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = module.main(["--mode", "apply"])
        self.assertEqual(code, 0)
        runner.assert_called_once_with(
            ["sudo", "-n", "python3", str(self.provisioner), "--apply"], check=False)
        self.assertIn("execution_target=truenas_local", output.getvalue())

    def test_remote_apply_uses_configured_ssh_alias(self):
        with patch.object(module, "execution_target", return_value="workstation_ssh"), \
             patch.object(module.subprocess, "run",
                          return_value=types.SimpleNamespace(returncode=0)) as runner:
            code = module.main(["--mode", "apply"])
        self.assertEqual(code, 0)
        kwargs = runner.call_args.kwargs
        self.assertEqual(runner.call_args.args[0][-1],
                         "sudo -n python3 - --apply")
        self.assertIn("BatchMode=yes", runner.call_args.args[0])
        self.assertEqual(runner.call_args.args[0][-2], "truenas")
        self.assertEqual(kwargs["stdin"].name, str(self.provisioner))

    def test_status_uses_no_apply_or_tunnel(self):
        self.assertEqual(module.build_command("status", "truenas_local"),
                         ["sudo", "-n", "python3", str(self.provisioner), "--status"])
        remote = module.build_command("status", "workstation_ssh")
        self.assertEqual(remote[-1], "sudo -n python3 - --status")
        self.assertNotIn("--apply", " ".join(remote))

    def test_quota_mode_selects_loopback_on_truenas_and_ssh_from_workstation(self):
        local = module.build_command("quota-audit", "truenas_local")
        remote = module.build_command("quota-audit", "workstation_ssh")
        self.assertEqual(local[-1], "--quota-audit")
        self.assertEqual(remote[-1], "sudo -n python3 - --quota-audit")
        self.assertNotIn("ssh", local)

    def test_add_missing_mode_forwards_only_its_flag(self):
        local = module.build_command("add-missing", "truenas_local")
        remote = module.build_command("add-missing", "workstation_ssh")
        self.assertEqual(local[-1], "--add-missing")
        self.assertEqual(remote[-1], "sudo -n python3 - --add-missing")
        self.assertNotIn("--apply", " ".join(local + remote))

    def test_quota_audit_is_registered_in_argument_parser(self):
        from types import SimpleNamespace
        with patch.object(module, "execution_target", return_value="truenas_local"), \
             patch.object(module.subprocess, "run",
                          return_value=SimpleNamespace(returncode=0)) as runner, \
             contextlib.redirect_stdout(io.StringIO()):
            result = module.main(["--mode", "quota-audit"])
        self.assertEqual(result, 0)
        self.assertEqual(runner.call_args.args[0][-1], "--quota-audit")

    def test_bad_mode_never_runs_command(self):
        with patch.object(module.subprocess, "run") as runner, \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                module.main(["--mode", "unexpected"])
        self.assertEqual(error.exception.code, 2)
        runner.assert_not_called()

    def test_remote_failure_is_propagated(self):
        with patch.object(module, "execution_target", return_value="workstation_ssh"), \
             patch.object(module.subprocess, "run",
                          return_value=types.SimpleNamespace(returncode=255)):
            code = module.main(["--mode", "plan"])
        self.assertEqual(code, 255)

    def test_missing_provisioner_never_runs(self):
        with patch.object(module, "PROVISIONER",
                          Path(self.temp.name) / "missing.py"), \
             patch.object(module.subprocess, "run") as runner, \
             contextlib.redirect_stdout(io.StringIO()):
            code = module.main(["--mode", "apply"])
        self.assertEqual(code, 2)
        runner.assert_not_called()


class ProvisionerStatusTests(unittest.TestCase):
    def setUp(self):
        path = SCRIPT.with_name("provision-openclaw-litellm-keys.py")
        provision_spec = importlib.util.spec_from_file_location("openclaw_litellm_provisioner", path)
        self.provisioner = importlib.util.module_from_spec(provision_spec)
        provision_spec.loader.exec_module(self.provisioner)
        self.env = {
            "LITELLM_MASTER_KEY": "sk-ADMIN-SYNTHETIC",
            "LITELLM_OPENCLAW_MAIN_API_KEY": "sk-MAIN-SYNTHETIC",
            "LITELLM_OPENCLAW_CRON_API_KEY": "sk-CRON-SYNTHETIC",
            "LITELLM_OPENCLAW_CODER_API_KEY": "sk-CODER-SYNTHETIC",
        }
        self.main_models = ["chat"]
        self.cron_models = ["chat"]
        self.coder_models = ["code"]
        self.served = {"data": [{"id": "chat"}, {"id": "code"}, {"id": "qwen"}]}
        import hashlib
        self.hashes = {who: hashlib.sha256(self.env[f"LITELLM_OPENCLAW_{who.upper()}_API_KEY"].encode()).hexdigest()
                       for who in ("main", "cron", "coder")}
        self.models_by_hash = {self.hashes["main"]: self.main_models, self.hashes["cron"]: self.cron_models,
                               self.hashes["coder"]: self.coder_models}
        # main/cron: 2 USD per 7 days; coder: 90 USD per 7 days (hourly passes, 27/11).
        self.budget_by_hash = {self.hashes["main"]: (2, "7d"), self.hashes["cron"]: (2, "7d"),
                               self.hashes["coder"]: (90, "7d")}
        runtime_file = patch.object(self.provisioner, "runtime_file_values", return_value={})
        self.runtime_file = runtime_file.start()
        self.addCleanup(runtime_file.stop)

    def info_for(self, path, **fields):
        """Key metadata of the key addressed by hash in /key/info?key=<hash>."""
        key_hash = path.rsplit("=", 1)[1]
        budget, duration = self.budget_by_hash[key_hash]
        return 200, {"info": {"models": self.models_by_hash[key_hash], "max_budget": budget,
                              "budget_duration": duration, "spend": 0.0, **fields}}

    def test_status_reports_missing_alias_without_attempting_creation(self):
        calls = []
        def inventory(path, master, body=None):
            calls.append((path, body))
            if path == "/health/liveliness":
                return 200, None
            if path == "/v1/models?include_model_access_groups=true":
                return 200, {"data": [{"id": "workstation-qwen"}]}
            if path == "/key/list":
                return 200, {"keys": []}
            raise AssertionError(path)
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=inventory), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--status"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("/health/liveliness", None), ("/v1/models?include_model_access_groups=true", None),
                                 ("/key/list", None)])
        self.assertIn("litellm_liveliness_http=200", output.getvalue())
        self.assertIn("models_inventory_http=200", output.getvalue())
        self.assertIn("models_allowlist=incomplete", output.getvalue())
        self.assertIn("existing_key_count=0", output.getvalue())
        self.assertNotIn("SYNTHETIC", output.getvalue())

    def test_status_reports_model_http_failure_and_still_counts_keys(self):
        calls = []
        def inventory(path, master, body=None):
            calls.append((path, body))
            return {
                "/health/liveliness": (200, None),
                "/v1/models?include_model_access_groups=true": (500, None),
                "/key/list": (200, {"keys": ["opaque", "opaque"]}),
            }[path]
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=inventory), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--status"])
        self.assertEqual(code, 2)
        self.assertEqual(len(calls), 3)
        self.assertIn("models_inventory_http=500", output.getvalue())
        self.assertIn("key_inventory_http=200", output.getvalue())
        self.assertIn("existing_key_count=2", output.getvalue())
        self.assertIn("provisioning=inspection_only", output.getvalue())
        self.assertNotIn("opaque", output.getvalue())

    def test_status_rejects_unexpected_model_json_with_http_200(self):
        def inventory(path, master, body=None):
            return {
                "/health/liveliness": (200, None),
                "/v1/models?include_model_access_groups=true": (200, {"unexpected": "schema"}),
                "/key/list": (503, None),
            }[path]
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=inventory), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--status"])
        self.assertEqual(code, 2)
        self.assertIn("models_inventory_http=200", output.getvalue())
        self.assertIn("models_inventory=unavailable_or_invalid_schema", output.getvalue())
        self.assertIn("key_inventory_http=503", output.getvalue())

    def test_apply_fails_closed_without_required_model(self):
        calls = []
        def inventory(path, master, body=None):
            calls.append((path, body))
            if path == "/v1/models?include_model_access_groups=true":
                return 200, {"data": [{"id": "workstation-qwen"}]}
            if path == "/key/list":
                return 200, {"keys": []}
            raise AssertionError("No provisioning call is allowed")
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=inventory), \
             contextlib.redirect_stdout(io.StringIO()):
            code = self.provisioner.main(["--apply"])
        self.assertEqual(code, 2)
        self.assertEqual(calls, [("/v1/models?include_model_access_groups=true", None), ("/key/list", None)])



    def test_existing_keys_verified_make_plan_and_apply_idempotent(self):
        paths = []
        import hashlib

        def fake(path, master, body=None):
            paths.append((path, body))
            if path == "/v1/models?include_model_access_groups=true":
                return 200, self.served
            if path == "/key/list":
                return 200, {"keys": ["hashed-main", "hashed-cron", "hashed-coder"]}
            if path.startswith("/key/info?key="):
                return self.info_for(path)
            raise AssertionError("No mutation allowed: " + path)

        for args in ([], ["--apply"]):
            paths.clear()
            with patch.object(self.provisioner, "container_environment", return_value=self.env), \
                 patch.object(self.provisioner, "request", side_effect=fake), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                result = self.provisioner.main(args)
            self.assertEqual(result, 0)
            self.assertEqual(len(paths), 5)
            self.assertTrue(all(body is None for _, body in paths))
            self.assertIn("provisioning=already_present_verified_noop", output.getvalue())
            self.assertNotIn("SYNTHETIC", output.getvalue())

    def test_existing_mismatched_keys_block_apply_without_post(self):
        paths = []
        def fake(path, master, body=None):
            paths.append((path, body))
            if path == "/v1/models?include_model_access_groups=true":
                return 200, self.served
            if path == "/key/list":
                return 200, {"keys": ["existing"]}
            if path.startswith("/key/info?key="):
                return 200, {"info": {"models": ["workstation-qwen"],
                                      "max_budget": 2, "spend": 0.0}}
            raise AssertionError("Unexpected mutation")
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=fake), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            result = self.provisioner.main(["--apply"])
        self.assertEqual(result, 2)
        self.assertTrue(all(body is None for _, body in paths))
        self.assertIn("provisioning=blocked_existing_keys_unverified", output.getvalue())

    def test_reset_spend_zeroes_only_the_named_key_by_hash(self):
        calls = []
        def fake(path, master, body=None):
            calls.append((path, body))
            return self.info_for(path, spend=90.02) if path.startswith("/key/info") else (200, {})
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=fake), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--reset-spend", "openclaw-coder"])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("/key/info?key=" + self.hashes["coder"], None),
                                 ("/key/update", {"key": self.hashes["coder"], "spend": 0.0})])
        self.assertIn("openclaw_coder_spend_reset_http=200", output.getvalue())
        for value in self.env.values():
            self.assertNotIn(value, output.getvalue())

    def test_quota_audit_reports_budget_and_scope_without_exposing_keys(self):
        calls = []
        def info(path, master, body=None):
            calls.append((path, body))
            self.assertEqual(master, self.env["LITELLM_MASTER_KEY"])
            if "key=" not in path:
                raise AssertionError("Only hashed key metadata GET allowed")
            if path.endswith(self.hashes["main"]):
                return self.info_for(path, spend=0.3, rpm_limit=30, tpm_limit=9000)
            return self.info_for(path, spend=0.7)
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=info), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--quota-audit"])
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(body is None for _, body in calls))
        self.assertIn("openclaw_main_quota_state=below_cap", output.getvalue())
        self.assertIn("openclaw_cron_model_scope=verified", output.getvalue())
        self.assertIn("openclaw_coder_model_scope=verified", output.getvalue())
        self.assertIn("openclaw_main_budget_cap=2", output.getvalue())
        for value in self.env.values():
            self.assertNotIn(value, output.getvalue())

    def test_quota_audit_classifies_exhausted_without_model_post(self):
        paths = []
        def exhausted(path, master, body=None):
            paths.append(path)
            budget, duration = self.budget_by_hash[path.rsplit("=", 1)[1]]
            return 200, {"info": {"models": ["workstation-qwen", "qwen"]
                                  if not paths[:-1] else ["workstation-qwen"],
                                  "max_budget": budget, "budget_duration": duration, "spend": float(budget)}}
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=exhausted), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--quota-audit"])
        self.assertEqual(code, 1)
        self.assertEqual(len(paths), 3)
        self.assertIn("openclaw_main_quota_state=exhausted", output.getvalue())

    def test_update_scope_posts_hashed_key_models_only(self):
        import hashlib
        posts = []
        grants = {"main": ["workstation-qwen", "qwen"], "cron": ["workstation-qwen"], "coder": ["qwen"]}
        who_by_hash = {digest: who for who, digest in self.hashes.items()}

        def fake(path, master, body=None):
            if path == "/v1/models?include_model_access_groups=true":
                return 200, self.served
            if path == "/key/list":
                return 200, {"keys": ["hashed-main", "hashed-cron", "hashed-coder"]}
            if path.startswith("/key/info?key="):
                key_hash = path.rsplit("=", 1)[1]
                budget, duration = self.budget_by_hash[key_hash]
                return 200, {"info": {"models": grants[who_by_hash[key_hash]], "max_budget": budget,
                                      "budget_duration": duration, "spend": 0.0}}
            if path == "/key/update":
                posts.append(body)
                grants[who_by_hash[body["key"]]] = body["models"]
                return 200, {}
            raise AssertionError("Unexpected call: " + path)

        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=fake), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--update-scope"])
        self.assertEqual(code, 0)
        self.assertEqual([sorted(body) for body in posts], [["key", "models"]] * 3)
        self.assertEqual(posts[0], {"key": self.hashes["main"], "models": self.main_models})
        self.assertEqual(posts[1]["models"], self.cron_models)
        self.assertEqual(posts[2], {"key": self.hashes["coder"], "models": self.coder_models})
        self.assertIn("openclaw_cron_model_scope=verified", output.getvalue())
        for value in self.env.values():
            self.assertNotIn(value, output.getvalue())

    def test_update_scope_blocks_on_unexpected_budget_without_post(self):
        def fake(path, master, body=None):
            if path == "/v1/models?include_model_access_groups=true":
                return 200, self.served
            if path == "/key/list":
                return 200, {"keys": ["existing"]}
            if path.startswith("/key/info?key="):
                return 200, {"info": {"models": ["workstation-qwen"], "max_budget": 50}}
            raise AssertionError("No mutation allowed: " + path)

        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=fake), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--update-scope"])
        self.assertEqual(code, 2)
        self.assertIn("openclaw_main_scope_update=blocked_unverified_key", output.getvalue())


    def update_budget_run(self):
        posts = []

        def fake(path, master, body=None):
            if path == "/v1/models?include_model_access_groups=true":
                return 200, self.served
            if path == "/key/list":
                return 200, {"keys": ["hashed-main", "hashed-cron", "hashed-coder"]}
            if path.startswith("/key/info?key="):
                return self.info_for(path, spend=1.79)
            if path == "/key/update":
                posts.append(body)
                self.budget_by_hash[body["key"]] = (body["max_budget"], body["budget_duration"])
                return 200, {}
            raise AssertionError("Unexpected call: " + path)

        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=fake), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--update-budget"])
        for value in self.env.values():
            self.assertNotIn(value, output.getvalue())
        return code, posts, output.getvalue()

    def test_update_budget_moves_lifetime_cap_to_weekly_window_without_touching_models(self):
        self.budget_by_hash[self.hashes["main"]] = (2, None)
        self.budget_by_hash[self.hashes["cron"]] = (2, None)
        code, posts, output = self.update_budget_run()
        self.assertEqual(code, 0)
        self.assertEqual(posts, [
            {"key": self.hashes["main"], "max_budget": 2, "budget_duration": "7d", "spend": 0.0},
            {"key": self.hashes["cron"], "max_budget": 2, "budget_duration": "7d", "spend": 0.0},
        ])
        self.assertIn("openclaw_coder_budget_update=already_aligned", output)
        self.assertIn("openclaw_main_budget_duration=7d", output)

    def test_update_budget_cap_change_keeps_the_current_window_spend(self):
        self.budget_by_hash[self.hashes["main"]] = (1, "7d")
        code, posts, output = self.update_budget_run()
        self.assertEqual(posts, [{"key": self.hashes["main"], "max_budget": 2, "budget_duration": "7d"}])

    def add_missing_run(self, coder_info_status):
        posts = []

        def fake(path, master, body=None):
            if path == "/v1/models?include_model_access_groups=true":
                return 200, self.served
            if path == "/key/list":
                return 200, {"keys": ["hashed-main", "hashed-cron"]}
            if path.startswith("/key/info?key="):
                if path.endswith(self.hashes["coder"]) and not posts:
                    return coder_info_status, None
                return self.info_for(path)
            if path == "/key/generate":
                posts.append(body)
                return 200, {}
            raise AssertionError("Unexpected call: " + path)

        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=fake), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--add-missing"])
        for value in self.env.values():
            self.assertNotIn(value, output.getvalue())
        return code, posts, output.getvalue()

    def test_add_missing_registers_only_the_unknown_coder_key(self):
        code, posts, output = self.add_missing_run(404)
        self.assertEqual(code, 0)
        self.assertEqual(posts, [{"key": self.env["LITELLM_OPENCLAW_CODER_API_KEY"], "key_alias": "openclaw-coder",
                                  "models": self.coder_models, "max_budget": 90, "budget_duration": "7d",
                                  "metadata": {"managed_by": "nabla-compose", "purpose": "openclaw-coder"}}])
        self.assertIn("openclaw_coder_budget_cap=90", output)
        self.assertIn("openclaw_coder_budget_duration=7d", output)
        self.assertIn("openclaw_main_presence=existing", output)
        self.assertIn("openclaw_coder_presence=missing", output)
        self.assertIn("openclaw_coder_model_scope=verified", output)

    def test_add_missing_fails_closed_on_unverified_key(self):
        code, posts, output = self.add_missing_run(500)
        self.assertEqual(code, 2)
        self.assertEqual(posts, [])
        self.assertIn("provisioning=blocked_unverified_key", output)

    def test_coder_value_from_runtime_file_needs_no_litellm_recreate(self):
        value = self.env.pop("LITELLM_OPENCLAW_CODER_API_KEY")
        self.runtime_file.return_value = {"LITELLM_OPENCLAW_CODER_API_KEY": value}
        code, posts, output = self.add_missing_run(404)
        self.assertEqual(code, 0)
        self.assertEqual(posts[0]["key"], value)
        self.assertNotIn(value, output)

    def test_container_and_runtime_file_disagreement_fails_closed(self):
        self.runtime_file.return_value = {"LITELLM_OPENCLAW_CODER_API_KEY": "sk-OTHER-SYNTHETIC"}
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=AssertionError("no request")), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--status"])
        self.assertEqual(code, 2)
        self.assertIn("credential_source=container_and_runtime_file_differ", output.getvalue())
        self.assertNotIn("SYNTHETIC", output.getvalue())

    def test_lifetime_budget_on_coder_key_is_a_scope_mismatch(self):
        self.budget_by_hash[self.hashes["coder"]] = (90, None)

        def info(path, master, body=None):
            return self.info_for(path)

        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=info), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--quota-audit"])
        self.assertEqual(code, 2)
        self.assertIn("openclaw_coder_budget_cap=mismatch_or_unverified", output.getvalue())

    def test_shared_key_values_fail_credential_separation(self):
        self.env["LITELLM_OPENCLAW_CODER_API_KEY"] = self.env["LITELLM_OPENCLAW_MAIN_API_KEY"]
        with patch.object(self.provisioner, "container_environment", return_value=self.env), \
             patch.object(self.provisioner, "request", side_effect=AssertionError("no request")), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            code = self.provisioner.main(["--add-missing"])
        self.assertEqual(code, 2)
        self.assertIn("credential_separation=failed", output.getvalue())


if __name__ == "__main__":
    unittest.main()
