from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "scripts/lib/common.sh"
DOCKER = ROOT / "scripts/lib/docker.sh"
TRUENAS = ROOT / "scripts/lib/truenas.sh"
DOCKER_PRUNE = ROOT / "scripts/truenas/prune-docker-images.sh"
DOCKER_IPAM = ROOT / "scripts/truenas/migrate-docker-address-pool.sh"
APP_QUERY_CONSUMERS = (
    ROOT / "scripts/lib/app-deploy.sh",
    ROOT / "scripts/truenas/deploy-docling.sh",
    ROOT / "scripts/truenas/deploy-wazuh.sh",
    ROOT / "scripts/truenas/diagnose-nginx-proxy-manager.sh",
)
# Single-App deployers built on the shared deploy contract: no inline middleware calls.
APP_DEPLOY_CONSUMERS = (
    ROOT / "scripts/truenas/deploy-joplin.sh",
    ROOT / "scripts/truenas/deploy-scanopy.sh",
)
STUCK_APPS = ROOT / "scripts/truenas/diagnose-stuck-apps.sh"
NPM_DIAGNOSTIC = ROOT / "scripts/truenas/diagnose-nginx-proxy-manager.sh"
MATERIALIZER = ROOT / "scripts/truenas/materialize-reboot-bundle.sh"
RESUME_RECONCILER = ROOT / "scripts/truenas/reconcile-reboot-resume.sh"
PLATFORM_DIAGNOSTIC = ROOT / "scripts/truenas/diagnose-platform.sh"
COMMON_USERS = (
    ROOT / "scripts/truenas/audit-docker-network-migration.sh",
    ROOT / "scripts/truenas/diagnose-csi-orphans.sh",
    ROOT / "scripts/truenas/diagnose-docker-orphan-shims.sh",
    ROOT / "scripts/truenas/diagnose-influxdb.sh",
    ROOT / "scripts/truenas/diagnose-platform.sh",
    ROOT / "scripts/truenas/materialize-reboot-bundle.sh",
    ROOT / "scripts/truenas/reconcile-reboot-resume.sh",
    ROOT / "scripts/truenas/reconcile-talos-vm-policy.sh",
)


class OperatorScriptRefactorContractTests(unittest.TestCase):
    def test_shared_common_library_is_small_and_side_effect_free(self) -> None:
        text = COMMON.read_text(encoding="utf-8")
        self.assertIn("fail()", text)
        self.assertIn("warn()", text)
        self.assertIn("ok()", text)
        self.assertIn("require_root()", text)
        self.assertIn("require_commands()", text)
        self.assertNotIn("midclt ", text)
        self.assertNotIn("docker ", text)
        self.assertNotIn("kubectl ", text)

    def test_refactored_scripts_source_common_library_and_parse(self) -> None:
        for path in COMMON_USERS:
            text = path.read_text(encoding="utf-8")
            self.assertIn('source "${SCRIPT_DIR}/../lib/common.sh"', text, path)
            result = subprocess.run(
                ["bash", "-n", str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, f"{path}: {result.stderr}")

    def test_shared_docker_library_owns_runtime_correlation(self) -> None:
        text = DOCKER.read_text(encoding="utf-8")
        self.assertIn("docker_compose_project_container_ids()", text)
        self.assertIn("docker_container_runtime_summary()", text)
        self.assertIn(".State.Health.Status", text)
        self.assertIn(".State.Pid", text)
        self.assertNotIn("docker restart", text)
        self.assertNotIn("docker rm", text)

        syntax = subprocess.run(
            ["bash", "-n", str(DOCKER)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

        for path in (STUCK_APPS, NPM_DIAGNOSTIC):
            with self.subTest(script=path):
                script = path.read_text(encoding="utf-8")
                self.assertIn("lib/docker.sh", script)
                self.assertIn("docker_compose_project_container_ids", script)
                self.assertIn("docker_container_runtime_summary", script)

    def test_shared_truenas_library_owns_docker_status_read(self) -> None:
        text = TRUENAS.read_text(encoding="utf-8")
        self.assertIn("truenas_docker_status()", text)
        self.assertIn("midclt call docker.status", text)
        self.assertIn('.status // "UNKNOWN"', text)

        for path in (DOCKER_PRUNE, DOCKER_IPAM):
            with self.subTest(script=path):
                script = path.read_text(encoding="utf-8")
                self.assertIn("lib/truenas.sh", script)
                self.assertIn("truenas_docker_status", script)
                self.assertNotIn(
                    "midclt call docker.status 2>/dev/null | jq -r",
                    script,
                )

    def test_shared_truenas_library_owns_filtered_app_query(self) -> None:
        text = TRUENAS.read_text(encoding="utf-8")
        self.assertIn("truenas_app_query_by_id()", text)
        self.assertIn('truenas_app_query_by_id "${app_id}"', text)
        self.assertEqual(text.count("midclt call app.query"), 1)

        for path in APP_QUERY_CONSUMERS:
            with self.subTest(script=path):
                script = path.read_text(encoding="utf-8")
                self.assertIn("lib/truenas.sh", script)
                self.assertIn("truenas_app_query_by_id", script)
                self.assertNotIn(
                    'midclt call app.query "[[\\"id\\",\\"=\\",\\"${APP_ID}\\"]]"',
                    script,
                )

    def test_single_app_deployers_share_the_deploy_contract(self) -> None:
        library = (ROOT / "scripts/lib/app-deploy.sh").read_text(encoding="utf-8")
        self.assertIn("app_deploy_mode()", library)
        self.assertIn("app_deploy_canonical_checkout()", library)
        self.assertIn("app_deploy_check_report()", library)
        self.assertIn("app_deploy_reconcile()", library)
        self.assertIn("truenas_reconcile_custom_app", library)
        self.assertNotIn("midclt call", library)
        for path in APP_DEPLOY_CONSUMERS:
            with self.subTest(script=path):
                script = path.read_text(encoding="utf-8")
                self.assertIn('source "${SCRIPT_DIR}/../lib/app-deploy.sh"', script)
                self.assertIn('MODE="$(app_deploy_mode "${1:-}" "$0")" || exit 2', script)
                self.assertIn('if [[ "${MODE}" == "--check" ]]; then', script)
                self.assertNotIn("midclt call", script)
                self.assertNotIn("truenas_job_compact", script)

    def test_immutable_reboot_bundle_tracks_shared_dependencies(self) -> None:
        text = MATERIALIZER.read_text(encoding="utf-8")
        self.assertIn("scripts/lib/common.sh", text)
        self.assertIn("scripts/truenas/reconcile-reboot-resume.sh", text)
        self.assertIn("scripts/truenas/verify-app-runtime-health.sh", text)
        self.assertIn("SHA256SUMS", text)
        self.assertIn("validate_stage()", text)
        self.assertIn("verify_bundle()", text)
        self.assertIn('bash -n "${STAGE}/${path}"', text)

    def test_reboot_bundle_ships_every_library_its_scripts_source(self) -> None:
        text = MATERIALIZER.read_text(encoding="utf-8")
        files = set(re.findall(r"^\s+(scripts/\S+)$", text.split("FILES=(", 1)[1].split(")", 1)[0], re.M))
        missing = []
        for path in sorted(f for f in files if f.endswith(".sh")):
            source = (ROOT / path).read_text(encoding="utf-8")
            needed = {f"scripts/lib/{name}" for name in re.findall(r"lib/([a-z-]+\.sh)", source)}
            needed |= {
                str(Path(path).parent / name)
                for name in re.findall(r'"\$\{SCRIPT_DIR\}/([a-z-]+\.(?:py|sh))"', source)
            }
            if "nabla_diagnostic_maybe_wrap" in source:
                needed.add("scripts/run-diagnostic.sh")
            missing += [f"{path} -> {dep}" for dep in sorted(needed - files)]
        self.assertEqual(missing, [])

    def test_resume_reconciler_preserves_dependency_barriers(self) -> None:
        text = RESUME_RECONCILER.read_text(encoding="utf-8")
        self.assertIn("NABLA_APP_JOB_TIMEOUT_SECONDS", text)
        self.assertIn("NABLA_APP_START_WAIT_SECONDS", text)
        self.assertIn("NABLA_APP_START_WAIT_OVERRIDES", text)
        self.assertIn("START %s", text)
        self.assertIn("VERIFY %s already RUNNING", text)
        self.assertIn("WAIT %s already DEPLOYING", text)
        self.assertIn("verify-app-runtime-health.sh", text)
        self.assertIn("dependency barrier", text)
        self.assertIn("diagnose_app", text)
        # Seul redémarrage permis : un essai borné des conteneurs unhealthy, désactivable ;
        # jamais de relance aveugle d'une App CRASHED/ERROR.
        self.assertEqual(text.count("docker restart"), 1)
        self.assertIn("--filter health=unhealthy", text)
        self.assertIn("NABLA_RESUME_RESTART_UNHEALTHY", text)
        self.assertIn("refusing blind automatic restart", text)
        self.assertNotIn("app.redeploy", text)

    def test_platform_diagnostic_includes_resume_and_functional_acceptance(self) -> None:
        text = PLATFORM_DIAGNOSTIC.read_text(encoding="utf-8")
        self.assertIn("application lifecycle + functional probes", text)
        self.assertIn("reconcile-reboot-resume.sh", text)
        self.assertIn("frozen reboot resume manifest acceptance", text)
        self.assertIn("Docker/containerd orphan-shim inventory", text)
        self.assertIn("Talos/Kubernetes + PSA/PSS posture", text)
        self.assertIn("TrueNAS CSI dynamic dataset/orphan inventory", text)

    def test_documentation_has_canonical_ownership_map(self) -> None:
        docs = (ROOT / "docs/README.md").read_text(encoding="utf-8")
        scripts = (ROOT / "scripts/README.md").read_text(encoding="utf-8")
        # The compact documentation map is now in French; guard the
        # actual canonical links and ownership boundaries, not dated prose.
        self.assertIn("| Quel travail prioriser ? | [Portefeuille H01–H21](roadmap-portfolio.md) |", docs)
        self.assertIn("| Quel est le prochain gate ? | [Plan actif](roadmap.md) |", docs)
        self.assertIn("**Backlog** : une seule ligne par Hxx", docs)
        self.assertIn("**incident** : symptômes, cause, remédiation, prévention", docs)
        self.assertIn("scripts/lib/", scripts)
        self.assertIn("Preserve existing operator entry-point paths", scripts)


if __name__ == "__main__":
    unittest.main()
