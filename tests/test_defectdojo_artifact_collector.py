"""Offline security regression for no-runner GitHub Actions artifact polling."""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import json
import os
import subprocess
import tempfile
from xml.etree import ElementTree
from io import BytesIO, StringIO
from pathlib import Path
import sys
from unittest import TestCase, main, mock
from urllib.error import HTTPError
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SECURITY = ROOT / "scripts/security"
sys.path.insert(0, str(SECURITY))
import github_actions_artifact_api as github  # noqa: E402


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


poll = load(SECURITY / "poll-defectdojo-gh-artifacts.py", "poll_artifacts")
pull = load(SECURITY / "pull-site-alban-security-report.py", "pull_site_reports")
validator = load(SECURITY / "validate-defectdojo-report.py", "validate_reports")

FAKE_TOKEN = "0123456789abcdef" * 3  # valeur factice de 48 caractères, jamais un vrai jeton
SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"


def deep_run(run_id=21, **over):
    return {"id": run_id, "name": "Security deep scan (master)", "head_branch": "master",
            "conclusion": "success", "status": "completed", "event": "schedule",
            "head_sha": "d" * 40, **over}


def nuclei_run(run_id=21, **over):
    """Nuclei Bababou : workflow hebdomadaire dédié depuis le 20/12/2026."""
    return deep_run(run_id, name="Nuclei public DAST (Bababou)", **over)


def nuclei_sarif(findings=(("exposed-panel", "error"), ("tech-detect", "warning"))):
    """SARIF tel que `nuclei-safe-report.mjs` le produit."""
    rules, seen = [], set()
    for ident, _ in findings:
        if ident not in seen:
            seen.add(ident)
            rules.append({"id": ident, "shortDescription": {"text": f"Nuclei template {ident}"}})
    results = [{"ruleId": i, "level": lvl, "message": {"text": f"Nuclei template {i}"}}
               for i, lvl in findings]
    return {"version": "2.1.0", "$schema": SCHEMA,
            "runs": [{"tool": {"driver": {"name": "Nuclei", "rules": rules}}, "results": results}]}


def archive(members):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as zipped:
        for name, data in members.items():
            zipped.writestr(name, data)
    return buffer.getvalue()


def trivy_report():
    return {"SchemaVersion": 2, "Results": [
        {"Target": "package-lock.json", "Class": "lang-pkgs", "Type": "npm",
         "Misconfigurations": [{"Message": "PRIVATE_CONFIG"}],
         "Secrets": [{"Match": "PRIVATE_SECRET"}],
         "Vulnerabilities": [
             {"VulnerabilityID": "CVE-2026-1", "PkgName": "next", "Severity": "CRITICAL",
              "InstalledVersion": "1.0", "FixedVersion": "1.1", "Description": "PRIVATE_TEXT"},
             {"VulnerabilityID": "CVE-2026-2", "PkgName": "next", "Severity": "LOW"}]},
        {"Target": "Dockerfile", "Misconfigurations": [{"Message": "PRIVATE_CONFIG"}]},
    ]}


class FakeOpener:
    def __init__(self, redirect):
        self.redirect = redirect
        self.requests = []

    def open(self, req, timeout=None):
        self.requests.append(req)
        if len(self.requests) == 1:
            raise HTTPError(req.full_url, 302, "redirect", {"Location": self.redirect}, None)
        return BytesIO(b"fixture-zip-bytes")


class GitHubArtifactsTests(TestCase):
    def test_token_never_sent_to_external_artifact_host(self):
        opener = FakeOpener("https://safe.actions.githubusercontent.com/path?sig=fixture")
        with mock.patch.object(github.request, "build_opener", return_value=opener):
            data = github.api(
                "repos/AlbanAndrieu/nabla-site-alban/actions/artifacts/123/zip",
                "private-read-token",
            )
        self.assertEqual(data, b"fixture-zip-bytes")
        self.assertIn("Authorization", opener.requests[0].headers)
        self.assertNotIn("Authorization", opener.requests[1].headers)
        self.assertNotIn("private-read-token", str(opener.requests[1].headers))

    def test_reject_unsafe_redirects_and_routes(self):
        self.assertFalse(github.allowed_download_url("http://safe.actions.githubusercontent.com/x"))
        self.assertFalse(github.allowed_download_url("https://safe.actions.githubusercontent.com.evil.invalid/x"))
        self.assertFalse(github.allowed_download_url("https://127.0.0.1/secret"))
        self.assertFalse(github.allowed_download_url("https://example.invalid/secret"))
        self.assertTrue(github.allowed_download_url("https://safe.actions.githubusercontent.com/archive"))
        with self.assertRaises(github.GitHubArtifactError):
            github.api("repos/someone/other/actions/artifacts/1/zip", "secret")
        opener = FakeOpener("https://127.0.0.1/internal")
        with mock.patch.object(github.request, "build_opener", return_value=opener):
            with self.assertRaises(github.GitHubArtifactError):
                github.api(
                    "repos/AlbanAndrieu/nabla-site-alban/actions/artifacts/1/zip",
                    "secret",
                )
        self.assertEqual(len(opener.requests), 1)

    def test_reject_oversized_metadata(self):
        with self.assertRaises(github.GitHubArtifactError):
            github.bounded_read(BytesIO(b"x" * 9), 8)

    def test_only_successful_master_runs_selected(self):
        good = {
            "id": 123, "name": "Production DAST", "head_branch": "master",
            "conclusion": "success", "status": "completed", "event": "schedule", "head_sha": "a" * 40,
        }
        bad = dict(good, id=124, head_branch="malicious-branch")
        with mock.patch.object(poll, "metadata", return_value={"workflow_runs": [good, bad]}):
            found = poll.latest_runs("fixture")
        self.assertEqual(found, {"zap": 123})

    def test_recent_failure_or_pending_scan_blocks_older_success(self):
        good = {
            "id": 100, "name": "Production DAST", "head_branch": "master",
            "conclusion": "success", "status": "completed",
            "event": "schedule", "head_sha": "a" * 40,
        }
        for conclusion, status in (("failure", "completed"), (None, "in_progress")):
            bad = dict(good, id=101, conclusion=conclusion, status=status)
            with mock.patch.object(poll, "metadata", return_value={"workflow_runs": [good, bad]}):
                self.assertNotIn("zap", poll.latest_runs("fixture"))

    def test_filter_trivy_minimizes_to_high_critical_npm_lockfile(self):
        raw = {
            "Results": [
                {
                    "Target": "package-lock.json",
                    "Licenses": [{"secret": "PRIVATE_LICENSE"}],
                    "Misconfigurations": [{"secret": "PRIVATE_CONFIG"}],
                    "Vulnerabilities": [
                        {"VulnerabilityID": "CVE-2026-1234", "PkgName": "react",
                         "Severity": "HIGH", "InstalledVersion": "1.0",
                         "Secret": "PRIVATE_HTTP_HEADER"},
                        {"VulnerabilityID": "CVE-2026-5678", "PkgName": "react",
                         "Severity": "MEDIUM"},
                    ],
                },
            ],
        }
        sanitized = pull.filter_findings("trivy", json.dumps(raw).encode())
        self.assertNotIn(b"PRIVATE_", sanitized)
        result = json.loads(sanitized)
        self.assertEqual(len(result["Results"][0]["Vulnerabilities"]), 1)
        raw["Results"][0]["Vulnerabilities"][0]["Severity"] = "LOW"
        self.assertEqual(pull.filter_findings("trivy", json.dumps(raw).encode()), b"")

    def test_filter_nuclei_strips_raw_request_response_and_url_query(self):
        raw = {
            "template-id": "cve-2026-1234",
            "info": {"name": "Known public CVE", "severity": "high",
                     "description": "PRIVATE_DESCRIPTION"},
            "matched-at": "https://www.albanandrieu.com/login?token=PRIVATE_TOKEN",
            "request": "Authorization: Bearer PRIVATE_TOKEN",
            "response": "Set-Cookie: PRIVATE_COOKIE",
        }
        sanitized = pull.filter_findings("nuclei", (json.dumps(raw) + "\n").encode())
        self.assertNotIn(b"PRIVATE_", sanitized)
        saved = json.loads(sanitized)
        self.assertEqual(saved["matched-at"], "https://www.albanandrieu.com")
        self.assertEqual(saved["template-id"], "cve-2026-1234")

    def test_filter_zap_requires_minimized_producer_payload(self):
        safe = {
            "site": [{
                "@name": "https://www.albanandrieu.com",
                "alerts": [{"riskcode": "3", "pluginid": "10035",
                            "alert": "ZAP passive rule 10035"}],
            }],
        }
        sanitized = pull.filter_findings("zap", json.dumps(safe).encode())
        root = ElementTree.fromstring(sanitized)
        self.assertEqual(root.tag, "OWASPZAPReport")
        self.assertEqual(root.findtext("./site/alerts/alertitem/riskcode"), "3")
        self.assertEqual(
            root.findtext("./site/alerts/alertitem/instances/instance/uri"),
            "https://www.albanandrieu.com",
        )
        raw = json.loads(json.dumps(safe))
        raw["site"][0]["alerts"][0]["instances"] = [{
            "requestheader": "Authorization: PRIVATE_TOKEN",
            "uri": "https://www.albanandrieu.com/auth?token=PRIVATE_TOKEN",
        }]
        with self.assertRaises(SystemExit):
            pull.filter_findings("zap", json.dumps(raw).encode())
        safe["site"][0]["alerts"] = []
        self.assertEqual(pull.filter_findings("zap", json.dumps(safe).encode()), b"")

    def test_stage_forwards_repository_source_to_the_private_puller(self):
        with (
            mock.patch.object(poll.Path, "exists", return_value=False),
            mock.patch.object(poll.Path, "is_file", return_value=False),
            mock.patch.object(poll.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
        ):
            self.assertEqual(poll.stage("zap", 88, source="bababou"), "NO_FINDINGS_OR_MISSING")
        args = run.call_args.args[0]
        self.assertEqual(args[args.index("--source") + 1], "bababou")
        self.assertEqual(args[args.index("--kind") + 1], "zap")

    def test_bababou_declares_zap_trivy_and_nuclei_sarif(self):
        config = poll.SOURCES["bababou"]
        self.assertEqual({k: v[1] for k, v in config["workflows"].items()},
                         {"zap": "ZAP Scan", "trivy": "Trivy Scan", "nuclei": "SARIF"})
        self.assertEqual(config["workflow_files"],
                         {"zap": "master-dast.yml", "trivy": "security-deep.yml",
                          "nuclei": "nuclei-public.yml"})
        self.assertEqual(pull.SOURCES["bababou"]["kinds"], {"zap", "trivy", "nuclei"})
        self.assertEqual(pull.kind_spec("bababou", "nuclei"),
                         ("Nuclei public DAST (Bababou)", "nuclei-master.sarif", "SARIF"))
        self.assertEqual(pull.kind_spec("alban", "nuclei")[2], "Nuclei Scan")  # Alban inchangé

    def test_latest_deep_scan_run_feeds_trivy_and_nuclei(self):
        def runs(route, token):
            if "security-deep.yml" in route:
                return {"workflow_runs": [deep_run(30)]}
            return {"workflow_runs": [nuclei_run(31)] if "nuclei-public.yml" in route else []}
        with mock.patch.object(poll, "metadata", side_effect=runs):
            self.assertEqual(poll.latest_runs("fixture", source="bababou"),
                             {"trivy": 30, "nuclei": 31})

    def test_failed_or_foreign_deep_scan_never_selected(self):
        for latest in (deep_run(31, conclusion="failure"),
                       deep_run(31, conclusion=None, status="in_progress"),
                       deep_run(31, name="Production DAST"),
                       deep_run(31, head_branch="attacker")):
            def runs(route, token, latest=latest):
                return {"workflow_runs": [deep_run(30), latest] if "security-deep.yml" in route else []}
            with self.subTest(latest=latest["conclusion"], name=latest["name"]), \
                    mock.patch.object(poll, "metadata", side_effect=runs):
                found = poll.latest_runs("fixture", source="bababou")
                if latest["name"] != "Security deep scan (master)" or latest["head_branch"] != "master":
                    self.assertEqual(found, {"trivy": 30})  # le run étranger est ignoré
                else:
                    self.assertEqual(found, {})  # un run récent échoué bloque l'ancien succès

    def test_artifact_name_is_bound_to_the_run_id(self):
        self.assertEqual(pull.allowed_artifact("nuclei", nuclei_run(), 21, "bababou"), "nuclei-master-21")
        self.assertEqual(pull.allowed_artifact("trivy", deep_run(), 21, "bababou"), "trivy-master-21")
        for run in (nuclei_run(conclusion="failure"), deep_run(),  # l'ancien scan profond ne porte plus Nuclei
                    nuclei_run(head_branch="feature"), nuclei_run(event="pull_request"),
                    nuclei_run(head_sha="nothex")):
            with self.subTest(run=run), self.assertRaises(SystemExit):
                pull.allowed_artifact("nuclei", run, 21, "bababou")

    def fetch(self, members, name="nuclei-master-21", kind="nuclei", run=None, extra=(), expired=False):
        listing = {"artifacts": [
            {"name": name, "id": 5, "size_in_bytes": 400, "expired": expired}, *extra]}
        zipped = members if isinstance(members, bytes) else archive(members)
        with mock.patch.object(pull, "metadata", side_effect=[run or (nuclei_run() if kind == "nuclei" else deep_run()), listing]), \
                mock.patch.object(pull, "api", return_value=zipped):
            return pull.fetch_raw("bababou", kind, 21, "fixture")

    def test_fetch_returns_only_the_reviewed_member(self):
        sarif = json.dumps(nuclei_sarif()).encode()
        self.assertEqual(self.fetch({"nuclei-master.sarif": sarif}), sarif)
        trivy = json.dumps(trivy_report()).encode()
        got = self.fetch({"trivy-master.json": trivy, "sbom-master.cdx.json": b"{}"},
                         name="trivy-master-21", kind="trivy")
        self.assertEqual(got, trivy)  # le SBOM est toléré mais jamais lu

    def test_fetch_rejects_ambiguous_missing_or_unapproved_artifacts(self):
        sarif = json.dumps(nuclei_sarif()).encode()
        member = {"nuclei-master.sarif": sarif}
        duplicate = {"name": "nuclei-master-21", "id": 6, "size_in_bytes": 400, "expired": False}
        cases = {
            "deux artefacts de même nom": dict(members=member, extra=(duplicate,)),
            "nom d'un autre run": dict(members=member, name="nuclei-master-22"),
            "nom hors contrat": dict(members=member, name="nuclei-master-21-copy"),
            "run échoué": dict(members=member, run=nuclei_run(conclusion="failure")),
            "membre brut en plus": dict(members={**member, "nuclei.raw.jsonl": b"{}"}),
            "membre attendu absent": dict(members={"other.sarif": sarif}),
            "archive illisible": dict(members=b"not-a-zip"),
        }
        for label, kwargs in cases.items():
            with self.subTest(label), self.assertRaises(SystemExit):
                self.fetch(**kwargs)
        with self.subTest("trivy avec fichier de secrets"), self.assertRaises(SystemExit):
            self.fetch({"trivy-master.json": b"{}", "secrets.txt": b"x"},
                       name="trivy-master-21", kind="trivy")

    def test_expired_artifact_is_a_missed_window_not_a_rejection(self):
        sarif = json.dumps(nuclei_sarif()).encode()
        self.assertIsNone(self.fetch({"nuclei-master.sarif": sarif}, expired=True))
        old = nuclei_run(updated_at="2026-12-01T00:00:00Z")
        listing = {"artifacts": []}
        with mock.patch.object(pull, "metadata", side_effect=[old, listing]), \
                mock.patch.object(pull, "api", side_effect=AssertionError("no download")):
            self.assertIsNone(pull.fetch_raw("bababou", "nuclei", 21, "fixture"))
        # Pendant la fenêtre de rétention, un artefact absent reste une panne du producteur.
        fresh = nuclei_run(updated_at=github.datetime.now(github.timezone.utc).isoformat())
        with mock.patch.object(pull, "metadata", side_effect=[fresh, listing]), \
                self.assertRaises(SystemExit):
            pull.fetch_raw("bababou", "nuclei", 21, "fixture")

    def test_compose_external_nuclei_is_minimized_to_owned_origins(self):
        hosts = pull.external_hosts()
        self.assertIn("papapou.com", hosts)
        rows = b"\n".join(json.dumps(r).encode() for r in (
            {"host": "papapou.com", "severity": "high", "template_id": "git-config"},
            {"host": "papapou.com", "severity": "info", "template_id": "tech-detect"}))
        got = [json.loads(l) for l in pull.filter_findings("nuclei", rows, hosts, "compose").splitlines()]
        self.assertEqual(got, [{"template-id": "git-config", "type": "http",
                                "info": {"name": "git-config", "severity": "high"},
                                "matched-at": "https://papapou.com"}])
        for bad in ({"host": "evil.com", "severity": "high", "template_id": "x"},
                    {"host": "papapou.com", "severity": "high", "template_id": "x", "curl": "raw"}):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                pull.filter_findings("nuclei", json.dumps(bad).encode(), hosts, "compose")

    def test_new_dast_sources_go_through_the_generic_puller(self):
        self.assertEqual(poll.SOURCES["fastapi-sample"]["workflows"]["zap"],
                         ("OWASP ZAP Web and API", "ZAP Scan"))
        self.assertEqual(poll.SOURCES["compose"]["workflow_files"]["nuclei"], "external-attack-surface.yml")
        self.assertEqual(poll.SERVICE_IDS[("fastapi-sample", "zap")], "fastapi-sample-dast")
        self.assertEqual(poll.staged_path("zap", 7, "fastapi-sample").name, "site-fastapi-sample-7-zap.xml")
        self.assertEqual(poll.staged_path("trivy", 7, "fastapi-sample").name, "fastapi-7-trivy.json")
        run = {"id": 7, "name": "OWASP ZAP Web and API", "head_branch": "master", "conclusion": "success",
               "status": "completed", "event": "schedule", "head_sha": "f" * 40}
        self.assertEqual(pull.allowed_artifact("zap", run, 7, "fastapi-sample"), "zap-fastapi-report-7")
        done = mock.Mock(returncode=0, stdout="NO_ACTIONABLE_FINDINGS\n")
        with mock.patch.object(poll.Path, "exists", return_value=False), \
                mock.patch.object(poll, "stage_fastapi_handoff", side_effect=AssertionError("Trivy only")), \
                mock.patch.object(poll.subprocess, "run", return_value=done) as run_mock:
            self.assertEqual(poll.stage("zap", 7, source="fastapi-sample", token="t"), "NO_FINDINGS_OR_MISSING")
        self.assertIn("fastapi-sample", run_mock.call_args.args[0])

    def test_alban_nuclei_member_matches_the_upload_artifact_layout(self):
        run = {"id": 21, "name": "Nuclei public DAST (Site Alban)", "head_branch": "master",
               "conclusion": "success", "status": "completed", "event": "schedule", "head_sha": "e" * 40}
        listing = {"artifacts": [{"name": "nuclei-public-21", "id": 5, "size_in_bytes": 300, "expired": False}]}
        # upload-artifact retire le dossier commun nuclei-results/ : membres à la racine.
        zipped = archive({"nuclei.jsonl": b"", "nuclei.sarif": b"{}"})
        with mock.patch.object(pull, "metadata", side_effect=[run, listing]), \
                mock.patch.object(pull, "api", return_value=zipped):
            self.assertEqual(pull.fetch_raw("alban", "nuclei", 21, "fixture"), b"")

    def test_stage_reports_expired_artifact_from_the_puller(self):
        done = mock.Mock(returncode=0, stdout="ARTIFACT_EXPIRED: retention elapsed\n")
        with (
            mock.patch.object(poll.Path, "exists", return_value=False),
            mock.patch.object(poll.Path, "is_file", return_value=False),
            mock.patch.object(poll.subprocess, "run", return_value=done),
        ):
            self.assertEqual(poll.stage("zap", 88, source="alban"), "ARTIFACT_EXPIRED")

    def test_staged_report_is_forced_private_despite_inherited_acl(self):
        # Sur TrueNAS l'ACL héritée a créé les rapports en 0770 : l'import les rejetait.
        src = (SECURITY / "pull-site-alban-security-report.py").read_text(encoding="utf-8")
        write = src.index('os.fdopen(descriptor, "wb")')
        self.assertIn("os.fchmod(descriptor, 0o600)", src[src.index("descriptor = os.open"):write])

    def test_one_rejected_scan_never_stops_the_other_sources(self):
        def stage(kind, run_id, source="alban", token=""):
            if source == "alban":
                raise SystemExit("REJECTED: archive does not contain the expected bounded report")
            return "NO_FINDINGS_OR_MISSING"

        with (
            mock.patch.dict(poll.os.environ, {"DEFECTDOJO_FASTAPI_PULL_APPROVED": "YES"}, clear=True),
            mock.patch.object(poll.os, "geteuid", return_value=0),
            mock.patch.object(poll.Path, "is_dir", return_value=True),
            mock.patch.object(poll, "installation_token", return_value="private-fixture"),
            mock.patch.object(poll, "latest_runs", side_effect=lambda token, source: dict.fromkeys(
                poll.SOURCES[source]["workflows"], 7)),
            mock.patch.object(poll, "stage", side_effect=stage) as staged,
            mock.patch.object(sys, "argv", ["poll", "--pull"]),
            contextlib.redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(poll.main(), 1)
        sources = {call.kwargs["source"] for call in staged.call_args_list}
        self.assertEqual(sources, set(poll.SOURCES))
        text = output.getvalue()
        self.assertIn("REJECTED: alban/nuclei: archive does not contain", text)
        self.assertIn("INCOMPLETE: 3 scan(s) rejected", text)
        self.assertNotIn("private-fixture", text)

    def test_nuclei_sarif_is_rebuilt_and_accepted_by_the_import_validator(self):
        raw = json.dumps(nuclei_sarif()).encode()
        staged = pull.filter_findings("nuclei", raw, pull.SOURCES["bababou"]["hosts"], "bababou")
        self.assertEqual(json.loads(staged), nuclei_sarif())
        validator.validate("nabla-site-bababou", "SARIF", staged)
        self.assertEqual(pull.filter_findings(
            "nuclei", json.dumps(nuclei_sarif(())).encode(),
            pull.SOURCES["bababou"]["hosts"], "bababou"), b"")  # rien à importer

    def test_nuclei_sarif_outside_the_schema_or_leaking_is_rejected(self):
        def mutate(change):
            doc = copy.deepcopy(nuclei_sarif())
            change(doc)
            return doc
        run = lambda doc: doc["runs"][0]  # noqa: E731
        bad = {
            "emplacement ajouté": lambda d: run(d)["results"][0].update(
                locations=[{"physicalLocation": {"artifactLocation": {"uri": "https://www.bababou.com/admin"}}}]),
            "clé racine en plus": lambda d: d.update(properties={"token": FAKE_TOKEN}),
            "version inconnue": lambda d: d.update(version="2.0.0"),
            "$schema détourné": lambda d: d.update({"$schema": "https://evil.example/sarif.json"}),
            "autre outil": lambda d: run(d)["tool"]["driver"].update(name="Semgrep"),
            "niveau note": lambda d: run(d)["results"][0].update(level="note"),
            "règle inconnue": lambda d: run(d)["results"][0].update(ruleId="not-declared"),
            "message libre": lambda d: run(d)["results"][0].update(message={"text": "GET /admin 200"}),
            "hôte dans le message": lambda d: run(d)["results"][0].update(
                message={"text": "https://www.bababou.com/admin"}),
            "hôte dans l'identifiant": lambda d: (
                run(d)["tool"]["driver"]["rules"][0].update(id="www.bababou.com"),
                run(d)["results"][0].update(ruleId="www.bababou.com")),
            "jeton dans l'identifiant": lambda d: (
                run(d)["tool"]["driver"]["rules"][0].update(id=FAKE_TOKEN),
                run(d)["results"][0].update(ruleId=FAKE_TOKEN)),
            "description de règle libre": lambda d: run(d)["tool"]["driver"]["rules"][0].update(
                shortDescription={"text": "Bearer " + FAKE_TOKEN}),
            "règle dupliquée": lambda d: run(d)["tool"]["driver"]["rules"].append(
                copy.deepcopy(run(d)["tool"]["driver"]["rules"][0])),
            "deux runs": lambda d: d["runs"].append(copy.deepcopy(run(d))),
            "invocation en plus": lambda d: run(d).update(invocations=[{"executionSuccessful": True}]),
        }
        hosts = pull.SOURCES["bababou"]["hosts"]
        for label, change in bad.items():
            with self.subTest(label):
                with self.assertRaises((SystemExit, ValueError)) as raised:
                    pull.filter_findings("nuclei", json.dumps(mutate(change)).encode(), hosts, "bababou")
                self.assertNotIn(FAKE_TOKEN, str(raised.exception))
                with self.assertRaises(ValueError):  # même refus côté import
                    validator.validate("nabla-site-bababou", "SARIF", json.dumps(mutate(change)).encode())
        with self.assertRaises((SystemExit, ValueError)):
            pull.filter_findings("nuclei", b"not json", hosts, "bababou")
        with self.assertRaises(SystemExit):
            pull.filter_findings("nuclei", b" " * 1_000_001, hosts, "bababou")

    def test_trivy_for_bababou_keeps_only_high_critical_lockfile_rows(self):
        hosts = pull.SOURCES["bababou"]["hosts"]
        staged = pull.filter_findings("trivy", json.dumps(trivy_report()).encode(), hosts, "bababou")
        self.assertNotIn(b"PRIVATE_", staged)
        report = json.loads(staged)
        self.assertEqual(report["ArtifactName"], "nabla-site-bababou")
        self.assertEqual([r["Target"] for r in report["Results"]], ["package-lock.json"])
        self.assertEqual(len(report["Results"][0]["Vulnerabilities"]), 1)
        validator.validate("nabla-site-bababou", "Trivy Scan", staged)

    def test_bababou_import_uses_sarif_parser_only_with_both_approvals(self):
        env = {"DEFECTDOJO_IMPORT_APPROVED": "YES", "DEFECTDOJO_SITE_BABABOU_ENGAGEMENT_ID": "12"}
        no_iac = mock.patch.object(poll, "ENGAGEMENTS", Path("/nonexistent/defectdojo-engagements.json"))
        with mock.patch.dict(poll.os.environ, {}, clear=True), no_iac, \
                mock.patch.object(poll.subprocess, "run", side_effect=AssertionError("import")):
            with self.assertRaises(SystemExit):
                poll.import_report("nuclei", 9, source="bababou")  # sans approbation
            with self.assertRaises(SystemExit):
                poll.import_reviewed_once("nuclei", 9, "bababou")  # sans engagement
        with mock.patch.dict(poll.os.environ, {"DEFECTDOJO_IMPORT_APPROVED": "YES"}, clear=True), no_iac, \
                mock.patch.object(poll.subprocess, "run", side_effect=AssertionError("import")):
            with self.assertRaises(SystemExit):
                poll.import_report("nuclei", 9, source="bababou")  # engagement absent
        with mock.patch.dict(poll.os.environ, env, clear=True), \
                mock.patch.object(poll.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            poll.import_report("nuclei", 9, source="bababou")
        sent = run.call_args.kwargs["env"]
        self.assertEqual((sent["DEFECTDOJO_SCAN_TYPE"], sent["DEFECTDOJO_SERVICE_ID"],
                          sent["DEFECTDOJO_ENGAGEMENT_ID"]), ("SARIF", "nabla-site-bababou", "12"))
        self.assertTrue(run.call_args.args[0][-1].endswith("site-bababou/site-bababou-9-nuclei.json"))

    def test_engagement_id_comes_from_the_variable_then_from_iac_for_bababou_only(self):
        declared = json.loads((poll.ROOT / "config/security/defectdojo-engagements.json").read_text())
        iac = str(declared["products"][0]["engagements"][0]["engagementId"])
        name = "DEFECTDOJO_SITE_BABABOU_ENGAGEMENT_ID"
        with mock.patch.dict(poll.os.environ, {}, clear=True):
            self.assertEqual(poll.engagement_id(name), iac)  # id déclaré en IaC
            for other in ("COMPOSE", "SITE_ALBAN", "FASTAPI_SAMPLE"):
                self.assertEqual(poll.engagement_id(f"DEFECTDOJO_{other}_ENGAGEMENT_ID"), "")
        with mock.patch.dict(poll.os.environ, {name: "12"}, clear=True):
            self.assertEqual(poll.engagement_id(name), "12")  # la variable prime
        # Import réel : l'id IaC vaut engagement, mais l'approbation reste exigée.
        with mock.patch.dict(poll.os.environ, {"DEFECTDOJO_IMPORT_APPROVED": "YES"}, clear=True), \
                mock.patch.object(poll.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            poll.import_report("nuclei", 9, source="bababou")
        self.assertEqual(run.call_args.kwargs["env"]["DEFECTDOJO_ENGAGEMENT_ID"], iac)
        # Sans noms, DefectDojo répond 400 « product_name parameter missing » : noms IaC transmis.
        sent = run.call_args.kwargs["env"]
        self.assertEqual(sent["DEFECTDOJO_PRODUCT_NAME"], declared["products"][0]["name"])
        self.assertEqual(sent["DEFECTDOJO_ENGAGEMENT_NAME"], declared["products"][0]["engagements"][0]["name"])
        with mock.patch.dict(poll.os.environ, {"DEFECTDOJO_SITE_BABABOU_PRODUCT_NAME": "p",
                                               "DEFECTDOJO_SITE_BABABOU_ENGAGEMENT_NAME": "e"}, clear=True):
            self.assertEqual(poll.engagement_names("SITE_BABABOU"), ("p", "e"))  # la variable prime
        with mock.patch.dict(poll.os.environ, {}, clear=True):
            self.assertEqual(poll.engagement_names("SITE_ALBAN"), ("", ""))  # hors IaC : rien de deviné
        with mock.patch.dict(poll.os.environ, {}, clear=True), \
                mock.patch.object(poll.subprocess, "run", side_effect=AssertionError("import")):
            with self.assertRaises(SystemExit):
                poll.import_report("nuclei", 9, source="bababou")
        # Fichier IaC illisible, sans importEnv ou à id non numérique : jamais d'id deviné.
        for content in ("{", '{"products": []}', '{"products": [{"engagements": [{"importEnv": "%s"}]}]}' % name):
            with tempfile.TemporaryDirectory() as directory, mock.patch.dict(poll.os.environ, {}, clear=True):
                path = Path(directory) / "engagements.json"
                path.write_text(content, encoding="utf-8")
                with mock.patch.object(poll, "ENGAGEMENTS", path):
                    self.assertEqual(poll.engagement_id(name), "")
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(poll.os.environ, {}, clear=True):
            path = Path(directory) / "engagements.json"
            path.write_text('{"products": [{"engagements": [{"importEnv": "%s", "engagementId": "4; rm"}]}]}' % name,
                            encoding="utf-8")
            with mock.patch.object(poll, "ENGAGEMENTS", path), \
                    mock.patch.object(poll.subprocess, "run", side_effect=AssertionError("import")):
                with self.assertRaises(SystemExit):
                    poll.import_report("nuclei", 9, source="bababou")

    def test_bababou_stage_and_check_stay_offline_by_default(self):
        with mock.patch.object(poll.Path, "exists", return_value=False), \
                mock.patch.object(poll.Path, "is_file", return_value=False), \
                mock.patch.object(poll.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            self.assertEqual(poll.stage("nuclei", 88, source="bababou"), "NO_FINDINGS_OR_MISSING")
        args = run.call_args.args[0]
        self.assertEqual((args[args.index("--source") + 1], args[args.index("--kind") + 1]),
                         ("bababou", "nuclei"))
        with mock.patch.object(poll, "installation_token", side_effect=AssertionError("token")), \
                mock.patch.object(sys, "argv", ["poll", "--check", "--source", "bababou"]), \
                contextlib.redirect_stdout(StringIO()) as output:
            self.assertEqual(poll.main(), 0)
        self.assertIn("bababou:zap,trivy,nuclei", output.getvalue())
        with mock.patch.object(pull, "installation_token", side_effect=AssertionError("token")), \
                mock.patch.object(sys, "argv", ["pull", "--source", "bababou", "--kind", "nuclei",
                                                "--run-id", "9"]), \
                contextlib.redirect_stdout(StringIO()) as output:
            pull.main()
        self.assertIn("CHECK_ONLY", output.getvalue())

    def test_import_script_accepts_sarif_for_bababou_only_in_dry_run(self):
        script = SECURITY / "import-scan-defectdojo.sh"
        text = script.read_text()
        self.assertIn('"SARIF"', text)
        self.assertIn("site-bababou/site-bababou-[1-9][0-9]*-(trivy|nuclei)[.]json", text)
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "site-bababou-9-nuclei.json"
            report.write_text(json.dumps(nuclei_sarif()))
            env = {**os.environ, "DEFECTDOJO_SCAN_TYPE": "SARIF", "DEFECTDOJO_ENGAGEMENT_ID": "7"}
            ok = subprocess.run(["bash", str(script), "--check", str(report)], capture_output=True,
                                text=True, env={**env, "DEFECTDOJO_SERVICE_ID": "nabla-site-bababou"})
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn("scan=SARIF", ok.stdout)
            for service in ("nabla-site-alban", "nabla-compose"):
                refused = subprocess.run(["bash", str(script), "--check", str(report)],
                                         capture_output=True, text=True,
                                         env={**env, "DEFECTDOJO_SERVICE_ID": service})
                self.assertNotEqual(refused.returncode, 0, service)

    def test_bababou_zap_route_is_still_the_existing_master_dast(self):
        example = {
            "id": 17, "name": "Production DAST", "head_branch": "master",
            "conclusion": "success", "status": "completed", "event": "schedule",
            "head_sha": "c" * 40,
        }
        with mock.patch.object(poll, "metadata", return_value={"workflow_runs": [example]}) as metadata:
            self.assertEqual(poll.latest_runs("fixture", source="bababou"), {"zap": 17})
            routes = [call.args[0] for call in metadata.call_args_list]
            self.assertTrue(all("nabla-site-bababou" in route for route in routes))
            self.assertTrue(any("master-dast.yml" in route for route in routes))

    def test_bababou_zap_remains_blocked_until_source_minimized(self):
        approved = pull.SOURCES["bababou"]["hosts"]
        safe = {
            "site": [{
                "@name": "https://www.bababou.com",
                "alerts": [{"riskcode": "3", "pluginid": "10035",
                            "alert": "ZAP passive rule 10035"}],
            }],
        }
        report = pull.filter_findings("zap", json.dumps(safe).encode(), approved)
        self.assertIn(b"OWASPZAPReport", report)
        raw = json.loads(json.dumps(safe))
        raw["site"][0]["alerts"][0]["responseheader"] = "Set-Cookie: PRIVATE"
        with self.assertRaises(SystemExit):
            pull.filter_findings("zap", json.dumps(raw).encode(), approved)
        safe["site"][0]["@name"] = "https://defectdojo.int.albandrieu.com"
        with self.assertRaises(SystemExit):
            pull.filter_findings("zap", json.dumps(safe).encode(), approved)

    def test_github_routes_are_repo_and_workflow_allowlisted(self):
        allowed = github._RUNS.fullmatch(
            "repos/AlbanAndrieu/nabla-site-bababou/actions/"
            "workflows/master-dast.yml/runs?branch=master&per_page=10"
        )
        self.assertIsNotNone(allowed)
        self.assertIsNone(github._RUNS.fullmatch(
            "repos/AlbanAndrieu/other/actions/"
            "workflows/production-dast.yml/runs?branch=master&per_page=10"
        ))
        self.assertIsNone(github._RUNS.fullmatch(
            "repos/AlbanAndrieu/nabla-site-bababou/actions/"
            "workflows/prod-rce.yml/runs?branch=master&per_page=10"
        ))

    def test_every_polled_workflow_route_is_allowlisted(self):
        # Une source sans sa route faisait échouer la collecte (GITHUB_ROUTE_NOT_ALLOWED, fastapi ZAP).
        for name, source in poll.SOURCES.items():
            for workflow in source["workflow_files"].values():
                route = (f"repos/{source['repository']}/actions/workflows/"
                         f"{workflow}/runs?branch=master&per_page=10")
                self.assertIsNotNone(github._RUNS.fullmatch(route), (name, workflow))

    def test_poll_default_is_offline_without_token_or_network(self):
        with (
            mock.patch.object(poll, "installation_token", side_effect=AssertionError("token touched")),
            mock.patch.object(poll, "metadata", side_effect=AssertionError("network called")),
            mock.patch.object(sys, "argv", ["poll", "--check"]),
            contextlib.redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(poll.main(), 0)
        self.assertIn("no token or LAN access", output.getvalue())

    def test_probe_never_downloads_or_imports(self):
        with (
            mock.patch.dict(poll.os.environ, {"DEFECTDOJO_FASTAPI_PULL_APPROVED": "YES"}, clear=True),
            mock.patch.object(poll.os, "geteuid", return_value=0),
            mock.patch.object(poll.Path, "is_dir", return_value=True),
            mock.patch.object(poll, "installation_token", return_value="private-fixture"),
            mock.patch.object(poll, "latest_runs", return_value={"trivy": 123}),
            mock.patch.object(poll, "stage", side_effect=AssertionError("download forbidden")),
            mock.patch.object(poll, "import_report", side_effect=AssertionError("import forbidden")),
            mock.patch.object(sys, "argv", ["poll", "--source", "fastapi-sample", "--kind", "trivy", "--probe-auth"]),
            contextlib.redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(poll.main(), 0)
        self.assertIn("eligible_run=123", output.getvalue())
        self.assertNotIn("private-fixture", output.getvalue())

    def test_automatic_import_needs_separate_opt_in(self):
        with (
            mock.patch.object(poll.os, "environ", {}),
            mock.patch.object(poll.os, "geteuid", return_value=0),
            mock.patch.object(poll.Path, "is_dir", return_value=True),
            mock.patch.object(sys, "argv", ["poll", "--pull-and-import"]),
        ):
            with self.assertRaises(SystemExit):
                poll.main()


if __name__ == "__main__":
    main()
