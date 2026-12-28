"""Offline contracts of the WAN port sweep, the retire.js scan and the dangling-CNAME check."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import runpy
import tempfile
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
WAN = runpy.run_path(str(ROOT / "scripts/security/classify-wan-ports.py"))
JS = runpy.run_path(str(ROOT / "scripts/security/scan-public-js-libraries.py"))
CNAME = runpy.run_path(str(ROOT / "scripts/security/check-dangling-cnames.py"))
WORKFLOW = (ROOT / ".github/workflows/external-attack-surface.yml").read_text(encoding="utf-8")


class WanPortsTest(unittest.TestCase):
    def test_given_open_ports_when_rated_then_risky_first_and_no_address_kept(self):
        lines = [json.dumps({"host": "203.0.113.7", "ip": "203.0.113.7", "port": p}) for p in (443, 6379, 4444)]
        report = WAN["report"](lines)
        self.assertEqual([(r["port"], r["severity"]) for r in report["open_tcp"]],
                         [(6379, "critical"), (4444, "medium"), (443, "info")])
        self.assertNotIn("203.0.113.7", json.dumps(report))

    def test_given_the_older_nested_port_format_when_parsed_then_it_is_read(self):
        self.assertEqual(WAN["open_ports"]([json.dumps({"port": {"Port": 22}})]), {22})

    def test_given_no_naabu_output_when_rated_then_not_run_is_not_zero_ports(self):
        self.assertEqual(WAN["report"](None)["status"], "NOT_RUN_OR_INCOMPLETE")
        self.assertIsNone(WAN["report"](None)["open_tcp"])


class RetireTest(unittest.TestCase):
    RAW = {"data": [{"file": "script-0.js", "results": [{
        "component": "jquery", "version": "1.7.1", "vulnerabilities": [
            {"below": "1.9.0b1", "severity": "medium",
             "identifiers": {"summary": "Selector interpreted as HTML", "CVE": ["CVE-2012-6708"]}},
            {"below": "3.5.0", "severity": "high", "identifiers": {"CVE": ["CVE-2020-11022"]}}]}]}]}

    def setUp(self):
        # scan() signe le rapport avec l'identifiant du run : la CI le fournit, pas le poste local.
        patcher = unittest.mock.patch.dict("os.environ", {"GITHUB_RUN_ID": "12345"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_given_retire_output_when_projected_then_only_library_facts_remain(self):
        findings = JS["project"](self.RAW, "www.example.test", set())
        self.assertEqual([(f["severity"], f["fixed_in"]) for f in findings], [("high", "3.5.0"), ("medium", "1.9.0b1")])
        self.assertEqual(set(findings[0]), {"component", "version", "severity", "fixed_in", "cves", "summary"})

    def test_given_an_active_exclusion_when_projected_then_the_library_is_skipped(self):
        self.assertEqual(JS["project"](self.RAW, "h", {("h", "jquery")}), [])

    def test_given_an_expired_exclusion_when_loaded_then_it_is_an_error_not_applied(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "x.json")
            file.write_text(json.dumps({"exclusions": [
                {"host": "h", "component": "jquery", "until": "2026-11-30", "reason": "legacy page"}]}))
            active, errors = JS["load_exclusions"](dt.date(2026, 12, 11), file)
        self.assertEqual(active, set())
        self.assertIn("expired on 2026-11-30", errors[0])

    def test_given_a_page_when_parsed_then_only_https_script_sources_are_kept(self):
        html = '<script src="/a.js"></script><script src="http://x.test/b.js"></script><script>inline()</script>'
        self.assertEqual(JS["script_urls"]("https://www.example.test/", html), ["https://www.example.test/a.js"])

    def test_given_a_redirect_to_a_login_host_when_fetched_then_the_page_is_not_audited(self):
        import urllib.request
        handler = JS["SameHostRedirects"]()
        request = urllib.request.Request("https://app.example.test/")
        with self.assertRaises(JS["Redirected"]):
            handler.redirect_request(request, None, 302, "Found", {}, "https://team.cloudflareaccess.com/login")
        self.assertIsNotNone(handler.redirect_request(request, None, 302, "Found", {}, "https://app.example.test/home"))

    def test_partial_download_keeps_findings_but_not_complete_status(self):
        def fetch(url, limit):
            if url.endswith("/"):
                return b'<script src="/good.js"></script><script src="/missing.js"></script>'
            if url.endswith("good.js"):
                return b"fixture"
            raise OSError("private URL must not leak")

        with unittest.mock.patch.dict(JS["scan"].__globals__, {
            "TARGETS": ("https://example.test/",), "fetch": fetch,
            "load_exclusions": lambda today: (set(), []),
            "retire": lambda scanner, folder: self.RAW,
        }):
            report = JS["scan"](Path("retire"), dt.date(2026, 12, 12))
        row = report["results"][0]
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(row["status"], "INCOMPLETE")
        self.assertEqual((row["scripts"], row["scripts_expected"]), (1, 2))
        self.assertEqual(len(row["findings"]), 2)
        self.assertNotIn("private URL", json.dumps(report))

    def test_empty_truncated_and_expired_coverage_are_not_success(self):
        for html, errors, expected in (
            (b"<html></html>", [], "INCOMPLETE"),
            (b'<script src="/a.js"></script><script src="/b.js"></script>', [], "INCOMPLETE"),
            (b'<script src="/a.js"></script>', ["expired fixture"], "INCOMPLETE"),
            (b'<script src="/a.js"></script>', [], "OBSERVED_NOT_CERTIFIED"),
        ):
            with self.subTest(html=html, errors=errors):
                with unittest.mock.patch.dict(JS["scan"].__globals__, {
                    "TARGETS": ("https://example.test/",), "MAX_SCRIPTS": 1,
                    "fetch": lambda url, limit: html if url.endswith("/") else b"fixture",
                    "load_exclusions": lambda today: (set(), errors.copy()),
                    "retire": lambda scanner, folder: {"data": []},
                }):
                    report = JS["scan"](Path("retire"), dt.date(2026, 12, 12))
                self.assertEqual(report["status"], expected)

    def test_retire_rejects_empty_or_error_output(self):
        for stdout in ("", "{}", '{"data": [], "errors": ["fixture"]}'):
            with self.subTest(stdout=stdout):
                with unittest.mock.patch.object(JS["subprocess"], "run",
                        return_value=unittest.mock.Mock(returncode=0, stdout=stdout)):
                    with self.assertRaises(ValueError):
                        JS["retire"](Path("retire"), Path("."))
        with unittest.mock.patch.object(JS["subprocess"], "run",
                return_value=unittest.mock.Mock(returncode=0, stdout='{"data": [], "errors": []}')):
            self.assertEqual(JS["retire"](Path("retire"), Path("."))["data"], [])

    def test_redirect_rejects_downgrade_port_change_and_userinfo(self):
        import urllib.request
        request = urllib.request.Request("https://app.example.test/")
        for url in ("http://app.example.test/a.js", "https://app.example.test:8443/a.js",
                    "https://user@app.example.test/a.js"):
            with self.subTest(url=url), self.assertRaises(JS["Redirected"]):
                JS["SameHostRedirects"]().redirect_request(request, None, 302, "Found", {}, url)

    def test_targets_stay_in_the_owned_https_scope(self):
        self.assertTrue(all(t.startswith("https://") and JS["owned"](t) for t in JS["TARGETS"]))

    def test_the_committed_exclusions_file_is_valid(self):
        JS["load_exclusions"](dt.date.today())


class DanglingCnameTest(unittest.TestCase):
    NX = (";; ->>HEADER<<- opcode: QUERY, status: NXDOMAIN, id: 1\n"
          "old.example.test.\t300\tIN\tCNAME\tdeleted-app.azurewebsites.net.\n")

    def test_given_a_cname_to_a_deleted_name_when_classified_then_it_is_dangling(self):
        status, chain = CNAME["parse_dig"](self.NX)
        self.assertEqual((status, chain), ("NXDOMAIN", ["deleted-app.azurewebsites.net"]))
        self.assertEqual(CNAME["classify"](status, chain), "dangling")

    def test_given_a_name_that_simply_does_not_exist_when_classified_then_it_is_ok(self):
        self.assertEqual(CNAME["classify"]("NXDOMAIN", []), "ok")
        self.assertEqual(CNAME["classify"]("SERVFAIL", []), "unresolved")

    def test_given_names_when_audited_then_the_public_report_has_counts_only(self):
        with unittest.mock.patch.dict(CNAME["audit"].__globals__, {"lookup": lambda name: CNAME["parse_dig"](self.NX)}):
            report, private = CNAME["audit"](["old.example.test", "outside.invalid"], ["example.test"])
        self.assertEqual((report["dangling"], report["names_checked"]), (1, 1))
        self.assertNotIn("old.example.test", json.dumps(report))
        self.assertEqual(private[0]["name"], "old.example.test")


class PqcScanTest(unittest.TestCase):
    PQC = runpy.run_path(str(ROOT / "scripts/security/run-public-pqc-scan.py"))
    # Shape of pqcscan 0.8.0 tls-scan output, observed on 2026-12-11.
    RAW = {"version": "0.8.0", "scan_type": "Tls", "results": [
        {"Tls": {"targetspec": {"host": "down.example.test", "port": 443}, "addr": None,
                 "error": "Could not connect to 203.0.113.9:443", "pqc_supported": False,
                 "pqc_algos": None, "hybrid_algos": None, "nonpqc_algos": None}},
        {"Tls": {"targetspec": {"host": "www.example.test", "port": 443}, "addr": "198.51.100.4:443",
                 "error": None, "pqc_supported": True, "pqc_algos": [], "hybrid_algos": ["X25519MLKEM768"],
                 "nonpqc_algos": []}},
        {"Tls": {"targetspec": {"host": "old.example.test", "port": 443}, "addr": "198.51.100.5:443",
                 "error": None, "pqc_supported": False, "pqc_algos": [], "hybrid_algos": [],
                 "nonpqc_algos": ["X25519"]}}]}

    def test_given_pqcscan_output_when_projected_then_verdicts_and_no_address(self):
        # The synthetic endpoints are deliberately outside the production scope.
        with self.assertRaises(ValueError):
            self.PQC["project"](self.RAW)
        scope = ("down.example.test:443", "old.example.test:443", "www.example.test:443")
        with unittest.mock.patch.dict(self.PQC["project"].__globals__, {"TARGETS": scope}):
            rows = self.PQC["project"](self.RAW)
        # ANSSI 2026-12: no hybrid ML-KEM exchange is HIGH; X25519MLKEM768 is transitional.
        self.assertEqual([(r["target"], r["status"], r.get("severity"), r.get("anssi")) for r in rows], [
            ("down.example.test:443", "CONNECT_ERROR", None, None),
            ("old.example.test:443", "OBSERVED_NOT_CERTIFIED", "high", "missing"),
            ("www.example.test:443", "OBSERVED_NOT_CERTIFIED", "info", "pq-transitional")])
        self.assertNotIn("203.0.113.9", json.dumps(rows))
        self.assertNotIn("198.51.100", json.dumps(rows))

    def test_the_installer_is_pinned_to_the_recorded_digest(self):
        versions = json.loads((ROOT / "config/security/crypto-tool-versions.json").read_text(encoding="utf-8"))
        installer = (ROOT / "scripts/security/install-pinned-pqcscan.sh").read_text(encoding="utf-8")
        self.assertIn(versions["tools"]["pqcscan"]["sha256"], installer)
        self.assertIn("sha256sum --check", installer)
        self.assertIn("run-public-pqc-scan.py", WORKFLOW)


class WorkflowContractTest(unittest.TestCase):
    def test_new_scanners_are_wired_pinned_and_keep_names_private(self):
        for needle in ("install-pinned-projectdiscovery.sh naabu", "-scan-type c", "classify-wan-ports.py",
                       "npm ci --prefix scripts/security/retire --ignore-scripts", "scan-public-js-libraries.py",
                       "-tags takeover", "check-dangling-cnames.py", "SUBDOMAIN_TAKEOVER_RISK"):
            self.assertIn(needle, WORKFLOW)
        self.assertNotIn("--private-output", WORKFLOW)
        lock = json.loads((ROOT / "scripts/security/retire/package-lock.json").read_text(encoding="utf-8"))
        package = json.loads((ROOT / "scripts/security/retire/package.json").read_text(encoding="utf-8"))
        version = lock["packages"]["node_modules/retire"]["version"]
        # Version exacte et identique des deux côtés, sans la figer ici : Renovate la fait évoluer.
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertEqual(version, package["dependencies"]["retire"])
        installer = (ROOT / "scripts/security/install-pinned-projectdiscovery.sh").read_text(encoding="utf-8")
        self.assertIn("sha256sum --check", installer)


if __name__ == "__main__":
    unittest.main()
