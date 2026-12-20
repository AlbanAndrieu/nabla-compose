"""Contrat hors ligne du cron TrueNAS OpenGrep : aucun réseau, scanner, secret ni DefectDojo."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import runpy
import subprocess
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cron = load("scripts/security/run-opengrep-cron.py", "run_opengrep_cron")
sast = load("scripts/security/sast-sarif.py", "sast_sarif_for_cron")
contract = runpy.run_path(str(ROOT / "scripts/security/sarif_report_contract.py"))
validator = runpy.run_path(str(ROOT / "scripts/security/validate-defectdojo-report.py"))["validate"]


def raw_sarif(*levels: str) -> dict:
    """SARIF OpenGrep brut synthétique, avec tout ce que l'import doit retirer."""
    rules = [{"id": f"python.lang.security.rule-{i}", "name": "x",
              "shortDescription": {"text": "Opengrep Finding: x"},
              "fullDescription": {"text": f"Rule message {i}"},
              "defaultConfiguration": {"level": level}, "properties": {"tags": ["security"]}}
             for i, level in enumerate(levels)]
    results = [{"ruleId": rule["id"], "message": {"text": "interpolated secret = 'hunter2'"},
                "fingerprints": {"matchBasedId/v1": "a" * 128 + "_0"}, "properties": {},
                "codeFlows": [{"threadFlows": []}], "fixes": [{"artifactChanges": []}],
                "locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": "app/main.py", "uriBaseId": "%SRCROOT%"},
                    "region": {"startLine": 3 + i, "endLine": 4, "snippet": {"text": "password = 'hunter2'"}}}}]}
               for i, rule in enumerate(rules)]
    return {"version": "2.1.0", "runs": [{
        "tool": {"driver": {"name": "Opengrep", "semanticVersion": "2.1.0", "rules": rules}},
        "invocations": [{"executionSuccessful": True}], "results": results}]}


def minimal() -> dict:
    result = contract["minimize_opengrep"](raw_sarif("error", "warning"))
    assert result is not None
    return result


def test_pins_are_simple_stable_and_match_the_vendored_corpus():
    pins = cron.load_pins()
    assert set(pins) == {"schemaVersion", "scanner", "rules"} and pins["schemaVersion"] == 1
    assert set(pins["scanner"]) == {"version", "url", "sha256"}
    assert set(pins["rules"]) == {"source", "commit", "path", "sha256"}
    assert pins["scanner"]["url"].startswith("https://github.com/opengrep/opengrep/releases/download/v")
    data = (ROOT / pins["rules"]["path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == pins["rules"]["sha256"]
    assert pins["rules"]["commit"].encode() in data.splitlines()[1]
    assert (ROOT / "config/security/opengrep/LICENSE").is_file()


def test_pins_refuse_a_drifted_or_foreign_scanner(tmp_path):
    good = json.loads(cron.PINS.read_text(encoding="utf-8"))
    for change in (lambda p: p["scanner"].update(url="https://example.org/opengrep_linux_x86"),
                   lambda p: p["scanner"].update(sha256="0" * 63),
                   lambda p: p["rules"].update(sha256="0" * 64),
                   lambda p: p.update(extra=True)):
        pins = copy.deepcopy(good)
        change(pins)
        path = tmp_path / "pins.json"
        path.write_text(json.dumps(pins), encoding="utf-8")
        with pytest.raises(ValueError):
            cron.load_pins(path)


def test_engagement_table_is_exact_and_provisioned():
    repos = cron.load_engagements()
    assert {repo: entry["productId"] for repo, entry in repos.items()} == {
        "nabla-compose": 1, "fastapi-sample": 3, "nabla-site-bababou": 4, "nabla-site-alban": 5}
    assert {entry["engagement"] for entry in repos.values()} == {"OpenGrep SAST (master)"}
    # Engagements « OpenGrep SAST (master) » créés le 20/12/2026 dans DefectDojo.
    assert {repo: entry["engagementId"] for repo, entry in repos.items()} == {
        "nabla-compose": 10, "fastapi-sample": 11, "nabla-site-bababou": 12, "nabla-site-alban": 13}


def test_minimization_keeps_error_path_line_rule_and_rule_message_only():
    doc = minimal()
    text = json.dumps(doc)
    for forbidden in ("snippet", "fixes", "codeFlows", "properties", "uriBaseId", "fingerprints",
                      "hunter2", "endLine", "invocations"):
        assert forbidden not in text
    results = doc["runs"][0]["results"]
    assert results == [{"ruleId": "python.lang.security.rule-0", "level": "error",
                        "message": {"text": "Rule message 0"},
                        "locations": [{"physicalLocation": {"artifactLocation": {"uri": "app/main.py"},
                                                            "region": {"startLine": 3}}}]}]
    validator("nabla-compose-opengrep", "SARIF", json.dumps(doc).encode())


def test_no_error_finding_means_nothing_to_import():
    assert contract["minimize_opengrep"](raw_sarif("warning", "note")) is None


@pytest.mark.parametrize("label, change", [
    ("snippet", lambda d: d["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"]
     .update(snippet={"text": "x"})),
    ("fixes", lambda d: d["runs"][0]["results"][0].update(fixes=[])),
    ("codeFlows", lambda d: d["runs"][0]["results"][0].update(codeFlows=[])),
    ("properties", lambda d: d["runs"][0]["results"][0].update(properties={})),
    ("absolute path", lambda d: d["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
     ["artifactLocation"].update(uri="/etc/passwd")),
    ("file URI", lambda d: d["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
     ["artifactLocation"].update(uri="file:///srv/app/main.py")),
    ("https URI", lambda d: d["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
     ["artifactLocation"].update(uri="https://github.com/x/y")),
    ("parent path", lambda d: d["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
     ["artifactLocation"].update(uri="../secret")),
    ("result message", lambda d: d["runs"][0]["results"][0].update(message={"text": "code"})),
    ("warning level", lambda d: d["runs"][0]["results"][0].update(level="warning")),
    ("empty", lambda d: d["runs"][0].update(results=[])),
])
def test_validator_refuses_unminimized_opengrep_sarif(label, change):
    doc = minimal()
    change(doc)
    with pytest.raises(ValueError):
        validator("nabla-site-alban-opengrep", "SARIF", json.dumps(doc).encode())


def test_sarif_profiles_do_not_cross_producers():
    nuclei = {"version": "2.1.0", "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
              "runs": [{"tool": {"driver": {"name": "Nuclei", "rules": [
                  {"id": "panel", "shortDescription": {"text": "Nuclei template panel"}}]}},
                  "results": [{"ruleId": "panel", "level": "error",
                               "message": {"text": "Nuclei template panel"}}]}]}
    with pytest.raises(ValueError):
        validator("nabla-site-bababou-opengrep", "SARIF", json.dumps(nuclei).encode())
    with pytest.raises(ValueError):
        validator("nabla-site-bababou", "SARIF", json.dumps(minimal()).encode())


def test_scan_profile_counts_parse_warnings_and_refuses_other_notifications():
    note = {"descriptor": {"id": "Other syntax error"}, "level": "warning", "message": {"text": "x"}}
    internal = {**note, "descriptor": {"id": "Internal matching error"}}
    assert sast.parse_warnings({"toolExecutionNotifications": [note, internal]}) == 2
    for bad in ({**note, "level": "error"}, {**note, "descriptor": {"id": "Timeout"}}):
        with pytest.raises(ValueError):
            sast.parse_warnings({"toolExecutionNotifications": [bad]})


def run_process(tmp_path, *, engagement, approved, scanned):
    target = {"product": "nabla-compose", "productId": 1, "engagement": "OpenGrep SAST (master)",
              "engagementId": engagement}
    work, inbox = tmp_path / "work", tmp_path / "inbox"
    work.mkdir()
    with mock.patch.object(cron, "scan", return_value=scanned), \
            mock.patch.object(cron, "submit") as submit:
        line = cron.process("nabla-compose", target, Path("/opengrep"), {}, approved,
                            work_root=work, inbox=inbox, today="2026-12-21")
    assert not list(work.iterdir())  # répertoire jetable toujours supprimé
    return line, submit, inbox / "nabla-compose-2026-12-21-opengrep.json"


def test_not_provisioned_collects_without_import(tmp_path):
    line, submit, staged = run_process(tmp_path, engagement=None, approved=True, scanned=minimal())
    assert line.startswith("NOT_PROVISIONED: nabla-compose findings=1")
    submit.assert_not_called()
    assert staged.stat().st_mode & 0o777 == 0o600


def test_missing_approval_collects_without_import(tmp_path):
    line, submit, staged = run_process(tmp_path, engagement=12, approved=False, scanned=minimal())
    assert line.startswith("COLLECTED: nabla-compose findings=1")
    submit.assert_not_called()
    assert staged.is_file()


def test_approved_engagement_imports_and_empty_report_imports_nothing(tmp_path):
    line, submit, staged = run_process(tmp_path, engagement=12, approved=True, scanned=minimal())
    assert line.startswith("IMPORTED: nabla-compose-2026-12-21-opengrep.json")
    submit.assert_called_once()
    empty = tmp_path / "empty"
    empty.mkdir()
    line, submit, staged = run_process(empty, engagement=12, approved=True, scanned=None)
    assert line.startswith("EMPTY:")
    submit.assert_not_called()
    assert not staged.exists()


def test_submit_uses_sarif_parser_and_opengrep_producer(tmp_path):
    target = {"product": "fastapi-sample", "productId": 3, "engagement": "OpenGrep SAST (master)",
              "engagementId": 21}
    with mock.patch.object(cron.subprocess, "run") as run, \
            mock.patch.dict(cron.os.environ, {"DEFECTDOJO_FASTAPI_IMPORT_APPROVED": "YES"}):
        cron.submit("fastapi-sample", target, tmp_path / "fastapi-sample-2026-12-21-opengrep.json")
    env = run.call_args.kwargs["env"]
    assert (env["DEFECTDOJO_SCAN_TYPE"], env["DEFECTDOJO_SERVICE_ID"], env["DEFECTDOJO_ENGAGEMENT_ID"]) == (
        "SARIF", "fastapi-sample-opengrep", "21")
    assert "DEFECTDOJO_FASTAPI_IMPORT_APPROVED" not in env
    assert env["DEFECTDOJO_IMPORT_RECEIPT_FILE"].endswith("fastapi-sample-2026-12-21-opengrep.import-response.json")


def test_approval_requires_a_root_only_reference(tmp_path):
    assert cron.import_approved(tmp_path / "missing") is False
    path = tmp_path / ".env.secrets"
    path.write_text("DEFECTDOJO_IMPORT_APPROVED=YES\n", encoding="utf-8")
    path.chmod(0o600)
    assert cron.import_approved(path) is False  # non root dans le test : refusé


def test_failed_repository_does_not_block_the_others(tmp_path, capsys):
    seen = []

    def process(repo, *args):
        seen.append(repo)
        if repo == "nabla-site-alban":
            raise subprocess.CalledProcessError(2, "sast")
        return f"EMPTY: {repo} findings=0 (nothing imported)"

    with mock.patch.object(cron.os, "geteuid", return_value=0), \
            mock.patch.object(cron, "WORK_ROOT", tmp_path / "work"), \
            mock.patch.object(cron, "ensure_scanner", return_value=Path("/opengrep")), \
            mock.patch.object(cron, "import_approved", return_value=False), \
            mock.patch.object(cron, "process", side_effect=process), \
            mock.patch.object(cron.os, "umask"):
        assert cron.main(["--run"]) == 1
    out = capsys.readouterr().out
    assert seen == sorted(cron.REPOS)
    assert "REJECTED: nabla-site-alban: CalledProcessError" in out
    assert "INCOMPLETE: 1 repository scan(s) rejected" in out


def test_scanner_install_verifies_the_pinned_digest(tmp_path):
    payload = b"\x7fELF fake opengrep"
    pins = {"scanner": {"version": "9.9.9", "url": "https://github.com/opengrep/opengrep/releases/download/v9.9.9/opengrep_linux_x86",
                        "sha256": hashlib.sha256(payload).hexdigest()}}
    with mock.patch.object(cron.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
        binary = cron.ensure_scanner(pins, tmp_path)
    assert binary == tmp_path / "9.9.9/opengrep" and binary.stat().st_mode & 0o777 == 0o755
    assert (tmp_path / "9.9.9").stat().st_mode & 0o777 == 0o755
    pins["scanner"]["version"] = "9.9.8"
    with mock.patch.object(cron.urllib.request, "urlopen", return_value=io.BytesIO(b"tampered")), \
            pytest.raises(ValueError, match="pinned"):
        cron.ensure_scanner(pins, tmp_path)
    assert not list((tmp_path / "9.9.8").iterdir())


def test_cron_is_declared_daily_at_0130_as_root_and_guarded():
    reconcile = load("scripts/truenas/reconcile-cron-jobs.py", "reconcile_cron_for_opengrep")
    spec = next(s for s in reconcile.OWNED if s["description"] == "nabla-opengrep-sast")
    assert spec["user"] == "root"
    assert (spec["schedule"]["minute"], spec["schedule"]["hour"], spec["schedule"]["dom"],
            spec["schedule"]["dow"]) == ("30", "1", "*", "*")
    assert spec["command"].endswith("/scripts/security/run-opengrep-cron.py --run")
    assert "nabla-opengrep-sast)" in (ROOT / "scripts/truenas/cron-notify.sh").read_text(encoding="utf-8")
