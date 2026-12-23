"""Contracts for the CrowdSec pfSense-Small cutover path."""

from __future__ import annotations

from pathlib import Path
import stat
import subprocess
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "apps" / "crowdsec" / "compose.yml"
README = ROOT / "apps" / "crowdsec" / "README.md"
ACQUIS = ROOT / "apps" / "crowdsec" / "acquis.d" / "security.yaml"
DIAGNOSE = ROOT / "scripts" / "truenas" / "diagnose-crowdsec-cutover.sh"
DEPLOY = ROOT / "scripts" / "truenas" / "deploy-crowdsec.sh"
PFSENSE_VERIFY = ROOT / "scripts" / "workstation" / "verify-crowdsec-pfsense.sh"

class CrowdSecCutoverContractTest(unittest.TestCase):
    def test_central_engine_uses_current_pinned_image_and_disables_spin_scenario(self) -> None:
        compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
        service = compose["services"]["crowdsec"]
        self.assertRegex(service["image"], r"^crowdsecurity/crowdsec:v1\.8\.3@sha256:[0-9a-f]{64}$")
        self.assertEqual("firewallservices/pf-scan-multi_ports", service["environment"]["DISABLE_SCENARIOS"])
        self.assertEqual(
            "crowdsecurity/suricata crowdsecurity/traefik"
            " crowdsecurity/appsec-virtual-patching crowdsecurity/appsec-generic-rules",
            service["environment"]["COLLECTIONS"],
        )
        # A reviewed engine upgrade must also update the two fail-closed operator gates.
        self.assertIn("crowdsecurity/crowdsec:v1.8.3", DEPLOY.read_text(encoding="utf-8"))
        self.assertIn("crowdsecurity/crowdsec:v1.8.3", DIAGNOSE.read_text(encoding="utf-8"))
        self.assertIn("healthcheck", service)
        self.assertIn("cscli lapi status", " ".join(service["healthcheck"]["test"]))

    def test_runtime_pool_is_operational_secret_source_without_vault_spof(self) -> None:
        compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
        service = compose["services"]["crowdsec"]
        runtime_file = service["env_file"][0]
        self.assertEqual(
            "/mnt/cpool/secrets/runtime/crowdsec/.env.secrets",
            runtime_file["path"],
        )
        self.assertFalse(runtime_file["required"])
        for script in (DIAGNOSE, DEPLOY):
            source = script.read_text(encoding="utf-8").lower()
            self.assertNotIn("bw unlock", source)
            self.assertNotIn("render_from_bitwarden", source)
            self.assertNotIn("vaultwarden/api", source)
        readme = README.read_text(encoding="utf-8")
        self.assertIn("optional operator-managed vault", readme)
        self.assertIn("operative secret source", readme)

    def test_lapi_and_metrics_remain_lan_bound(self) -> None:
        text = COMPOSE.read_text(encoding="utf-8")
        self.assertIn('"${CROWDSEC_LAPI_BIND_ADDRESS:-172.17.0.24}:${CROWDSEC_LAPI_PORT:-8084}:8080"', text)
        self.assertIn('"${CROWDSEC_METRICS_BIND_ADDRESS:-172.17.0.24}:${CROWDSEC_METRICS_PORT:-6060}:6060"', text)
        self.assertNotIn("0.0.0.0:${CROWDSEC_LAPI_PORT", text)

    def test_retired_pfsense_stream_is_no_longer_acquired(self) -> None:
        sources = [
            document
            for path in sorted(ACQUIS.parent.glob("*.yaml"))
            for document in yaml.safe_load_all(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual({"appsec", "file"}, {source["source"] for source in sources})
        self.assertNotIn("pfsense", str(sources).lower())
        [suricata] = yaml.safe_load_all(ACQUIS.read_text(encoding="utf-8"))
        self.assertEqual(["/logs/suricata/eve.json"], suricata["filenames"])

        compose = COMPOSE.read_text(encoding="utf-8")
        self.assertNotIn("/logs/pfsense", compose)
        self.assertIn("/mnt/cpool/secrets/runtime/crowdsec/.env.secrets", compose)
        self.assertNotIn("/mnt/cpool/crowdsec/.env.secrets", compose)

    def run_acquisition_gate(self, acquisition: str, metrics: str) -> str:
        """Run the real gate with docker and curl replaced by fixtures."""
        gate = DIAGNOSE.read_text(encoding="utf-8")
        gate = gate.split("printf '\\n==> Log acquisition\\n'\n", 1)[1].split("printf '\\n==> Central decisions", 1)[0]
        fixture = r"""
set -euo pipefail
ACQUISITION="$1" METRICS="$2" container_id=abc METRICS_HOST=h METRICS_PORT=1 failures=0 warnings=0
ok() { printf 'OK: %s\n' "$*"; }
warn() { warnings=$((warnings + 1)); }
error() { failures=$((failures + 1)); }
timeout() { printf '%s' "${ACQUISITION}"; }
curl() { printf '%s\n' "${METRICS}" >"${crowdsec_metrics_probe}"; }
""" + gate + "\nprintf 'failures=%s warnings=%s\\n' \"${failures}\" \"${warnings}\"\n"
        result = subprocess.run(
            ["bash", "-c", fixture, "fixture", acquisition, metrics],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()[-1]

    def test_acquisition_gate_accepts_suricata_and_refuses_pfsense(self) -> None:
        source = ACQUIS.read_text(encoding="utf-8")
        hits = 'cs_filesource_hits_total{acquis_type="suricata",source="/logs/suricata/eve.json"} '
        self.assertEqual("failures=0 warnings=0", self.run_acquisition_gate(source, hits + "42"))
        self.assertEqual("failures=0 warnings=1", self.run_acquisition_gate(source, hits + "0"))
        self.assertEqual("failures=1 warnings=0", self.run_acquisition_gate(source + 'query: {job="pfsense"}', hits + "42"))
        self.assertEqual("failures=1 warnings=1", self.run_acquisition_gate("", ""))

    def test_cutover_diagnostic_parses_with_bash(self) -> None:
        result = subprocess.run(
            ["bash", "-n", str(DIAGNOSE)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cutover_diagnostic_is_read_only_bounded_and_secret_safe(self) -> None:
        text = DIAGNOSE.read_text(encoding="utf-8")
        for expected in ("--runtime", "--check", "--accept", "truenas_app_state", "truenas_compose_container_id", "cscli lapi status", "expected healthy", "DISABLE_SCENARIOS", "firewallservices/pf-scan-multi_ports", "BOUNCER_KEY_PFSENSE_FIREWALL", "cscli bouncers list -o json", "PFSENSE_FIREWALL", "cs_filesource_hits_total", "172.17.0.24", "8084", "6060", "timeout 12"):
            self.assertIn(expected, text)
        self.assertIn("value redacted", text)
        self.assertEqual(text.count("CrowdSec cutover summary"), 1)
        self.assertEqual(text.count("==> Log acquisition"), 1)
        self.assertTrue(text.rstrip().endswith("((failures == 0))"))
        self.assertNotRegex(
            text,
            r"(?m)^\\s*(?:sudo\\s+)?cscli\\s+bouncers\\s+add\\b",
        )
        self.assertNotRegex(
            text,
            r"(?m)^\\s*(?:sudo\\s+)?midclt\\s+call\\s+-j\\s+app\\.redeploy\\b",
        )
        self.assertNotRegex(
            text,
            r"(?m)^\\s*(?:sudo\\s+)?docker\\s+restart\\b",
        )
        self.assertNotRegex(
            text,
            r"(?m)^\\s*(?:sudo\\s+)?service\\s+\\S+\\s+restart\\b",
        )

    def test_central_last_pull_is_not_misreported_as_pfsense_origin(self) -> None:
        text = DIAGNOSE.read_text(encoding="utf-8")
        self.assertIn("crowdsec_bouncer_last_pull_provenance=NOT_VERIFIED", text)
        self.assertIn("a credential preflight may set it", text)
        self.assertIn("verify a post-cutover pfSense-origin pull", text)

    def test_deployer_is_scoped_fail_closed_and_never_mutates_pfsense(self) -> None:
        text = DEPLOY.read_text(encoding="utf-8")

        for expected in (
            "--check",
            "--apply",
            "truenas_reconcile_custom_app",
            "truenas_wait_app_running",
            "truenas_lifecycle_errors_since",
            "/mnt/cpool/secrets/runtime/crowdsec/.env.secrets",
            "DISABLE_SCENARIOS: firewallservices/pf-scan-multi_ports",
            'git -C "${ROOT}" diff --quiet -- apps/crowdsec',
            '"${DIAGNOSE}" --runtime',
            "warn_check",
            "pfSense cutover remains blocked",
        ):
            self.assertIn(expected, text)

        self.assertNotIn("git fetch", text)
        self.assertNotIn("docker pull", text)
        self.assertNotIn(
            'fail_check "canonical CrowdSec runtime file missing or empty',
            text,
        )
        self.assertNotIn("cscli bouncers add", text)
        self.assertNotIn("cscli bouncers delete", text)
        self.assertNotRegex(text, r"(?m)^\\s*ssh\\s+.*pfsense")

    def test_deployer_reports_runtime_without_shared_app_summary_helper(self) -> None:
        text = DEPLOY.read_text(encoding="utf-8")

        self.assertNotIn("truenas_app_summary", text)
        self.assertIn("truenas_app_state", text)
        self.assertIn("truenas_compose_container_id", text)
        self.assertIn("crowdsec_app_state=%s", text)
        self.assertIn("crowdsec_container_id=%s image=%s health=%s", text)

    def test_deployer_keeps_executable_bit(self) -> None:
        self.assertTrue(DEPLOY.stat().st_mode & stat.S_IXUSR)

    def test_cutover_diagnostic_keeps_executable_bit(self) -> None:
        self.assertTrue(DIAGNOSE.stat().st_mode & stat.S_IXUSR)

    def test_pfsense_small_verifier_is_read_only_remote_lapi_aware(self) -> None:
        text = PFSENSE_VERIFY.read_text(encoding="utf-8")

        for expected in (
            "http://172.17.0.24:8084",
            "crowdsec_firewall onestatus",
            "pgrep -x crowdsec",
            "crowdsec_blacklists",
            "crowdsec6_blacklists",
            "--preflight",
            "--accept",
            "--require-nonempty-table",
            "acceptable only when the central LAPI has no active ban decisions",
            "BatchMode=yes",
            "nc -z -w 3",
            "legacy local LAPI",
            'sub(/^[^:]*:[[:space:]]*/, "", line)',
            'single=sprintf("%c",39)',
            'if (length(line) >= 2 && first == last',
        ):
            self.assertIn(expected, text)

        result = subprocess.run(
            ["bash", "-n", str(PFSENSE_VERIFY)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(PFSENSE_VERIFY.stat().st_mode & stat.S_IXUSR)
        self.assertNotRegex(text, r"(?m)^\\s*(?:service|pfctl).*\\b(?:restart|start|add|delete)\\b")
        self.assertNotIn("cscli bouncers add", text)

    def test_crowdsec_preflight_does_not_require_legacy_engine_stopped(self) -> None:
        source = PFSENSE_VERIFY.read_text(encoding="utf-8")
        self.assertIn('if [ "${mode}" = "--preflight" ]; then', source)
        self.assertIn("legacy local CrowdSec Security Engine still running; expected before controlled cutover", source)
        self.assertIn("Small-mode acceptance requires it stopped", source)
        self.assertIn('crowdsec_bouncer_api_url=%s', source)

    def test_runbook_requires_preflight_before_pfsense_small_cutover(self) -> None:
        text = " ".join(README.read_text(encoding="utf-8").split())
        self.assertIn("diagnose-crowdsec-cutover.sh --runtime", text)
        self.assertIn("diagnose-crowdsec-cutover.sh --check", text)
        self.assertIn("diagnose-crowdsec-cutover.sh --accept", text)
        self.assertIn("verify-crowdsec-pfsense.sh", text)
        self.assertIn("DISABLE_SCENARIOS", text)
        self.assertIn("firewallservices/pf-scan-multi_ports", text)
        self.assertIn("max_attempts=19900000", text)
        self.assertIn("max_sigclosed=0", text)
        self.assertIn("Do not re-enable the pfSense Security Engine", text)

if __name__ == "__main__":
    unittest.main()
