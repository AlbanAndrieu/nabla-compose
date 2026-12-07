from __future__ import annotations

import json

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


class InfrastructureStateContractTests(unittest.TestCase):
    def test_garage_native_s3_lockfile_stays_disabled(self) -> None:
        root_hcl = (ROOT / "root.hcl").read_text(encoding="utf-8")

        self.assertRegex(root_hcl, r"(?m)^\s*use_lockfile\s*=\s*false\s*$")
        self.assertNotRegex(root_hcl, r"(?m)^\s*use_lockfile\s*=\s*true\s*$")

    def test_backend_overrides_are_shared_with_terragrunt(self) -> None:
        root_hcl = (ROOT / "root.hcl").read_text(encoding="utf-8")
        garage_hcl = (ROOT / "infrastructure/garage/terragrunt.hcl").read_text(
            encoding="utf-8"
        )

        self.assertIn('get_env("GARAGE_S3_ENDPOINT"', root_hcl)
        self.assertIn('get_env("GARAGE_STATE_BUCKET"', root_hcl)
        self.assertIn('get_env("GARAGE_ADMIN_ENDPOINT"', garage_hcl)

    def test_local_wrapper_blocks_repository_wide_apply(self) -> None:
        wrapper = (ROOT / "scripts/infra/terragrunt-safe.sh").read_text(
            encoding="utf-8"
        )

        self.assertIn("flock --nonblock", wrapper)
        self.assertIn("run-all", wrapper)
        self.assertIn("--all", wrapper)
        self.assertIn("Refusing repository-wide Terragrunt apply", wrapper)
        self.assertIn("backup-garage-state.sh", wrapper)
        # Dedicated Garage keys override an unrelated AWS profile in the shell.
        self.assertIn('export AWS_ACCESS_KEY_ID="${GARAGE_OPENTOFU_AWS_ACCESS_KEY_ID}"', wrapper)
        self.assertIn("unset AWS_PROFILE AWS_SESSION_TOKEN", wrapper)

    def test_state_backup_is_private_and_validated(self) -> None:
        backup = (ROOT / "scripts/infra/backup-garage-state.sh").read_text(
            encoding="utf-8"
        )

        self.assertIn("umask 077", backup)
        self.assertIn("head-object", backup)
        self.assertIn("get-object", backup)
        self.assertIn("chmod 0600", backup)
        self.assertIn("sha256sum", backup)
        self.assertIn("Downloaded state does not look like a valid OpenTofu state", backup)
        self.assertIn("Refusing apply", backup)
        self.assertIn("addressing_style = path", backup)
        self.assertIn('export AWS_CONFIG_FILE="${aws_config}"', backup)
        self.assertIn("export AWS_SHARED_CREDENTIALS_FILE=/dev/null", backup)
        self.assertIn("unset AWS_PROFILE AWS_SESSION_TOKEN", backup)
        self.assertIn('sed \'s/^/   aws: /\' "${head_err}" >&2', backup)
        self.assertIn("must resolve to an absolute path", backup)
        self.assertIn("Refusing to store sensitive state backups inside the Git checkout", backup)

    def test_state_backup_accepts_plain_and_encrypted_states_only(self) -> None:
        # cloudflaretokens encrypts its state client-side: no "version" key (07/12/2026).
        import json, re, shutil, subprocess
        if shutil.which("jq") is None:
            self.skipTest("jq not installed")
        backup = (ROOT / "scripts/infra/backup-garage-state.sh").read_text(encoding="utf-8")
        shape = re.search(r"^state_shape='(.+)'$", backup, flags=re.M)[1]
        def accepted(state: object) -> bool:
            run = subprocess.run(["jq", "-e", shape], input=json.dumps(state), text=True,
                                 capture_output=True, check=False)
            return run.returncode == 0
        self.assertTrue(accepted({"version": 4, "serial": 3, "lineage": "x"}))
        self.assertTrue(accepted({"serial": 3, "lineage": "x", "meta": {},
                                  "encryption_version": "v0", "encrypted_data": "..."}))
        self.assertFalse(accepted({"serial": 3, "encryption_version": "v0", "encrypted_data": "..."}))
        self.assertFalse(accepted({"encrypted_data": "...", "encryption_version": "v0", "lineage": "x"}))
        self.assertFalse(accepted({"error": "NoSuchKey"}))
        self.assertFalse(accepted(["serial"]))

    def test_non_secret_env_template_excludes_credentials(self) -> None:
        template = (ROOT / "config/infrastructure.env.example").read_text(
            encoding="utf-8"
        )

        for name in (
            "TRUENAS_ENABLED",
            "TRUENAS_URL",
            "TRUENAS_INFRA_API_USERNAME",
            "TRUENAS_POOL",
            "TRUENAS_VM_BRIDGE",
            "TALOS_ISO_PATH",
            "TRUENAS_READ_ONLY",
            "TRUENAS_DESTROY_PROTECTION",
            "TRUENAS_INSECURE_SKIP_VERIFY",
            "GARAGE_S3_ENDPOINT",
            "GARAGE_ADMIN_ENDPOINT",
            "GARAGE_STATE_BUCKET",
        ):
            self.assertRegex(template, rf"(?m)^{name}=")

        for secret_name in (
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "GARAGE_ADMIN_TOKEN",
            "TRUENAS_INFRA_API_KEY",
        ):
            self.assertNotRegex(template, rf"(?m)^(?:export\\s+)?{secret_name}=")

    def test_truenas_provider_credentials_are_namespaced(self) -> None:
        terragrunt = (ROOT / "infrastructure/truenas/terragrunt.hcl").read_text(
            encoding="utf-8"
        )
        preflight = (ROOT / "scripts/infra/preflight-truenas-talos.sh").read_text(
            encoding="utf-8"
        )
        manifest = json.loads(
            (ROOT / "config" / "secrets" / "manifest.json").read_text(
                encoding="utf-8"
            )
        )

        self.assertIn('get_env("TRUENAS_INFRA_API_USERNAME", "")', terragrunt)
        self.assertIn('get_env("TRUENAS_INFRA_API_KEY", "")', terragrunt)
        self.assertNotIn('get_env("TRUENAS_USER"', terragrunt)
        self.assertNotIn('get_env("TRUENAS_API_USERNAME"', terragrunt)
        self.assertNotIn('get_env("TRUENAS_API_KEY"', terragrunt)

        self.assertIn("TRUENAS_INFRA_API_USERNAME", preflight)
        self.assertIn("TRUENAS_INFRA_API_KEY", preflight)
        self.assertIn("ignored by infrastructure", preflight)

        infra = next(
            item for item in manifest["items"]
            if item["app"] == "infrastructure-bootstrap"
        )
        self.assertEqual(
            {secret["env"] for secret in infra["secrets"]},
            {
                "AWS_ACCESS_KEY_ID",
                "AWS_SECRET_ACCESS_KEY",
                "GARAGE_ADMIN_TOKEN",
                "TRUENAS_INFRA_API_KEY",
            },
        )

    def test_truenas_bootstrap_defaults_are_consistent(self) -> None:
        terragrunt = (ROOT / "infrastructure/truenas/terragrunt.hcl").read_text(
            encoding="utf-8"
        )
        variables = (ROOT / "terraform/truenas/variables.tofu").read_text(
            encoding="utf-8"
        )
        preflight = (ROOT / "scripts/infra/preflight-truenas-talos.sh").read_text(
            encoding="utf-8"
        )

        self.assertIn('get_env("TRUENAS_POOL", "cpool")', terragrunt)
        self.assertIn('get_env("TRUENAS_VM_BRIDGE", "br0")', terragrunt)
        self.assertRegex(
            variables,
            r'variable "truenas_pool" \{[^}]*default\s*=\s*"cpool"',
        )
        self.assertRegex(
            variables,
            r'variable "vm_bridge" \{[^}]*default\s*=\s*"br0"',
        )
        self.assertIn('TRUENAS_POOL="${TRUENAS_POOL:-cpool}"', preflight)
        self.assertIn('TRUENAS_VM_BRIDGE="${TRUENAS_VM_BRIDGE:-br0}"', preflight)

    def test_talos_vm_autostart_defaults_to_parked(self) -> None:
        # 28/11/2026: an idle Talos cluster held RAM away from the ZFS ARC; an
        # OpenTofu apply with a true default had undone the 16/11 stop.
        terragrunt = (ROOT / "infrastructure/truenas/terragrunt.hcl").read_text(
            encoding="utf-8"
        )
        variables = (ROOT / "terraform/truenas/variables.tofu").read_text(
            encoding="utf-8"
        )
        vm_config = (ROOT / "terraform/truenas/talos-vms.tofu").read_text(
            encoding="utf-8"
        )
        preflight = (ROOT / "scripts/infra/preflight-truenas-talos.sh").read_text(
            encoding="utf-8"
        )

        self.assertIn('get_env("TALOS_VM_AUTOSTART", "false")', terragrunt)
        self.assertRegex(
            variables,
            r'variable "talos_vm_autostart" \{[^}]*default\s*=\s*false',
        )
        self.assertIn("autostart             = var.talos_vm_autostart", vm_config)
        self.assertNotIn("autostart             = false", vm_config)
        self.assertIn(
            'TALOS_VM_AUTOSTART="${TALOS_VM_AUTOSTART:-false}"',
            preflight,
        )

    def test_talos_vm_boot_order_is_deterministic(self) -> None:
        vm_config = (ROOT / "terraform/truenas/talos-vms.tofu").read_text(
            encoding="utf-8"
        )

        self.assertRegex(
            vm_config,
            r'resource "truenas_vm_device" "talos_disk" \{[\s\S]*?order\s*=\s*1000',
        )
        self.assertRegex(
            vm_config,
            r'resource "truenas_vm_device" "talos_iso" \{[\s\S]*?order\s*=\s*1001',
        )
        self.assertRegex(
            vm_config,
            r'resource "truenas_vm_device" "talos_nic" \{[\s\S]*?order\s*=\s*1002',
        )

    def test_preflight_authenticates_garage_admin_token(self) -> None:
        preflight = (ROOT / "scripts/infra/preflight-truenas-talos.sh").read_text(
            encoding="utf-8"
        )

        self.assertIn("/v2/ListBuckets", preflight)
        self.assertIn(
            '--config <(printf \'header = "Authorization: Bearer %s"',
            preflight,
        )
        self.assertNotIn(
            '--header "Authorization: Bearer ${GARAGE_ADMIN_TOKEN}"',
            preflight,
        )
        self.assertIn("Garage admin token rejected", preflight)
        self.assertIn("${GARAGE_ADMIN_TOKEN:-}", preflight)

    def test_no_workflow_reaches_the_state_backend(self) -> None:
        # Garage is LAN-only and single-writer: plan/apply run on the workstation.
        # H16 exception: the Entra pilot plans/applies only its own HCP Terraform Free state
        # (backend "remote", local execution on the runner), never Garage.
        azure_state = {"entra.yml": ROOT / "terraform/entra/backend.tofu"}
        workflows = sorted((ROOT / ".github/workflows").glob("*.y*ml"))
        self.assertTrue(workflows)
        for workflow in workflows:
            text = workflow.read_text(encoding="utf-8")
            if workflow.name in azure_state:
                backend = azure_state[workflow.name].read_text(encoding="utf-8")
                self.assertRegex(backend, r'\bbackend\s+"remote"')
                self.assertNotRegex(text, r"\bterragrunt\b|\binfrastructure/|GARAGE_")
                continue
            self.assertNotRegex(
                text,
                r"\bterragrunt\s+(?:init|plan|apply)\b|\btofu\s+(?:plan|apply)\b",
                workflow.name,
            )

    def test_operator_runbook_uses_serialized_wrapper(self) -> None:
        runbook = (ROOT / "docs/infrastructure-bootstrap.md").read_text(
            encoding="utf-8"
        )

        self.assertIn("scripts/infra/probe-garage-backend.sh", runbook)
        self.assertIn("scripts/infra/terragrunt-safe.sh infrastructure/garage", runbook)
        self.assertIn("scripts/infra/terragrunt-safe.sh infrastructure/truenas", runbook)
        self.assertIsNone(re.search(r"(?m)^terragrunt\s+(?:init|plan|apply)\b", runbook))


if __name__ == "__main__":
    unittest.main()
