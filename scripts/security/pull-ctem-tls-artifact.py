#!/usr/bin/env python3
"""Read only existing public TLS Actions evidence, never initiate a scan."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import re
import runpy
import sys
from zipfile import ZipFile, BadZipFile

SECURITY = Path(__file__).resolve().parent
sys.path.insert(0, str(SECURITY))
from github_actions_artifact_api import api, metadata, GitHubArtifactError
from github_app_auth import installation_token

TLS = runpy.run_path(str(SECURITY / "run-public-tls-audit.py"))
PQC = runpy.run_path(str(SECURITY / "pqc_tls_contract.py"))
IO = runpy.run_path(str(SECURITY / "scan_evidence_io.py"))
REPO = "AlbanAndrieu/nabla-compose"
PREFIX = f"repos/{REPO}/actions"
WORKFLOW = "external-attack-surface.yml"
NAME = "External attack surface (homelab)"
JOB = "Manual public TLS protocol and certificate audit"
MAX_ZIP = 2_000_000
MAX_JSON = 256_000
SHA = re.compile(r"[0-9a-f]{40}")


def empty(now: datetime, coverage: str, run: dict | None = None) -> dict:
    run = run or {}
    return {"schema": "nabla.external-tls-status.v1", "generated_at": now.isoformat(),
            "coverage": coverage, "vantage": "github-hosted-external",
            "run_id": run.get("id"), "head_sha": run.get("head_sha"),
            "observed_at": run.get("created_at"), "targets_expected": len(TLS["TARGETS"]),
            "policy_counts": None, "scan_validated": False,
            "negotiation_verified": False, "compliance_verified": False}


def project(blob: bytes, *, run_id: int | None = None) -> dict:
    """Accept only the legacy TLS archive or the current TLS/PQC bundle."""
    if not 0 < len(blob) <= MAX_ZIP:
        raise ValueError("archive size")
    with ZipFile(BytesIO(blob)) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if (names not in ({"public-tls-audit.json"}, {"public-tls-audit.json", "public-pqc-scan.json"})
                or len(members) != len(names)
                or any(member.is_dir() or not 0 < member.file_size <= MAX_JSON
                       or (member.external_attr >> 16) & 0o170000 not in (0, 0o100000)
                       for member in members)):
            raise ValueError("archive member")
        data = json.loads(archive.read("public-tls-audit.json"), object_pairs_hook=IO["no_duplicate_keys"])
        if "public-pqc-scan.json" in names:
            if type(run_id) is not int or run_id <= 0:
                raise ValueError("missing PQC run identity")
            companion = json.loads(archive.read("public-pqc-scan.json"), object_pairs_hook=IO["no_duplicate_keys"])
            PQC["validate_complete"](companion, TLS["TARGETS"], f"nabla-compose/pqcscan-tls/{run_id}")
    if (not isinstance(data, dict) or data.get("vantage") != "external-runner-required"
            or data.get("result") != "OBSERVED_NOT_CERTIFIED"
            or not isinstance(data.get("results"), list)
            or len(data["results"]) != len(TLS["TARGETS"])):
        raise ValueError("invalid TLS report")
    seen: set[str] = set()
    counts = {"REVIEW_LEGACY_PROTOCOL": 0, "NO_LEGACY_PROTOCOL_INDICATED": 0, "UNKNOWN": 0}
    for row in data["results"]:
        if (not isinstance(row, dict) or row.get("target") not in TLS["TARGETS"]
                or row["target"] in seen or row.get("status") != "OBSERVED_NOT_CERTIFIED"
                or not isinstance(row.get("findings"), list)
                or not 0 < len(row["findings"]) <= 4096):
            raise ValueError("invalid target evidence")
        seen.add(row["target"])
        for finding in row["findings"]:
            if (not isinstance(finding, dict) or not isinstance(finding.get("id"), str)
                    or not TLS["IDENTIFIER"].fullmatch(finding["id"])
                    or finding.get("severity") not in TLS["LEVELS"] - {"FATAL"}):
                raise ValueError("invalid TLS finding")
        counts[TLS["legacy_protocol_policy"](row["findings"])] += 1
    return counts


def collect(fetch, download, now: datetime) -> dict:
    """Latest actual TLS job wins; unrelated skipped profiles do not mask it."""
    runs = fetch(f"{PREFIX}/workflows/{WORKFLOW}/runs?branch=master&per_page=10")["workflow_runs"]
    if not isinstance(runs, list) or len(runs) > 10:
        raise ValueError("run list")
    candidates = [r for r in runs if isinstance(r, dict) and r.get("name") == NAME
                  and r.get("event") == "workflow_dispatch" and r.get("head_branch") == "master"
                  and type(r.get("id")) is int and r["id"] > 0
                  and isinstance(r.get("head_sha"), str) and SHA.fullmatch(r["head_sha"])]
    for run in sorted(candidates, key=lambda x: x["id"], reverse=True):
        rid = run["id"]
        jobs = fetch(f"{PREFIX}/runs/{rid}/jobs?per_page=100")["jobs"]
        if not isinstance(jobs, list) or len(jobs) > 100:
            raise ValueError("job list")
        selected = [j for j in jobs if isinstance(j, dict) and j.get("name") == JOB]
        if len(selected) != 1 or selected[0].get("run_id") != rid:
            return empty(now, "UNVERIFIED", run)
        job = selected[0]
        if job.get("status") == "completed" and job.get("conclusion") == "skipped":
            continue
        stamp = datetime.fromisoformat(run["created_at"])
        if stamp.tzinfo is None or not timedelta(0) <= now - stamp <= timedelta(days=7):
            return empty(now, "STALE_OR_MISSING_REPORT", run)
        if job.get("status") != "completed" or job.get("conclusion") != "success":
            return empty(now, "INCOMPLETE", run)
        current = fetch(f"{PREFIX}/runs/{rid}")
        if any(current.get(k) != run.get(k) for k in
               ("id", "head_sha", "head_branch", "name", "event", "run_attempt", "status")):
            return empty(now, "UNVERIFIED", run)
        if run.get("status") != "completed":
            return empty(now, "INCOMPLETE", run)
        artifacts = fetch(f"{PREFIX}/runs/{rid}/artifacts")["artifacts"]
        if not isinstance(artifacts, list) or len(artifacts) > 100:
            raise ValueError("artifact list")
        selected = [a for a in artifacts if isinstance(a, dict)
                    and a.get("name") == f"public-tls-audit-{rid}"
                    and a.get("expired") is False and type(a.get("id")) is int
                    and a["id"] > 0 and type(a.get("size_in_bytes")) is int
                    and 0 < a["size_in_bytes"] <= MAX_ZIP]
        if len(selected) != 1:
            return empty(now, "STALE_OR_MISSING_REPORT", run)
        counts = project(download(f"{PREFIX}/artifacts/{selected[0]['id']}/zip"), run_id=rid)
        report = empty(now, "OBSERVED_NOT_CERTIFIED", run)
        report["policy_counts"] = counts
        return report
    return empty(now, "NOT_RUN")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.check:
        print("CTEM_TLS_PULL_CONTRACT_OK; no scan")
        return 0
    now = datetime.now(timezone.utc)
    try:
        token = installation_token(REPO)
        report = collect(lambda route: metadata(route, token),
                         lambda route: api(route, token), now)
    except (GitHubArtifactError, OSError, ValueError, TypeError, KeyError,
            RuntimeError, BadZipFile, AttributeError):
        report = empty(now, "UNVERIFIED")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
