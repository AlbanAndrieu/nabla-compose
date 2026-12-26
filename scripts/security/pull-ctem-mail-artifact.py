#!/usr/bin/env python3
"""Read-only GitHub App pull of the existing minimized checkdmarc artifact.

Uses the existing GitHub App's Actions:read token and exact API allowlists.
Only the newest master scheduled/manual run is eligible; no stale fallback.
--check is offline, --pull stages privately, --store also persists to shared PG.
Never imports automatically into DefectDojo or publishes raw DNS evidence.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
import tempfile
from zipfile import ZipFile, BadZipFile

SECURITY = Path(__file__).resolve().parent
sys.path.insert(0, str(SECURITY))
from github_actions_artifact_api import api, metadata, GitHubArtifactError, safe_reason
from github_app_auth import installation_token

REPO = "AlbanAndrieu/nabla-compose"
WORKFLOW = "external-attack-surface.yml"
WORKFLOW_NAME = "External attack surface (homelab)"
REPORT_FILE = "public-mail-deep.json"
REPORT_ROOT = Path("/mnt/cpool/nabla-ops/reports/ctem/amass/mail")
MAX_ZIP = 4_000_000
MAX_JSON = 2_000_000
SHA40 = re.compile(r"[0-9a-f]{40}\Z")


class CtemMailPullError(Exception):
    """Sanitized failure; do not expose connector response or private payload."""


def selected_run(rows: list[dict], now: datetime | None = None,
                 *, allow_failed_workflow: bool = False) -> dict:
    if not isinstance(rows, list) or len(rows) > 10:
        raise CtemMailPullError("RUN_LIST_INVALID")
    candidates = [
        x for x in rows if isinstance(x, dict)
        and x.get("name") == WORKFLOW_NAME
        and x.get("head_branch") == "master"
        and x.get("event") in ("schedule", "workflow_dispatch")
        and type(x.get("id")) is int and x["id"] > 0
        and isinstance(x.get("head_sha"), str)
        and SHA40.fullmatch(x["head_sha"])
    ]
    if not candidates:
        raise CtemMailPullError("NO_ELIGIBLE_MASTER_RUN")
    latest = max(candidates, key=lambda x: x["id"])
    allowed = {"success", "failure"} if allow_failed_workflow else {"success"}
    if latest.get("conclusion") not in allowed or latest.get("status") != "completed":
        raise CtemMailPullError("LATEST_RUN_NOT_SUCCESSFUL")
    stamp = latest.get("created_at")
    try:
        checked = datetime.fromisoformat(stamp)
    except (ValueError, TypeError) as exc:
        raise CtemMailPullError("RUN_TIME_INVALID") from exc
    current = now or datetime.now(timezone.utc)
    if (checked.tzinfo is None or not timedelta(0) <= current - checked
            <= timedelta(days=7)):
        raise CtemMailPullError("RUN_STALE")
    return latest


MAIL_JOB_NAME = "Independent DNS mail policy evidence (checkdmarc and Nuclei)"


def verified_mail_job(rows: list[dict], run_id: int) -> dict:
    """The report producer must pass even if independent mail-auth detects risk.

    A red parent workflow can represent a genuine SPF/DMARC policy violation,
    but a failed or skipped *mail-deep* job never authorizes ingestion.
    """
    if not isinstance(rows, list) or len(rows) > 100:
        raise CtemMailPullError("MAIL_JOB_LIST_INVALID")
    matching = [
        item for item in rows
        if isinstance(item, dict) and item.get("name") == MAIL_JOB_NAME
        and type(item.get("run_id")) is int and item["run_id"] == run_id
        and item.get("status") == "completed" and item.get("conclusion") == "success"
    ]
    if len(matching) != 1:
        raise CtemMailPullError("MAIL_PRODUCER_NOT_VERIFIED")
    return matching[0]


def chosen_artifact(rows: list[dict], run_id: int) -> dict:
    if not isinstance(rows, list) or len(rows) > 100:
        raise CtemMailPullError("ARTIFACT_LIST_INVALID")
    matches = [
        x for x in rows if isinstance(x, dict)
        and x.get("name") == f"public-mail-deep-{run_id}"
        and x.get("expired") is False
        and type(x.get("id")) is int and x["id"] > 0
        and type(x.get("size_in_bytes")) is int and 0 < x["size_in_bytes"] <= MAX_ZIP
    ]
    if len(matches) != 1:
        raise CtemMailPullError("ARTIFACT_MISSING_OR_AMBIGUOUS")
    return matches[0]


def extract_report(content: bytes) -> bytes:
    if not 0 < len(content) <= MAX_ZIP:
        raise CtemMailPullError("ARTIFACT_TOO_LARGE")
    try:
        with ZipFile(BytesIO(content)) as zipfile:
            entries = zipfile.infolist()
            if (len(entries) != 1 or entries[0].filename != REPORT_FILE
                    or entries[0].is_dir() or entries[0].file_size > MAX_JSON
                    or entries[0].compress_size > MAX_ZIP
                    or (entries[0].external_attr >> 16) & 0o170000 == 0o120000):
                raise CtemMailPullError("ARTIFACT_MEMBER_DENIED")
            report = zipfile.read(REPORT_FILE)
    except (BadZipFile, OSError, RuntimeError, KeyError, ValueError):
        raise CtemMailPullError("ARTIFACT_ZIP_INVALID") from None
    if not 0 < len(report) <= MAX_JSON:
        raise CtemMailPullError("ARTIFACT_REPORT_INVALID")
    return report


def report_validator():
    spec = importlib.util.spec_from_file_location(
        "ctem_reports", SECURITY / "store-ctem-summary.py"
    )
    if spec is None or spec.loader is None:
        raise CtemMailPullError("CTEM_VALIDATOR_MISSING")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def private_dir(path: Path) -> None:
    if path.is_symlink():
        raise CtemMailPullError("PRIVATE_INBOX_SYMLINK")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.stat()
    if info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o700:
        raise CtemMailPullError("PRIVATE_INBOX_PERMISSIONS")


def stage_report(report: bytes, run_id: int, dest: Path, store: bool = False) -> str:
    if dest == REPORT_ROOT:
        runpy.run_path(str(Path(__file__).with_name("prepare-nabla-ops-reports.py")))["prepare_ctem"]()
    private_dir(dest)
    path = dest / f"public-mail-deep-{run_id}.json"
    # Validate in a private temporary file before publishing the run filename.
    # An invalid artifact must not poison the immutable per-run staging slot.
    if not 0 < len(report) <= MAX_JSON:
        raise CtemMailPullError("ARTIFACT_REPORT_INVALID")
    validator = report_validator()
    with tempfile.TemporaryDirectory(prefix=".mail-", dir=dest) as scratch:
        candidate = Path(scratch) / REPORT_FILE
        with candidate.open("xb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(report)
        receipt, digest, encoded = validator.validate_receipt("checkdmarc", candidate)
        data = json.loads(report)
        if (receipt["status"] != "OBSERVED_NOT_CERTIFIED"
                or data.get("result") != "OBSERVED_NOT_CERTIFIED"):
            raise CtemMailPullError("MAIL_REPORT_INCOMPLETE")
        # Hard-link publication is atomic and never replaces an existing report.
        try:
            os.link(candidate, path, follow_symlinks=False)
        except FileExistsError:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                    or stat.S_IMODE(info.st_mode) != 0o600
                    or info.st_size != len(report) or path.read_bytes() != report):
                raise CtemMailPullError("STAGED_REPORT_CHANGED") from None
            outcome = "ALREADY_STAGED"
        else:
            outcome = "STAGED"
    if store:
        validator.store(receipt, digest, encoded, validator.secret_password())
        outcome = "STORED"
    return outcome


def run(should_store: bool, *, report_root: Path = REPORT_ROOT) -> str:
    token = installation_token(REPO)
    runs = metadata(
        f"repos/{REPO}/actions/workflows/{WORKFLOW}/runs?branch=master&per_page=10",
        token,
    ).get("workflow_runs")
    # The latest red workflow may still contain an independently completed
    # mail-deep report; do not backtrack to an older green run.
    run_info = selected_run(runs, allow_failed_workflow=True)
    run_id = run_info["id"]
    current_run = metadata(f"repos/{REPO}/actions/runs/{run_id}", token)
    if any(current_run.get(k) != run_info.get(k) for k in (
            "id", "head_sha", "head_branch", "name", "status", "conclusion")):
        raise CtemMailPullError("RUN_PROVENANCE_CHANGED")
    jobs = metadata(
        f"repos/{REPO}/actions/runs/{run_id}/jobs?per_page=100", token
    ).get("jobs")
    verified_mail_job(jobs, run_id)
    artifact_rows = metadata(
        f"repos/{REPO}/actions/runs/{run_id}/artifacts", token
    ).get("artifacts")
    artifact = chosen_artifact(artifact_rows, run_id)
    archive = api(f"repos/{REPO}/actions/artifacts/{artifact['id']}/zip", token)
    report = extract_report(archive)
    result = stage_report(report, run_id, report_root, should_store)
    print(f"ctem_checkdmarc={result}; workflow_run_id={run_id}; "
          "no raw DNS records or candidate names logged")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--pull", action="store_true")
    mode.add_argument("--store", action="store_true")
    opts = parser.parse_args()
    if opts.check:
        print("CHECK: existing GitHub App Actions:read; latest master run with verified mail producer only")
        print("CHECK: single public-mail-deep.json artifact; private store, no Dojo auto import")
        return 0
    if os.geteuid() != 0 or os.environ.get("CTEM_MAIL_PULL_APPROVED") != "YES":
        parser.error("TrueNAS root and CTEM_MAIL_PULL_APPROVED=YES required")
    if opts.store and os.environ.get("CTEM_REPORT_STORE_APPROVED") != "YES":
        parser.error("CTEM_REPORT_STORE_APPROVED=YES required")
    run(opts.store)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (CtemMailPullError, GitHubArtifactError, ValueError, OSError,
            RuntimeError, json.JSONDecodeError) as exc:
        label = (exc.args[0] if isinstance(exc, CtemMailPullError) else
                 safe_reason(exc) if isinstance(exc, GitHubArtifactError)
                 else "CTEM_MAIL_REJECTED")
        raise SystemExit(f"REJECTED: {label}") from None
