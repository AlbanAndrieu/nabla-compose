"""Hermetic PQC producer/consumer contracts; no scanner or network."""
from copy import deepcopy
from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SECURITY = ROOT / "scripts/security"
PQC = runpy.run_path(str(SECURITY / "run-public-pqc-scan.py"))
TLS = runpy.run_path(str(SECURITY / "pull-ctem-tls-artifact.py"))
TARGETS = PQC["TARGETS"]
REF = "nabla-compose/pqcscan-tls/12345"


def raw_report():
    return {"version": "0.8.0", "scan_type": "Tls", "results": [
        {"Tls": {"targetspec": {"host": target.rsplit(":", 1)[0], "port": 443},
                 "error": None, "pqc_supported": True, "hybrid_algos": ["X25519MLKEM768"],
                 "pqc_algos": [], "addr": "PRIVATE_ADDR"}} for target in TARGETS]}


def bundle(companion=None, extra=None):
    tls = {"vantage": "external-runner-required", "result": "OBSERVED_NOT_CERTIFIED",
           "results": [{"target": target, "status": "OBSERVED_NOT_CERTIFIED",
                        "findings": [{"id": "TLS1", "severity": "HIGH"}]} for target in TARGETS]}
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("public-tls-audit.json", json.dumps(tls))
        if companion is not None:
            archive.writestr("public-pqc-scan.json", json.dumps(companion))
        if extra is not None:
            archive.writestr(extra, "{}")
    return stream.getvalue()


def complete():
    return {"scan_run_ref": REF, "status": "OBSERVED_NOT_CERTIFIED",
            "results": PQC["project"](raw_report())}


class PqcTlsContract(unittest.TestCase):
    def test_exact_scope_and_privacy(self):
        report = complete()
        self.assertEqual({row["target"] for row in report["results"]}, set(TARGETS))
        self.assertNotIn("PRIVATE_ADDR", json.dumps(report))
        PQC["CONTRACT"]["validate_complete"](report, TARGETS, REF)

    def test_rejects_duplicate_and_foreign_targets(self):
        for host in (TARGETS[0].rsplit(":", 1)[0], "outside.invalid"):
            report = raw_report()
            report["results"][1]["Tls"]["targetspec"]["host"] = host
            with self.subTest(host=host), self.assertRaises(ValueError):
                PQC["project"](report)

    def test_rejects_wrong_types_unknown_groups_and_inconsistent_support(self):
        for fields in ({"pqc_supported": "false"}, {"pqc_supported": False},
                       {"hybrid_algos": None}, {"hybrid_algos": ["PRIVATE"]},
                       {"hybrid_algos": ["X25519MLKEM768"] * 2}, {"pqc_algos": ["X25519MLKEM768"]}):
            report = raw_report()
            report["results"][0]["Tls"].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                PQC["project"](report)

    def test_no_pqc_support_is_observation_not_completion_failure(self):
        raw = raw_report()
        raw["results"][0]["Tls"].update(pqc_supported=False, hybrid_algos=[])
        report = {**complete(), "results": PQC["project"](raw)}
        PQC["CONTRACT"]["validate_complete"](report, TARGETS, REF)
        self.assertEqual(sum(row["severity"] == "high" for row in report["results"]), 1)

    def test_missing_and_failed_targets_are_incomplete(self):
        for failed in (False, True):
            raw = raw_report()
            if failed:
                raw["results"][0]["Tls"]["error"] = "PRIVATE_ERROR"
            else:
                raw["results"].pop()
            rows = PQC["project"](raw)
            self.assertNotIn("PRIVATE_ERROR", json.dumps(rows))
            with self.assertRaises(ValueError):
                PQC["CONTRACT"]["validate_complete"]({**complete(), "results": rows}, TARGETS, REF)

    def test_native_version_and_scan_type(self):
        for field, value in (("version", "9.9"), ("scan_type", "Ssh"), ("results", {})):
            report = raw_report()
            report[field] = value
            with self.assertRaises(ValueError):
                PQC["project"](report)

    def test_scanner_process_success_timeout_malformed_and_partial(self):
        for mode in ("success", "timeout", "duplicate", "missing", "malformed", "nonzero"):
            def fake(command, **kwargs):
                self.assertEqual(kwargs["timeout"], 300)
                self.assertEqual(kwargs["umask"], 0o077)
                if mode == "timeout":
                    raise PQC["subprocess"].TimeoutExpired("pqcscan", 300)
                output = Path(command[command.index("-o") + 1])
                raw = raw_report()
                if mode == "duplicate":
                    raw["results"][1] = deepcopy(raw["results"][0])
                elif mode == "missing":
                    raw["results"].pop()
                output.write_text('{"results": [], "results": []}' if mode == "malformed" else json.dumps(raw))
                output.chmod(0o600)
                return type("Exit", (), {"returncode": 1 if mode == "nonzero" else 0})()
            with self.subTest(mode=mode), patch.dict("os.environ", {"GITHUB_RUN_ID": "12345"}), patch.object(PQC["subprocess"], "run", side_effect=fake):
                report = PQC["scan"](Path("pqcscan"))
                self.assertEqual(report["status"], "OBSERVED_NOT_CERTIFIED" if mode == "success" else "INCOMPLETE")

    def test_bundle_legacy_and_companion(self):
        expected = len(TARGETS)
        self.assertEqual(TLS["project"](bundle())["REVIEW_LEGACY_PROTOCOL"], expected)
        self.assertEqual(TLS["project"](bundle(complete()), run_id=12345)["REVIEW_LEGACY_PROTOCOL"], expected)

    def test_bundle_rejects_unbound_incomplete_or_extra(self):
        for change in ({"status": "INCOMPLETE"}, {"scan_run_ref": "nabla-compose/pqcscan-tls/1"},
                       {"results": complete()["results"][:-1]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                TLS["project"](bundle({**complete(), **change}), run_id=12345)
        with self.assertRaises(ValueError):
            TLS["project"](bundle(complete(), "../private.json"), run_id=12345)
        with self.assertRaises(ValueError):
            TLS["project"](bundle(complete()))

    def test_bundle_rejects_duplicate_target(self):
        report = complete()
        report["results"][1] = deepcopy(report["results"][0])
        with self.assertRaises(ValueError):
            TLS["project"](bundle(report), run_id=12345)

    def test_collector_uses_only_latest_actual_run(self):
        now = datetime.now(timezone.utc)
        run = {"id": 12345, "name": TLS["NAME"], "event": "workflow_dispatch",
               "head_branch": "master", "head_sha": "a" * 40, "status": "completed",
               "run_attempt": 1, "created_at": now.isoformat()}
        calls = []
        job = {"name": TLS["JOB"], "run_id": 12345, "status": "completed", "conclusion": "success"}

        def fetch(route):
            calls.append(route)
            if "/workflows/" in route:
                return {"workflow_runs": [run, {**run, "id": 12344}]}
            if route.endswith("/12345/jobs?per_page=100"):
                return {"jobs": [job]}
            if route.endswith("/runs/12345"):
                return run
            if route.endswith("/12345/artifacts"):
                return {"artifacts": [{"id": 7, "name": "public-tls-audit-12345",
                                      "expired": False, "size_in_bytes": 1000}]}
            self.fail("unexpected fallback")
            raise AssertionError("unexpected fallback")

        result = TLS["collect"](fetch, lambda route: bundle(complete()), now)
        self.assertEqual(result["policy_counts"]["REVIEW_LEGACY_PROTOCOL"], len(TARGETS))
        self.assertFalse(result["compliance_verified"])
        with self.assertRaises(ValueError):
            TLS["collect"](fetch, lambda route: bundle({**complete(), "status": "INCOMPLETE"}), now)
        job["conclusion"] = "failure"
        result = TLS["collect"](fetch, lambda route: self.fail("must not download"), now)
        self.assertEqual(result["coverage"], "INCOMPLETE")
        self.assertIsNone(result["policy_counts"])
        self.assertFalse(any("12344" in route for route in calls))

    def test_private_report_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            path.write_text("previous")
            with patch.dict("os.environ", {"GITHUB_RUN_ID": "12345"}), patch("sys.argv", ["pqc", "--scanner", "/nonexistent-pqc", "--output", str(path)]):
                self.assertEqual(PQC["main"](), 3)
            self.assertEqual(path.read_text(), "previous")

    def test_cli_writes_incomplete_receipt_and_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            with patch.dict("os.environ", {"GITHUB_RUN_ID": "12345"}), patch("sys.argv", ["pqc", "--scanner", "/nonexistent-pqc", "--output", str(path)]):
                self.assertEqual(PQC["main"](), 3)
            self.assertEqual(json.loads(path.read_text())["status"], "INCOMPLETE")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
