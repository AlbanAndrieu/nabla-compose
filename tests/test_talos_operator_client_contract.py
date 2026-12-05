import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "scripts/talos/lib/client-config.sh"
CONFIGURE = ROOT / "scripts/talos/configure-operator-client.sh"


class TalosOperatorClientContractTest(unittest.TestCase):
    def test_configure_helper_is_safe_non_root_and_executable(self) -> None:
        text = CONFIGURE.read_text(encoding="utf-8")
        mode = CONFIGURE.stat().st_mode

        self.assertIn("run this client configuration as the non-root operator", text)
        self.assertIn('install -d -m 0700 "${CONFIG_DIR}"', text)
        self.assertIn('export PATH="/mnt/cpool/tools/bin:$PATH"', text)
        self.assertIn('export TALOSCONFIG="$HOME/.config/nabla/talos/talosconfig"', text)
        self.assertIn('export KUBECONFIG="$HOME/.config/nabla/talos/kubeconfig"', text)
        self.assertIn("must be mode 0600", text)
        self.assertIn("must be owned by the current operator UID", text)
        self.assertIn("operator HOME detected:", text)
        self.assertNotIn("touch ", text)
        self.assertNotIn("sudo ", text)
        self.assertTrue(mode & stat.S_IXUSR)

        syntax = subprocess.run(
            ["bash", "-n", str(CONFIGURE)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, syntax.returncode, syntax.stderr)

    def test_operator_private_config_is_preferred_over_repo_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            repo = base / "repo"
            operator_dir = home / ".config/nabla/talos"
            repo_dir = repo / ".talos/generated"
            operator_dir.mkdir(parents=True)
            repo_dir.mkdir(parents=True)

            (operator_dir / "talosconfig").write_text("operator-talos\n")
            (operator_dir / "kubeconfig").write_text("operator-kube\n")
            (repo_dir / "talosconfig").write_text("repo-talos\n")
            (repo_dir / "kubeconfig").write_text("repo-kube\n")

            env = os.environ.copy()
            env["HOME"] = str(home)
            env.pop("TALOSCONFIG", None)
            env.pop("KUBECONFIG", None)

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    (
                        f'source "{LIB}"; '
                        f'nabla_resolve_talos_client_config "{repo}"; '
                        'printf "%s\\n%s\\n" "$TALOSCONFIG" "$KUBECONFIG"'
                    ),
                ],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(
                [str(operator_dir / "talosconfig"), str(operator_dir / "kubeconfig")],
                result.stdout.strip().splitlines(),
            )

    def test_repo_generated_config_remains_workstation_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            repo = base / "repo"
            repo_dir = repo / ".talos/generated"
            home.mkdir()
            repo_dir.mkdir(parents=True)
            (repo_dir / "talosconfig").write_text("repo-talos\n")
            (repo_dir / "kubeconfig").write_text("repo-kube\n")

            env = os.environ.copy()
            env["HOME"] = str(home)
            env.pop("TALOSCONFIG", None)
            env.pop("KUBECONFIG", None)

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    (
                        f'source "{LIB}"; '
                        f'nabla_resolve_talos_client_config "{repo}"; '
                        'printf "%s\\n%s\\n" "$TALOSCONFIG" "$KUBECONFIG"'
                    ),
                ],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(
                [str(repo_dir / "talosconfig"), str(repo_dir / "kubeconfig")],
                result.stdout.strip().splitlines(),
            )

    def test_ambient_kubeconfig_never_wins_over_the_talos_operator_one(self) -> None:
        # 05/12: the owner shell exports ~/.kube/config (EKS, microk8s, no
        # current-context): Talos scripts fell back to localhost:8080.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            operator_dir = home / ".config/nabla/talos"
            operator_dir.mkdir(parents=True)
            (operator_dir / "kubeconfig").write_text("operator-kube\n")
            ambient = base / "ambient-kube"
            ambient.write_text("other clusters\n")
            script = (
                f'source "{LIB}"; nabla_resolve_talos_client_config "{base / "repo"}"; '
                'printf "%s\\n" "$KUBECONFIG"'
            )
            env = {**os.environ, "HOME": str(home), "KUBECONFIG": str(ambient)}
            env.pop("NABLA_TALOS_KUBECONFIG", None)
            env.pop("NABLA_TALOS_CONFIG_DIR", None)

            default = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env, check=False)
            override = subprocess.run(
                ["bash", "-c", script], capture_output=True, text=True,
                env={**env, "NABLA_TALOS_KUBECONFIG": str(ambient)}, check=False,
            )

            self.assertEqual(str(operator_dir / "kubeconfig"), default.stdout.strip())
            self.assertEqual(str(ambient), override.stdout.strip())

    def test_talos_operational_scripts_share_same_config_resolution(self) -> None:
        scripts = (
            "validate-cluster.sh",
            "diagnose-security-posture.sh",
            "smoke-kubernetes-network.sh",
            "smoke-networkpolicy-enforcement.sh",
            "validate-csi-prereqs.sh",
            "install-truenas-csi-nfs.sh",
            "smoke-truenas-csi-nfs.sh",
            "preflight-kubara.sh",
            "smoke-fastapi-sample.sh",
        )

        for name in scripts:
            with self.subTest(script=name):
                text = (ROOT / "scripts/talos" / name).read_text(encoding="utf-8")
                self.assertIn("scripts/talos/lib/client-config.sh", text)
                self.assertIn("nabla_resolve_talos_client_config", text)

    def test_security_posture_uses_effective_talos_admission_configuration(self) -> None:
        security_path = ROOT / "scripts/talos/diagnose-security-posture.sh"
        truenas_path = ROOT / "scripts/truenas/diagnose-platform.sh"
        security = security_path.read_text(encoding="utf-8")
        validator = (ROOT / "scripts/talos/validate-cluster.sh").read_text(
            encoding="utf-8"
        )
        truenas = truenas_path.read_text(encoding="utf-8")

        self.assertIn("admissioncontrolconfigs.kubernetes.talos.dev", security)
        self.assertIn("admission-control", security)
        self.assertIn("enforce", security)
        self.assertIn("restricted", security)
        self.assertIn("baseline", security)
        self.assertIn("pod-security.kubernetes.io/enforce=privileged", security)
        self.assertIn("diagnose-security-posture.sh", validator)
        self.assertIn("validate-cluster.sh", truenas)
        self.assertIn("audit-app-lifecycle.sh", truenas)
        self.assertTrue(security_path.stat().st_mode & stat.S_IXUSR)
        self.assertTrue(truenas_path.stat().st_mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
