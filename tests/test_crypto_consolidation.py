"""Offline behavior: no networks, private files and synthetic Actions data."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SECURITY = ROOT / "scripts/security"
EVIDENCE = runpy.run_path(str(SECURITY / "crypto-scan-evidence.py"))
DASH = runpy.run_path(str(SECURITY / "ctem-private-dashboard.py"))
LAN = runpy.run_path(str(SECURITY / "run-lan-ssh-audit.py"))
TLS = runpy.run_path(str(SECURITY / "pull-ctem-tls-artifact.py"))
NOW = datetime.now(timezone.utc)
ENTITY = "component:default/example"
CAT = {"revision": "abc", "active_refs": {ENTITY}}


def zip_fixture():
    report = {"vantage": "external-runner-required", "result": "OBSERVED_NOT_CERTIFIED",
              "results": [{"target": host, "status": "OBSERVED_NOT_CERTIFIED",
                           "findings": [{"id": "TLS1", "severity": "HIGH",
                                         "finding": "DO_NOT_COPY"}]}
                          for host in TLS["TLS"]["TARGETS"]]}
    archive = BytesIO()
    with ZipFile(archive, "w") as stream:
        stream.writestr("public-tls-audit.json", json.dumps(report))
    return archive.getvalue()


def mock_api(conclusion):
    base = {"name": TLS["NAME"], "event": "workflow_dispatch",
            "head_branch": "master", "head_sha": "a" * 40, "status": "completed",
            "run_attempt": 1, "created_at": NOW.isoformat()}
    runs = [dict(base, id=rid) for rid in (99, 98)]
    calls = []

    def fetch(route):
        calls.append(route)
        if "/workflows/" in route:
            return {"workflow_runs": runs}
        if "/99/jobs" in route:
            return {"jobs": [{"name": TLS["JOB"], "run_id": 99,
                              "status": "completed", "conclusion": "skipped"}]}
        if "/98/jobs" in route:
            return {"jobs": [{"name": TLS["JOB"], "run_id": 98,
                              "status": "completed", "conclusion": conclusion}]}
        if route.endswith("/runs/98"):
            return runs[1]
        if route.endswith("/runs/98/artifacts"):
            return {"artifacts": [{"name": "public-tls-audit-98", "id": 13,
                                   "expired": False, "size_in_bytes": 1000}]}
        raise AssertionError("unexpected route")

    return fetch, calls


class CryptoConsolidation(unittest.TestCase):
    def stage(self, directory, scanner, segment, raw, code=0, stamp=NOW):
        path = directory / "raw"
        path.write_text(json.dumps(raw))
        path.chmod(0o600)
        receipts = directory / "receipts"
        receipts.mkdir(mode=0o700, exist_ok=True)
        return EVIDENCE["stage"](scanner, path, receipts, entity=ENTITY, revision="abc",
                                 segment=segment, version="1", exit_code=code,
                                 observed_at=stamp.isoformat(), catalog=CAT)

    def test_internal_keys_recomputed_and_segment_isolated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = {"schema": "nabla.ssh-public-inventory.v1",
                   "scope": "current-user-and-host-public-files",
                   "status": "OBSERVED_NOT_CERTIFIED", "errors": 0,
                   "authorization_verified": False, "negotiation_verified": False,
                   "keys": [{"algorithm": "RSA", "bits": 1024, "scope": "user_public",
                             "classical": "MODERN", "fingerprint": "DO_NOT_COPY"}]}
            receipt = self.stage(root, "ssh-key-inventory", "workstation", raw)
            self.assertEqual(receipt["policy"]["counts"], {"LEGACY_REVIEW": 1})
            self.assertNotIn("DO_NOT_COPY", json.dumps(receipt))
            report = EVIDENCE["summarize"](root / "receipts", NOW, CAT)
            segments = {(r["id"], r["segment"]): r["coverage"] for r in report["segments"]}
            self.assertEqual(segments[("ssh-key-inventory", "workstation")], "STAGED_NOT_VALIDATED")
            self.assertEqual(segments[("ssh-audit", "wan-ssh")], "NOT_RUN")
            self.assertEqual(DASH["crypto_section"](report, None, NOW)["inventory_policy_counts"],
                             {"LEGACY_REVIEW": 1})

    def test_nonzero_ssh_audit_keeps_adverse_offer_not_coverage(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.stage(root, "ssh-audit", "lan-ssh", {"kex": ["diffie-hellman-group1-sha1"]}, 2)
            result = EVIDENCE["summarize"](root / "receipts", NOW, CAT)
            self.assertIsNone(result["policy"]["counts"])
            self.assertEqual(result["policy"]["incomplete_review_counts"], {"LEGACY_REVIEW": 1})
            self.assertEqual(result["controls"][0]["coverage"], "INCOMPLETE")
            with self.assertRaises(ValueError):
                self.stage(root, "ssh-audit", "lan-ssh", {"kex": ["curve25519-sha256"]},
                           stamp=NOW - timedelta(hours=1))

    def test_latest_skipped_profile_not_masking_tls(self):
        fetch, _ = mock_api("success")
        result = TLS["collect"](fetch, lambda route: zip_fixture(), NOW)
        self.assertEqual(result["run_id"], 98)
        self.assertEqual(result["policy_counts"]["REVIEW_LEGACY_PROTOCOL"], len(TLS["TLS"]["TARGETS"]))
        self.assertNotIn("DO_NOT_COPY", json.dumps(result))
        view = DASH["crypto_section"](None, result, NOW)
        self.assertFalse(view["enforcement_verified"])
        self.assertEqual(view["segments"][-1]["coverage"], "OBSERVED_NOT_CERTIFIED")

    def test_failed_latest_actual_tls_never_downloads_old_artifact(self):
        fetch, _ = mock_api("failure")
        result = TLS["collect"](fetch, lambda route: self.fail("unexpected download"), NOW)
        self.assertEqual(result["coverage"], "INCOMPLETE")
        self.assertIsNone(result["policy_counts"])

    def test_expired_or_invalid_summary(self):
        fetch, _ = mock_api("success")
        report = TLS["collect"](fetch, lambda route: zip_fixture(), NOW)
        self.assertEqual(DASH["crypto_section"](None, report, NOW + timedelta(days=9))
                         ["segments"][-1]["coverage"], "UNVERIFIED")
        report["policy_counts"]["DO_NOT_COPY"] = 1
        self.assertEqual(DASH["crypto_section"](None, report, NOW)["segments"][-1]["coverage"],
                         "UNVERIFIED")

    def test_lan_scope_and_rules_have_no_drop(self):
        self.assertIn("--skip-rate-test", LAN["command"](Path("/scanner"), "192.168.1.2", 9922))
        for target in ("8.8.8.8", "localhost", "127.0.0.1", "169.254.169.254"):
            with self.assertRaises(ValueError):
                LAN["command"](Path("/scanner"), target, 22)
        rules = (ROOT / "config/security/ctem/suricata-crypto-alerts.rules").read_text()
        self.assertEqual(sum(r.startswith("alert tls ") for r in rules.splitlines()), 2)
        self.assertNotIn("drop tls", rules)
        self.assertIn("tls.version:1.0;", rules)
        self.assertIn("tls.version:1.1;", rules)


if __name__ == "__main__":
    unittest.main()
