from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/preflight-host-readiness.sh"
GIB = 1024**3


class HostReadinessPreflightTests(unittest.TestCase):
    """Commandes hôte simulées : aucune dépendance réseau ou ZFS réelle."""

    def run_preflight(self, *, pools: str, boot_free: int, apps_free: int,
                      addr: str = "172.17.0.24/24", ping_rc: int = 0) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp)
            stubs = {
                "zpool": f"""case "$*" in
  *"-Hp -o free boot-pool"*) echo {boot_free} ;;
  *) printf '{pools}' ;;
esac""",
                "zfs": f"echo {apps_free}",
                "ip": f"""case "$*" in
  *addr*) echo "3: br0    inet {addr} brd 172.17.0.255 scope global br0" ;;
  *route*) echo "default via 172.17.0.1 dev br0" ;;
esac""",
                "ping": f"exit {ping_rc}",
                "getent": "echo '140.82.121.4 STREAM github.com'",
            }
            for name, body in stubs.items():
                path = bin_dir / name
                path.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
                path.chmod(0o755)
            env = {
                **os.environ,
                "PATH": f"{bin_dir}:{os.environ['PATH']}",
                # Port local fermé : la sonde TCP doit rester hors réseau.
                "NABLA_PREFLIGHT_HTTPS_HOSTS": "",
                "NO_COLOR": "1",
            }
            return subprocess.run(["bash", str(SCRIPT)], text=True,
                                  capture_output=True, env=env, check=False)

    def test_healthy_host_passes(self) -> None:
        result = self.run_preflight(
            pools="boot-pool\\tONLINE\\t15%%\\ncpool\\tONLINE\\t60%%\\n",
            boot_free=200 * GIB, apps_free=900 * GIB)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("host readiness preflight passed", result.stdout)

    def test_every_problem_is_reported_before_failing(self) -> None:
        result = self.run_preflight(
            pools="boot-pool\\tONLINE\\t15%%\\ncpool\\tDEGRADED\\t91%%\\n",
            boot_free=4 * GIB, apps_free=10 * GIB,
            addr="10.0.0.2/24", ping_rc=1)
        self.assertEqual(result.returncode, 1)
        for expected in ("pool cpool health=DEGRADED", "capacity=91%",
                         "boot-pool: 4 GiB free < 10 GiB",
                         "cpool/ix-apps: 10 GiB free < 50 GiB",
                         "br0 does not carry 172.17.0.24/24",
                         "default gateway 172.17.0.1 does not answer"):
            self.assertIn(expected, result.stderr)
        self.assertIn("6 problem(s)", result.stderr)

    def test_reboot_preflight_runs_host_readiness_before_any_mutation(self) -> None:
        script = (ROOT / "scripts/truenas/reboot-homelab.sh").read_text(encoding="utf-8")
        prepare = script.split('if [[ "${MODE}" == --prepare ]]; then', 1)[1]
        self.assertLess(prepare.index("host_readiness_preflight"),
                        prepare.index('mkdir -p "${STATE_ROOT}"'))
        check = script.split('if [[ "${MODE}" == --check ]]; then', 1)[1]
        self.assertIn("host_readiness_preflight", check.split("exit 0", 1)[0])
        bundle = (ROOT / "scripts/truenas/materialize-reboot-bundle.sh").read_text(encoding="utf-8")
        self.assertIn("scripts/truenas/preflight-host-readiness.sh", bundle)


if __name__ == "__main__":
    unittest.main()
