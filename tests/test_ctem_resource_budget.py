"""Offline resource, scope and evidence contracts for CTEM pilots."""
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MOD = runpy.run_path(str(ROOT / "scripts/security/run-ctem-prowler-azure.py"))
TENANT = "12345678-1234-1234-1234-123456789abc"
SUBSCRIPTION = "87654321-4321-4321-4321-cba987654321"
SHA = "sha256:" + "a" * 64
NAME = "ctem-prowler-" + "a" * 32


def record(status="PASS", account=SUBSCRIPTION, org=TENANT, provider="azure"):
    return {"cloud": {"provider": provider, "account": {"uid": account},
                      "org": {"uid": org}},
            "status_code": status, "finding_info": {"uid": "fixture"}}


class CtemResources(unittest.TestCase):
    def test_scanner_scope_and_no_cloud_upload(self):
        args = MOD["command"](TENANT, SUBSCRIPTION, SHA, NAME)
        self.assertIn("--no-deps", args)
        self.assertIn("--sp-env-auth", args)
        self.assertEqual(args[args.index("--subscription-ids") + 1], SUBSCRIPTION)
        self.assertEqual(args[args.index("--pull") + 1], "never")
        self.assertNotIn("--ignore-exit-code-3", args)
        self.assertNotIn("--send-to-prowler-cloud", args)
        for t, s, d, n in (
            ("invalid", SUBSCRIPTION, SHA, NAME), (TENANT, "--all", SHA, NAME),
            (TENANT, SUBSCRIPTION, "latest", NAME),
            (TENANT, SUBSCRIPTION, SHA, "other"),
        ):
            with self.subTest(t=t, s=s, d=d, n=n), self.assertRaises(ValueError):
                MOD["command"](t, s, d, n)

    def test_missing_headroom_is_not_zero_or_safe(self):
        self.assertEqual(MOD["available_kib"]("MemAvailable: 3145728 kB\n"),
                         MOD["MIN_AVAILABLE_KIB"])
        for bad in ("MemFree: 1 kB\n", "MemAvailable: -1 kB\n",
                    "MemAvailable: 1 kB\nMemAvailable: 2 kB\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                MOD["available_kib"](bad)

    def test_reports_require_matching_tenant_and_subscription_or_tenant_check(self):
        rows = [record(), record("FAIL", account=TENANT), record("MANUAL")]
        self.assertEqual(MOD["report_counts"](json.dumps(rows).encode(), TENANT, SUBSCRIPTION),
                         {"PASS": 1, "FAIL": 1, "MANUAL": 1, "MUTED": 0})
        for rows in ([], [record(provider="github")], [record(org=SUBSCRIPTION)],
                     [record(account="different")], [record(status="UNKNOWN")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                MOD["report_counts"](json.dumps(rows).encode(), TENANT, SUBSCRIPTION)

    def test_disconnected_run_denied_before_docker_or_secret_read(self):
        run = MOD["run"]
        with patch.dict(run.__globals__, {"ROOT": Path("/tmp/disconnected")}), \
                patch("subprocess.run") as launch:
            with self.assertRaisesRegex(ValueError, "canonical TrueNAS"):
                run(TENANT, SUBSCRIPTION, SHA)
            launch.assert_not_called()

    def test_prowler_receipt_has_non_secret_manual_correlation_id(self):
        tool = MOD["ATTRIBUTION"]
        ref = tool["scan_run_ref"](
            "prowler", {"NABLA_SCAN_RUN_ID": "manual-" + "a" * 32}
        )
        self.assertEqual(ref, "nabla-compose/prowler/manual-" + "a" * 32)
        source = (ROOT / "scripts/security/run-ctem-prowler-azure.py").read_text()
        self.assertIn('"scan_run_ref": ref', source)

    def test_low_resource_compose_contracts(self):
        root = ROOT / "config/security/ctem"
        prowler = (root / "prowler.compose.yml").read_text()
        self.assertIn("mem_limit: 1024m", prowler)
        self.assertIn("cpus: 1.0", prowler)
        self.assertIn('driver: "none"', prowler)
        self.assertNotIn("docker.sock", prowler.split("services:", 1)[1])
        self.assertNotIn("ports:", prowler.split("services:", 1)[1])
        oasm = (root / "oasm-isolated.override.yml").read_text()
        self.assertIn("replicas: 1", oasm)
        self.assertIn('WORKER_MAX_CONCURRENCY: "1"', oasm)
        self.assertIn("mem_limit: 512m", oasm)
        self.assertIn("127.0.0.1:16276:16276", oasm)
        self.assertIn("never run this override against the TrueNAS", oasm)


if __name__ == "__main__":
    unittest.main()
