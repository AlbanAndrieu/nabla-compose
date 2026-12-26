"""Purely offline, read-only CTEM provenance and failure-mode tests."""
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/security/ctem-private-dashboard.py"
spec = importlib.util.spec_from_file_location("ctem_dashboard", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)


def evidence(execution="CI_SUCCESS", run_id=123, artifact="AVAILABLE", imported="API_ACKNOWLEDGED_UNVERIFIED"):
    github = {"schema_version": 1, "generated_at": NOW.isoformat(), "controls": [
        {"id": "alban-nuclei", "execution": execution, "freshness": "FRESH",
         "artifact": artifact, "run_id": run_id},
        {"id": "plumber", "execution": "UNVERIFIED", "run_id": None,
         "artifact": "NOT_APPLICABLE"}]}
    private = {"schema_version": 1, "generated_at": NOW.isoformat(), "records": [
        {"source": "site-alban", "scanner": "nuclei", "run_id": 123,
         "state": "STAGED", "freshness": "FRESH", "import": imported}]}
    return github, private


class DashboardTests(unittest.TestCase):
    def test_verified_counts_do_not_pass_scan_and_expire_after_24_hours(self):
        gh, private = evidence()
        record = private["records"][0]
        record.update(findings={"critical": 2, "high": 0}, findings_verified=True,
                      findings_observed_at=NOW.isoformat())
        row = module.build(gh, private, NOW)["controls"][0]
        self.assertEqual(row["findings"], {"critical": 2, "high": 0})
        self.assertFalse(row["scan_validated"])
        record["findings_observed_at"] = (NOW - timedelta(hours=25)).isoformat()
        self.assertIsNone(module.build(gh, private, NOW)["controls"][0]["findings"])

    def test_stale_ci_remains_historical_not_current(self):
        gh, private = evidence()
        gh["controls"][0]["freshness"] = "STALE"
        row = module.build(gh, private, NOW)["controls"][0]
        self.assertEqual(row["freshness"], "STALE")
        self.assertNotEqual(row["coverage"], "STAGED_NOT_VALIDATED")

    def test_api_ack_never_means_live_or_scan_pass(self):
        gh, private = evidence()
        report = module.build(gh, private, NOW)
        nuclei = report["controls"][0]
        self.assertEqual(nuclei["coverage"], "STAGED_NOT_VALIDATED")
        self.assertEqual(nuclei["import"], "API_ACKNOWLEDGED_UNVERIFIED")
        self.assertIsNone(nuclei["findings"])
        self.assertFalse(nuclei["scan_validated"])
        self.assertEqual(report["controls"][1]["category"], "SERVICE")

    def test_failed_latest_run_invalidates_old_staged_artifact(self):
        gh, private = evidence(execution="CI_FAILED")
        x = module.build(gh, private, NOW)["controls"][0]
        self.assertEqual(x["coverage"], "CI_FAILED")
        self.assertEqual(x["import"], "NOT_VERIFIED")

    def test_run_id_must_match(self):
        gh, private = evidence(run_id=124)
        self.assertEqual(module.build(gh, private, NOW)["controls"][0]["coverage"],
                         "AWAITING_PRIVATE_EVIDENCE")

    def test_missing_artifact_never_gives_coverage(self):
        gh, private = evidence(artifact="MISSING")
        self.assertEqual(module.build(gh, private, NOW)["controls"][0]["coverage"],
                         "UNVERIFIED")

    def test_stale_report_fails_closed(self):
        gh, private = evidence()
        private["generated_at"] = (NOW - timedelta(days=9)).isoformat()
        x = module.build(gh, private, NOW)
        self.assertFalse(x["private_report_fresh"])
        self.assertEqual(x["controls"][0]["coverage"], "STALE_OR_MISSING_REPORT")

    def test_duplicate_private_receipt_does_not_choose_best(self):
        gh, private = evidence()
        private["records"].append(dict(private["records"][0]))
        self.assertEqual(module.build(gh, private, NOW)["controls"][0]["coverage"],
                         "AMBIGUOUS_EVIDENCE")

    def test_html_escapes_untrusted_control_id(self):
        gh, private = evidence()
        gh["controls"].append({"id": "<script>alert(1)</script>"})
        self.assertNotIn("<script>", module.html_view(module.build(gh, private, NOW)))

    def test_private_input_refuses_group_permissions_and_symlinks(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "input.json"
            p.write_text(json.dumps({"ok": True}))
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                module.load_private_json(p)
            p.chmod(0o600)
            self.assertEqual(module.load_private_json(p), {"ok": True})
            s = Path(root) / "link.json"
            s.symlink_to(p)
            with self.assertRaises(ValueError):
                module.load_private_json(s)

    def test_private_outputs_atomic_0600(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)
            p.chmod(0o700)
            out = p / "ctem-status.json"
            module.write_private(out, "{}")
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
            self.assertEqual(out.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
