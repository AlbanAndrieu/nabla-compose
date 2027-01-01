"""Offline contract: security-audit skill findings exported to DefectDojo Generic Findings."""
import json
import os
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALIDATE = runpy.run_path(str(ROOT / "scripts/security/validate-defectdojo-report.py"))["validate"]
EXPORT = runpy.run_path(str(ROOT / "scripts/security/export-security-audit-findings.py"))["export"]
SERVICE = "fastapi-sample-security-audit"


def trace(file="nabla/api/routes.py", line=42):
    return [{"kind": "sink", "file": file, "line": line, "scope": "handler", "description": "sink"}]


def confirmed(fingerprint="auth/missing-check", severity="high"):
    return {
        "verdict": "confirmed", "fingerprint": fingerprint, "title": "Diagnostics key bypass",
        "description": "Route skips the key check.", "root_cause": "Missing dependency.",
        "intended_behavior": "Require the key.", "trace": trace(), "evidence": [],
        "conditions": [], "confidence": "high",
        "execution": {"attacker_perspective": "anonymous", "payloads": ["curl secret-payload"],
                      "instructions": ["send it"], "observed_result": "200"},
        "remediation": {"strategy": "Add the dependency.", "code_changes": [{"file_name": "x", "patch": "PATCH-BODY"}]},
        "severity": {"likelihood": {"score": "high", "reason": "r"}, "impact": {"score": "high", "reason": "r"},
                     "overall_severity": severity},
    }


def check(report):
    VALIDATE(SERVICE, "Generic Findings Import", json.dumps(report).encode())


class SecurityAuditImportTests(unittest.TestCase):
    def test_exporter_output_passes_and_drops_rejected_and_payloads(self):
        needs = {"verdict": "needs_validation", "fingerprint": "ssrf/probe", "title": "Probe SSRF",
                 "description": "Maybe.", "claimed_root_cause": "Unvalidated URL from 10.0.0.5.",
                 "trace": trace("nabla/api/probe.py", 7), "evidence": [], "blockers": [], "validation_plan": []}
        rejected = {**needs, "verdict": "rejected", "fingerprint": "nope", "reason": "not reachable"}
        report = EXPORT("fastapi-sample", [confirmed(), needs, rejected])
        check(report)
        rows = report["findings"]
        self.assertEqual([r["severity"] for r in rows], ["High", "Info"])
        self.assertTrue(rows[1]["title"].startswith("[needs validation] "))
        text = json.dumps(report)
        for leaked in ("secret-payload", "PATCH-BODY", "10.0.0.5"):
            self.assertNotIn(leaked, text)
        # The same fingerprint keeps its DefectDojo identity across runs (reimport deduplication).
        self.assertEqual(EXPORT("fastapi-sample", [confirmed()])["findings"][0]["unique_id_from_tool"],
                         rows[0]["unique_id_from_tool"])

    def test_rejects_tampered_rows(self):
        good = EXPORT("fastapi-sample", [confirmed()])
        tampered = [
            {"verified": True}, {"severity": "Urgent"}, {"line": 0}, {"file_path": "../etc/passwd"},
            {"unique_id_from_tool": "workstation-abc"}, {"description": "reach 192.168.1.1"},
            {"title": "[needs validation] x", "severity": "High"}, {"extra": "field"},
        ]
        for change in tampered:
            row = {**good["findings"][0], **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                check({**good, "findings": [row]})
        with self.assertRaises(ValueError):
            check({**good, "name": "Nabla security-audit nabla-compose"})
        with self.assertRaises(ValueError):
            check({**good, "findings": good["findings"] * 2})

    def test_other_producers_cannot_use_the_contract(self):
        good = EXPORT("fastapi-sample", [confirmed()])
        with self.assertRaises(ValueError):
            VALIDATE("fastapi-sample", "Generic Findings Import", json.dumps(good).encode())


class ImporterContextTests(unittest.TestCase):
    def run_check(self, tmp, **names):
        import os
        import subprocess
        report = Path(tmp) / "report.json"
        report.write_text(json.dumps(EXPORT("fastapi-sample", [confirmed()])), encoding="utf-8")
        env = {**os.environ, "DEFECTDOJO_SCAN_TYPE": "Generic Findings Import",
               "DEFECTDOJO_SERVICE_ID": SERVICE, "DEFECTDOJO_ENGAGEMENT_ID": "3", **names}
        return subprocess.run(["bash", str(ROOT / "scripts/security/import-scan-defectdojo.sh"), "--check", str(report)],
                              env=env, capture_output=True, text=True, check=False)

    def test_first_import_names_must_come_as_a_pair(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ok = self.run_check(tmp, DEFECTDOJO_PRODUCT_NAME="fastapi-sample",
                                DEFECTDOJO_ENGAGEMENT_NAME="Security audit skill")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            half = self.run_check(tmp, DEFECTDOJO_PRODUCT_NAME="fastapi-sample")
            self.assertNotEqual(half.returncode, 0)
            self.assertIn("must both be set", half.stderr + half.stdout)
            self.assertIn("endpoint=reimport-scan/", ok.stdout)
            first = self.run_check(tmp, DEFECTDOJO_FIRST_IMPORT="YES")
            self.assertIn("endpoint=import-scan/", first.stdout)

    def upload(self, *answers):
        """Rejoue la partie envoi du script avec un curl factice ; retourne les URL appelées."""
        import subprocess
        import tempfile
        source = (ROOT / "scripts/security/import-scan-defectdojo.sh").read_text(encoding="utf-8")
        block = source[source.index("upload() {"):source.index('if [[ -n "${RECEIPT_FILE}" ]]; then\n  [[ -s')]
        with tempfile.TemporaryDirectory() as tmp:
            for index, (code, body) in enumerate(answers, 1):
                Path(tmp, f"code{index}").write_text(code)
                Path(tmp, f"body{index}").write_text(body)
            stub = (f'cd "{tmp}"; response_tmp={tmp}/out; config=x; TRANSPORT=(); CONTEXT_FORM=(); ENGAGEMENT=11\n'
                    'SCAN_TYPE=SARIF; SERVICE_ID=x; REPORT=x; REPORT_MIME=x; API=https://dojo/api/v2/reimport-scan/\n'
                    'fail() { exit 1; }\n'
                    'curl() { echo "${API}" >> urls; n=$(wc -l < urls); cat "body$n" > out; cat "code$n"; }\n')
            subprocess.run(["bash", "-euo", "pipefail", "-c", stub + block], check=True, capture_output=True)
            return [url.rsplit("/", 2)[1] for url in Path(tmp, "urls").read_text().split()]

    def test_missing_test_falls_back_to_the_first_import_once(self):
        missing = ("404", '{"detail":"A test could not be found!"}')
        self.assertEqual(self.upload(missing, ("201", "{}")), ["reimport-scan", "import-scan"])
        self.assertEqual(self.upload(missing, missing), ["reimport-scan", "import-scan"])
        self.assertEqual(self.upload(("201", "{}")), ["reimport-scan"])
        self.assertEqual(self.upload(("404", '{"detail":"No Engagement matches"}')), ["reimport-scan"])



class DevboxRunImportTests(unittest.TestCase):
    """Décision du 15/12 : runs scellés de la devbox -> DefectDojo, non vérifiés."""

    def setUp(self):
        import tempfile
        self.importer = runpy.run_path(str(ROOT / "scripts/security/import-devbox-security-audit.py"))
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.run = self.root / "runs/fastapi-sample/run-2026-12-15"
        self.run.mkdir(parents=True)
        self.needs = {"verdict": "needs_validation", "fingerprint": "ssrf/probe", "title": "Probe SSRF",
                      "description": "Maybe.", "claimed_root_cause": "Unvalidated URL.",
                      "trace": trace("nabla/api/probe.py", 7), "evidence": [], "blockers": [],
                      "validation_plan": []}
        self.seal([self.needs])

    def tearDown(self):
        self.tmp.cleanup()

    def seal(self, records):
        import hashlib
        data = json.dumps(records).encode()
        (self.run / "findings.json").write_bytes(data)
        (self.run / "manifest.json").write_text(json.dumps({"findings.json": hashlib.sha256(data).hexdigest()}))
        (self.run / "summary.json").write_text("{}")

    def pending(self, repos=None):
        repos = repos or {"fastapi-sample": {"engagementId": 3}, "nabla-compose": None}
        return list(self.importer["pending"](self.root / "runs", self.root / "inbox", repos))

    def test_sealed_run_exports_unverified_info(self):
        [(repo, _, run, staged)] = self.pending()
        self.assertEqual(staged.name, "fastapi-sample-2026-12-15-security-audit.json")
        report = EXPORT(repo, self.importer["needs_validation"](run))
        check(report)
        self.assertEqual([(r["severity"], r["verified"]) for r in report["findings"]], [("Info", False)])

    def test_unsealed_receipted_or_unconfigured_runs_are_skipped(self):
        (self.root / "inbox").mkdir()
        (self.root / "inbox/fastapi-sample-2026-12-15-security-audit.import-response.json").write_text("{}")
        self.assertEqual(self.pending(), [])
        (self.root / "inbox/fastapi-sample-2026-12-15-security-audit.import-response.json").unlink()
        (self.run / "summary.json").unlink()
        self.assertEqual(self.pending(), [])
        self.assertEqual(self.pending({"fastapi-sample": None}), [])

    def test_inbox_is_private_even_when_inherited_acls_widen_it(self):
        from unittest import mock
        inbox = self.root / "inbox"
        inbox.mkdir()
        inbox.chmod(0o770)
        target = {"engagementId": 3, "product": "fastapi-sample", "engagement": "Security audit skill"}
        with mock.patch("subprocess.run"):
            self.importer["submit"]("fastapi-sample", target, {}, inbox / "x.json", True)
        self.assertEqual(inbox.stat().st_mode & 0o777, 0o700)

    def test_confirmed_or_tampered_findings_are_refused(self):
        self.seal([{**self.needs, "verdict": "confirmed"}])
        with self.assertRaises(ValueError):
            self.importer["needs_validation"](self.run)
        self.seal([self.needs])
        (self.run / "findings.json").write_text("[]")
        with self.assertRaises(ValueError):
            self.importer["needs_validation"](self.run)

    def test_fifo_or_symlinked_findings_are_refused_without_blocking(self):
        findings = self.run / "findings.json"
        findings.unlink()
        os.mkfifo(findings)
        with self.assertRaises(ValueError):
            self.importer["needs_validation"](self.run)
        findings.unlink()
        (self.root / "elsewhere.json").write_text("[]")
        findings.symlink_to(self.root / "elsewhere.json")
        with self.assertRaises(OSError):
            self.importer["needs_validation"](self.run)

    def test_cron_bounds_the_root_import(self):
        cron = (ROOT / "scripts/cron.sh").read_text()
        self.assertIn('timeout 900 sudo -n python3 "${SCRIPT_DIR}/security/import-devbox-security-audit.py"', cron)

    def test_every_configured_repo_has_an_import_producer(self):
        config = json.loads((ROOT / "config/security/security-audit-engagements.json").read_text())
        for repo in config["repos"]:
            VALIDATE(f"{repo}-security-audit", "Generic Findings Import",
                     json.dumps(EXPORT(repo, [self.needs])).encode())


if __name__ == "__main__":
    unittest.main()
