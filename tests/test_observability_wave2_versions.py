"""Offline regression for reviewed H05 observability image patches.

This contract validates source parity; it does not prove a running TrueNAS App.
"""

from __future__ import annotations

from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
GATUS = ROOT / "apps/gatus/compose.yml"
PROM = ROOT / "apps/prometheus/compose.yml"
LOKI = ROOT / "apps/grafana/compose.yml"
PROMTOOL = ROOT / "scripts/prometheus/check-config.sh"
WORKFLOW = ROOT / ".github/workflows/observability-ci.yml"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class ObservabilityWave2VersionsTest(unittest.TestCase):
    def test_gatus_patch_and_lan_resolver_are_preserved(self) -> None:
        source = text(GATUS)
        self.assertIn("image: ghcr.io/twin/gatus:v5.38.0", source)
        self.assertIn("- 172.17.0.24", source)
        self.assertIn("/mnt/cpool/gatus:/data", source)
        self.assertIn("/mnt/cpool/secrets/runtime/gatus/.env.secrets", source)
        self.assertIn("no-new-privileges:true", source)

    def test_prometheus_image_is_identical_in_compose_promtool_and_ci(self) -> None:
        compose, validation, ci = map(text, (PROM, PROMTOOL, WORKFLOW))
        self.assertIn("prom/prometheus:${PROMETHEUS_IMG:-v3.17.0@sha256:", compose)
        self.assertIn("prom/prometheus:${PROMETHEUS_IMG:-v3.17.0@sha256:", validation)
        self.assertIn("prom/prometheus:v3.17.0", ci)
        self.assertIn("/mnt/cpool/prometheus/data:/prometheus", compose)
        self.assertIn("check config /etc/prometheus/prometheus.yml", validation)
        self.assertIn("synthetic-ci-only-token", ci)

    def test_loki_image_is_identical_in_compose_and_ci(self) -> None:
        source, ci = text(LOKI), text(WORKFLOW)
        self.assertIn("image: grafana/loki:3.7.11", source)
        self.assertIn("grafana/loki:3.7.11", ci)
        self.assertIn("/mnt/cpool/loki:/loki", source)
        self.assertIn("-verify-config=true", ci)

    def test_tempo_major_upgrade_keeps_monolithic_private_storage(self) -> None:
        service = yaml.safe_load(text(LOKI))["services"]["tempo"]
        self.assertRegex(service["image"], r"^grafana/tempo:3[.]\d+[.]\d+@sha256:[0-9a-f]{64}$")
        self.assertEqual(service["command"], ["-target=all", "-config.file=/etc/tempo/config.yml"])
        self.assertNotIn("ports", service)
        self.assertIn("/mnt/cpool/tempo:/var/tempo", service["volumes"])
        self.assertIn("./config/tempo.yml:/etc/tempo/config.yml:ro", service["volumes"])
        config = yaml.safe_load(text(LOKI.parent / "config/tempo.yml"))
        self.assertEqual(config["storage"]["trace"]["backend"], "local")
        self.assertEqual(config["storage"]["trace"]["wal"]["path"], "/var/tempo/wal")
        self.assertEqual(config["storage"]["trace"]["local"]["path"], "/var/tempo/traces")
        self.assertFalse({"ingester", "ingester_client", "compactor", "metrics_generator_client", "ingest"} & set(config))
        self.assertEqual(config["server"]["http_listen_port"], 3200)
        self.assertEqual(config["distributor"]["receivers"]["otlp"]["protocols"]["grpc"]["endpoint"], "0.0.0.0:4317")

    def test_tempo_ci_reads_compose_pin_and_validates_without_starting(self) -> None:
        workflow = yaml.load(text(WORKFLOW), Loader=yaml.BaseLoader)
        step = next(s for s in workflow["jobs"]["validate"]["steps"] if s["name"].startswith("Validate Tempo"))
        run = step["run"]
        for marker in ('["services"]["tempo"]["image"]', "@sha256:", "docker pull", '--pull=never',
                       "--network none", "--read-only", "--cap-drop ALL", "no-new-privileges",
                       "/config/tempo.yml:ro", "-target=all", "-config.verify=true"):
            self.assertIn(marker, run)
        self.assertNotIn("verify-errors-only", run)
        self.assertNotIn("/mnt/cpool", run)
        self.assertNotIn("continue-on-error", step)

    def test_observability_ci_can_be_a_required_check(self) -> None:
        # Path filter: check never reported, PR blocked. Skipped job: counted as passed.
        workflow = yaml.load(text(WORKFLOW), Loader=yaml.BaseLoader)
        pull_request = workflow["on"]["pull_request"]
        self.assertEqual(pull_request["branches"], ["master"])
        self.assertLessEqual({"opened", "synchronize", "reopened"}, set(pull_request["types"]))
        self.assertFalse({"paths", "paths-ignore"} & set(pull_request))
        job = workflow["jobs"]["validate"]
        self.assertEqual(job["name"], "Alloy / Loki / Prometheus contract")
        # The ruleset waits for this exact name: renaming the job alone would block every PR.
        ruleset = text(ROOT / "infrastructure/github/terragrunt.hcl").split('"nabla-compose" = {')[1].split("\n    }")[0]
        self.assertIn(f'"{job["name"]}" = 15368', ruleset)
        self.assertNotIn("if", job)
        for step in job["steps"]:
            self.assertFalse({"if", "continue-on-error"} & set(step), step["name"])

    def test_prometheus_validator_is_shell_checked_in_observability_ci(self) -> None:
        ci = text(WORKFLOW)
        self.assertIn(
            "bash -n scripts/observability/*.sh scripts/prometheus/check-config.sh",
            ci,
        )
        self.assertIn("scripts/prometheus/check-config.sh", ci)

    def test_retired_image_defaults_are_not_left_in_operational_sources(self) -> None:
        # The runbook retains old tags for comparison; only runtime/CI matter.
        for path, retired in (
            (GATUS, "ghcr.io/twin/gatus:v5.36.0"),
            (PROM, "${PROMETHEUS_IMG:-v3.13.2}"),
            (PROMTOOL, "${PROMETHEUS_IMG:-v3.13.2}"),
            (LOKI, "grafana/loki:3.7.6"),
            (WORKFLOW, "prom/prometheus:v3.13.2"),
            (WORKFLOW, "grafana/loki:3.7.6"),
        ):
            with self.subTest(path=path, image=retired):
                self.assertNotIn(retired, text(path))

    def test_prometheus_deprecated_remote_write_series_not_in_rules(self) -> None:
        # Prometheus 3.16 removed the four v2 remote-write metadata counters.
        forbidden = r"prometheus_remote_storage_metadata_(?:total|failed_total|retried_total|bytes_total)"
        rules = ROOT / "apps/prometheus/rules"
        for path in rules.glob("*.yml"):
            with self.subTest(path=path.name):
                self.assertIsNone(re.search(forbidden, text(path)))

    def test_runbook_requires_recovery_proof_before_runtime_acceptance(self) -> None:
        runbook = text(ROOT / "docs/runbooks/observability-wave2-2026-12-05.md")
        for marker in ("NOT_RUN", "rollback", "Gatus", "Prometheus", "Loki",
                       "3.16.0", "3.7.11", "5.38.0", "H17", "H05"):
            with self.subTest(marker=marker):
                self.assertIn(marker, runbook)


if __name__ == "__main__":
    unittest.main()
