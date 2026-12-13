from __future__ import annotations

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/verify-app-runtime-health.sh"


def container(name: str, status: str, health: str | None = None,
              exit_code: int = 0, depends: str | None = None,
              started: str = "2026-01-01T00:00:00.5Z") -> dict[str, object]:
    state: dict[str, object] = {"Status": status, "ExitCode": exit_code, "StartedAt": started}
    if health:
        state["Health"] = {"Status": health}
    labels = {"com.docker.compose.depends_on": depends} if depends else {}
    return {"Name": f"/{name}", "State": state, "Config": {"Labels": labels}}


class VerifyAppRuntimeHealthTests(unittest.TestCase):
    """docker et midclt simulés : un seul docker inspect par cycle."""

    def run_check(self, app_state: str, containers: list[dict[str, object]]) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp)
            (bin_dir / "inspect.json").write_text(json.dumps(containers), encoding="utf-8")
            ids = " ".join(f"id{i}" for i in range(len(containers)))
            stubs = {
                "midclt": f"echo '[{{\"id\":\"demo\",\"state\":\"{app_state}\"}}]'",
                "docker": f"""case "$1" in
  ps) [[ "$*" == *--format* ]] && echo "  demo" || printf '%s\\n' {ids} ;;
  inspect) cat "{bin_dir}/inspect.json" ;;
esac""",
                "sleep": "exit 0",
            }
            for name, body in stubs.items():
                path = bin_dir / name
                path.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
                path.chmod(0o755)
            env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
                   "NABLA_APP_HEALTH_TIMEOUT_SECONDS": "1", "NO_COLOR": "1"}
            return subprocess.run(["bash", str(SCRIPT), "demo"], text=True,
                                  capture_output=True, env=env, check=False)

    def test_healthy_service_and_successful_initializer_pass(self) -> None:
        result = self.run_check("RUNNING", [
            container("demo", "running", "healthy"),
            container("demo-migrate", "exited", exit_code=0),
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OK: demo RUNNING with stable containers", result.stdout)

    def test_failed_initializer_or_unhealthy_service_fails(self) -> None:
        for broken in (container("demo-migrate", "exited", exit_code=1),
                       container("demo-worker", "running", "unhealthy")):
            with self.subTest(broken=broken["Name"]):
                result = self.run_check("RUNNING", [container("demo", "running", "healthy"), broken])
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("HINT", result.stderr)

    def test_fresh_container_without_healthcheck_is_not_yet_stable(self) -> None:
        # Boucle de crash : « Up Less than a second » ne doit pas valider l'App.
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.123456789Z")
        result = self.run_check("RUNNING", [
            container("demo", "running", "healthy"),
            container("demo-mcp", "running", started=now),
        ])
        self.assertEqual(result.returncode, 1)
        self.assertIn("did not become stable", result.stderr)

    def test_stranded_created_container_is_named_with_its_recovery(self) -> None:
        # 13/12/2026 : scrutiny-collector resté Created après le crash dockerd.
        result = self.run_check("DEPLOYING", [
            container("scrutiny", "running", "healthy"),
            container("scrutiny-collector", "created", depends="scrutiny:service_healthy:false"),
        ])
        self.assertEqual(result.returncode, 1)
        self.assertIn("HINT: scrutiny-collector created but never started", result.stderr)
        self.assertIn("app.stop then app.start demo", result.stderr)

    def test_created_container_waiting_for_unhealthy_dependency_is_not_stranded(self) -> None:
        result = self.run_check("DEPLOYING", [
            container("db", "running", "unhealthy"),
            container("api", "created", depends="db:service_healthy:false"),
        ])
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("HINT", result.stderr)


if __name__ == "__main__":
    unittest.main()
