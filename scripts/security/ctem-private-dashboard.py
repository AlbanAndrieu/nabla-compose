"""Join GitHub CI metadata with TrueNAS staged evidence, without asserting a PASS.

Read-only; accepts only normalized outputs of the two Nabla evidence reporters.
Never exposes private paths, URLs, tokens, findings, or report contents.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import stat
import re
import runpy
import tempfile

# Exactly the workflows that have an approved private DefectDojo artifact collector.
SOURCES = {
    "compose-trivy": ("compose", "trivy"),
    "alban-trivy": ("site-alban", "trivy"),
    "alban-nuclei": ("site-alban", "nuclei"),
    "alban-zap": ("site-alban", "zap"),
    "bababou-zap": ("site-bababou", "zap"),
    "fastapi-trivy": ("fastapi-sample", "trivy"),
}
MAX_INPUT = 256_000
MAX_HOURS = 192


def timestamp(value: object, now: datetime, max_hours: int = MAX_HOURS) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return (parsed.tzinfo is not None and
            timedelta(0) <= now - parsed <= timedelta(hours=max_hours))


def load_private_json(path: Path) -> dict:
    """No symlink, lax ACL, foreign owner, oversized or non-JSON input."""
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077 or not 0 < info.st_size <= MAX_INPUT):
        raise ValueError("unsafe evidence input")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        current = os.fstat(handle.fileno())
        if (not stat.S_ISREG(current.st_mode) or current.st_ino != info.st_ino
                or current.st_dev != info.st_dev or current.st_size > MAX_INPUT):
            raise ValueError("evidence file changed")
        value = json.loads(handle.read(MAX_INPUT + 1))
    if not isinstance(value, dict):
        raise ValueError("invalid evidence JSON")
    return value


CRYPTO = runpy.run_path(str(Path(__file__).with_name("crypto-scan-evidence.py")))
COVERAGE = {"INVALID_EVIDENCE", "CATALOG_DRIFT", "ENTITY_UNBOUND", "INCOMPLETE",
            "STALE_OR_MISSING_REPORT", "STAGED_NOT_VALIDATED", "NOT_RUN",
            "OBSERVED_NOT_CERTIFIED", "UNVERIFIED"}


def crypto_section(internal: dict | None, external: dict | None, now: datetime) -> dict:
    """Whitelist aggregate fields, never echo report targets or keys."""
    expected = {(scanner, segment) for scanner, segments in CRYPTO["SEGMENTS"].items()
                for segment in segments}
    rows = [{"id": name, "segment": segment, "coverage": "NOT_RUN"}
            for name, segment in sorted(expected)]
    groups = None
    adverse = None
    if internal is not None:
        try:
            if (internal.get("schema") != "nabla.crypto-status.v1"
                    or not timestamp(internal.get("generated_at"), now)
                    or internal.get("scan_validated") is not False
                    or internal.get("runtime_binding_verified") is not False
                    or not isinstance(internal.get("segments"), list)
                    or len(internal["segments"]) != len(expected)):
                raise ValueError("invalid or stale internal report")
            by_key = {}
            for row in internal["segments"]:
                key = (row["id"], row["segment"])
                if key not in expected or key in by_key or row["coverage"] not in COVERAGE:
                    raise ValueError("invalid segment")
                by_key[key] = {"id": key[0], "segment": key[1], "coverage": row["coverage"]}
            policy = internal["policy"]
            counts = policy["counts"]
            if (policy["revision"] != CRYPTO["POLICY_REVISION"]
                    or policy["compliance_verified"] is not False
                    or type(internal["invalid_receipts"]) is not int
                    or internal["invalid_receipts"] < 0
                    or counts is not None and (not isinstance(counts, dict)
                    or any(k not in CRYPTO["POLICY_CLASSES"] or type(v) is not int
                           or not 1 <= v <= 102_400_000 for k, v in counts.items()))):
                raise ValueError("invalid policy summary")
            review = policy.get("incomplete_review_counts")
            if review is not None and (not isinstance(review, dict)
                    or any(k not in {"LEGACY_REVIEW", "MODE_REVIEW", "UNKNOWN_REVIEW"}
                           or type(v) is not int or not 1 <= v <= 102_400_000
                           for k, v in review.items())):
                raise ValueError("invalid incomplete review summary")
            rows = [by_key[key] for key in sorted(expected)]
            adverse = review if not internal["invalid_receipts"] else None
            groups = counts if not internal["invalid_receipts"] else None
        except (ValueError, KeyError, TypeError, AttributeError):
            for row in rows:
                row["coverage"] = "UNVERIFIED"
    wan = {"id": "testssl", "segment": "wan-edge", "coverage": "NOT_RUN",
           "policy_counts": None, "run_id": None, "head_sha": None,
           "validation_error": None}
    if external is not None:
        wan["coverage"] = "UNVERIFIED"
        try:
            if (external.get("schema") != "nabla.external-tls-status.v1"
                    or not timestamp(external.get("generated_at"), now)
                    or external.get("vantage") != "github-hosted-external"
                    or external.get("scan_validated") is not False
                    or external.get("negotiation_verified") is not False
                    or external.get("compliance_verified") is not False
                    or external.get("coverage") not in COVERAGE):
                raise ValueError("invalid external summary")
            status = external["coverage"]
            if status == "OBSERVED_NOT_CERTIFIED":
                counts = external["policy_counts"]
                if (not timestamp(external.get("observed_at"), now)
                        or not isinstance(counts, dict)
                        or set(counts) != {"REVIEW_LEGACY_PROTOCOL",
                                           "NO_LEGACY_PROTOCOL_INDICATED", "UNKNOWN"}
                        or any(type(v) is not int or v < 0 for v in counts.values())
                        or type(external.get("targets_expected")) is not int
                        or not 0 < sum(counts.values()) == external["targets_expected"] <= 100
                        or type(external.get("run_id")) is not int or external["run_id"] <= 0
                        or not isinstance(external.get("head_sha"), str)
                        or not re.fullmatch(r"[a-f0-9]{40}", external["head_sha"])):
                    raise ValueError("invalid external counts")
                wan.update(policy_counts=counts, run_id=external["run_id"],
                           head_sha=external["head_sha"])
            wan["coverage"] = status
        except (ValueError, KeyError, TypeError, AttributeError):
            wan["validation_error"] = "invalid_external_summary"
    return {"segments": rows + [wan], "inventory_policy_counts": groups,
            "incomplete_review_counts": adverse,
            "compliance_verified": False, "enforcement_verified": False}


def build(github: dict, private: dict, now: datetime,
          crypto: dict | None = None, external_tls: dict | None = None) -> dict:
    """Match source, scanner AND exact run; stale/failed CI never becomes PASS."""
    if now.tzinfo is None:
        raise ValueError("timezone-aware clock required")
    if (github.get("schema_version") != 1 or private.get("schema_version") != 1
            or not isinstance(github.get("controls"), list)
            or not isinstance(private.get("records"), list)
            or len(github["controls"]) > 80 or len(private["records"]) > 1024):
        raise ValueError("unexpected evidence schema")
    public_fresh = timestamp(github.get("generated_at"), now)
    private_fresh = timestamp(private.get("generated_at"), now)
    rows = []
    seen = set()
    for control in github["controls"]:
        if not isinstance(control, dict) or not isinstance(control.get("id"), str):
            raise ValueError("invalid control")
        identity = control["id"]
        if identity in seen:
            raise ValueError("duplicate control")
        seen.add(identity)
        mapping = SOURCES.get(identity)
        run_id = control.get("run_id")
        if type(run_id) is not int or run_id < 1:
            run_id = None
        execution = control.get("execution")
        if execution not in {"CI_SUCCESS", "CI_FAILED", "INCOMPLETE", "NOT_RUN", "UNVERIFIED"}:
            execution = "UNVERIFIED"
        artifact = control.get("artifact")
        if artifact not in {"AVAILABLE", "MISSING", "NOT_APPLICABLE", "UNVERIFIED"}:
            artifact = "UNVERIFIED"
        row = {"id": identity, "category": ("SERVICE" if identity == "plumber"
                else "PRIVATE" if identity in {"prowler", "trivy-k8s", "defectdojo-import", "dependency-track"}
                else "CI"), "execution": execution if public_fresh else "UNVERIFIED",
               "artifact": artifact if public_fresh else "UNVERIFIED",
               "freshness": (control["freshness"] if public_fresh
                             and control.get("freshness") in {"FRESH", "STALE"}
                             else "UNVERIFIED"),
               "run_id": run_id, "head_sha": (control["head_sha"]
                   if isinstance(control.get("head_sha"), str)
                   and re.fullmatch(r"[a-f0-9]{40}", control["head_sha"]) else None),
               "coverage": "UNVERIFIED", "import": "NOT_VERIFIED",
               "findings": None, "scan_validated": False}
        eligible = (mapping is not None and public_fresh and private_fresh
                    and execution == "CI_SUCCESS" and artifact == "AVAILABLE"
                    and control.get("freshness") == "FRESH" and run_id is not None)
        if mapping is not None and public_fresh and execution == "CI_FAILED":
            row["coverage"] = "CI_FAILED"
        elif mapping is not None and public_fresh and execution == "INCOMPLETE":
            row["coverage"] = "INCOMPLETE"
        elif mapping is not None and not (public_fresh and private_fresh):
            row["coverage"] = "STALE_OR_MISSING_REPORT"
        elif eligible:
            matched = [record for record in private["records"]
                       if isinstance(record, dict)
                       and record.get("source") == mapping[0]
                       and record.get("scanner") == mapping[1]
                       and type(record.get("run_id")) is int
                       and record["run_id"] == run_id]
            if len(matched) == 1:
                item = matched[0]
                if item.get("state") == "STAGED" and item.get("freshness") == "FRESH":
                    row["coverage"] = "STAGED_NOT_VALIDATED"
                    imported = item.get("import")
                    # No status received from the archive may attest live API success.
                    if imported in {"STAGED_NO_IMPORT_PROOF", "PENDING_REVIEW",
                                    "API_ACKNOWLEDGED_UNVERIFIED", "IMPORT_FAILED"}:
                        row["import"] = imported
                    counts = item.get("findings")
                    if (imported == "API_ACKNOWLEDGED_UNVERIFIED"
                            and item.get("findings_verified") is True
                            and timestamp(item.get("findings_observed_at"), now, 24)
                            and isinstance(counts, dict) and set(counts) == {"critical", "high"}
                            and all(type(value) is int and 0 <= value <= 102_400_000
                                    for value in counts.values())):
                        row.update(findings=counts, findings_verified=True,
                                   findings_observed_at=item["findings_observed_at"])
                elif item.get("state") == "INVALID_EVIDENCE":
                    row["coverage"] = "INVALID_EVIDENCE"
            elif len(matched) > 1:
                row["coverage"] = "AMBIGUOUS_EVIDENCE"
            else:
                row["coverage"] = "AWAITING_PRIVATE_EVIDENCE"
        rows.append(row)
    return {"schema_version": 1, "generated_at": now.isoformat(),
            "scope": "private read-only evidence join; no live scan or API assertion",
            "github_report_fresh": public_fresh, "private_report_fresh": private_fresh,
            "findings": None,
            "totals": dict(sorted(Counter(r["coverage"] for r in rows).items())),
            "controls": rows, "crypto": crypto_section(crypto, external_tls, now)}


def html_view(report: dict) -> str:
    css = ("body{font:15px system-ui;max-width:1100px;margin:2rem auto;padding:1rem;"
           "color:#182332}table{width:100%;border-collapse:collapse}"
           "th,td{border-bottom:1px solid #cbd5e1;padding:.55rem;text-align:left}"
           "th{background:#e2e8f0}tr:nth-child(even){background:#f8fafc}"
           "@media(max-width:720px){table{display:block;overflow-x:auto}}")
    cells = []
    for item in report["controls"]:
        values = (item["id"], item["category"], item["execution"],
                  item["artifact"], item["freshness"], item["coverage"], item["import"],
                  (item.get("findings") or {}).get("critical", "—"),
                  (item.get("findings") or {}).get("high", "—"))
        cells.append("<tr>" + "".join("<td>" + escape(str(v)) + "</td>"
                                         for v in values) + "</tr>")
    crypto_rows = "".join("<tr>" + "".join("<td>" + escape(str(item[k])) + "</td>"
                                        for k in ("id", "segment", "coverage")) + "</tr>"
                          for item in report["crypto"]["segments"])
    policy_rows = "".join(
        "<li>" + escape(str(label)) + " : " + escape(json.dumps(report["crypto"][key])) + "</li>"
        for label, key in (("Inventaire (reçus complets)", "inventory_policy_counts"),
                           ("Revue des reçus incomplets", "incomplete_review_counts")))
    wan_counts = report["crypto"]["segments"][-1]["policy_counts"]
    return ("<!doctype html><html lang='fr'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>CTEM · preuve privée</title><style>" + css + "</style><main>"
            "<h1>CTEM · preuves des contrôles</h1><p>Lecture seule · aucun scan "
            "ni complétude certifiée · compteurs indexés sur reçu privé frais.</p>"
            "<p>GitHub à jour : " + str(report["github_report_fresh"]).lower()
            + " · TrueNAS à jour : " + str(report["private_report_fresh"]).lower()
            + "</p><table><thead><tr><th>Contrôle</th><th>Type</th><th>CI</th>"
            "<th>Artefact</th><th>Fraîcheur CI</th><th>Couverture</th><th>DefectDojo</th><th>Critical</th><th>High</th>"
            "</tr></thead><tbody>" + "".join(cells) + "</tbody></table><h2>Crypto · inventaire par point d’observation</h2>"
            "<p>Offres, clés publiques et protocoles observés : aucune attestation de blocage "
            "ou de conformité. Les compteurs de politique ne sont pas des vulnérabilités.</p>"
            "<table><thead><tr><th>Scanner</th><th>Segment</th><th>Évidence</th>"
            "</tr></thead><tbody>" + crypto_rows + "</tbody></table><ul>" + policy_rows
            + "<li>TLS externe : " + escape(json.dumps(wan_counts))
            + "</li></ul></main></html>\n")


def write_private(path: Path, contents: str) -> None:
    """Atomic private output; refuse an existing symlink or writable parent."""
    if path.is_symlink():
        raise ValueError("unsafe output symlink")
    parent = path.parent
    info = parent.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077):
        raise ValueError("output directory must be private and owned")
    fd, tempname = tempfile.mkstemp(prefix=".ctem-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(contents)
        os.replace(tempname, path)
    finally:
        if os.path.exists(tempname):
            os.unlink(tempname)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--render", action="store_true")
    p.add_argument("--github-json", type=Path)
    p.add_argument("--private-json", type=Path)
    p.add_argument("--crypto-json", type=Path)
    p.add_argument("--external-tls-json", type=Path)
    p.add_argument("--output-dir", type=Path)
    opts = p.parse_args()
    if opts.check:
        assert len(SOURCES) == len(set(SOURCES))
        print("CTEM_PRIVATE_DASHBOARD_CONTRACT_OK")
        return 0
    if not all((opts.github_json, opts.private_json, opts.output_dir)):
        p.error("--render requires --github-json, --private-json and --output-dir")
    gh = load_private_json(opts.github_json)
    internal = load_private_json(opts.private_json)
    result = build(gh, internal, datetime.now(timezone.utc),
                   load_private_json(opts.crypto_json) if opts.crypto_json else None,
                   load_private_json(opts.external_tls_json) if opts.external_tls_json else None)
    target = opts.output_dir
    if target.is_symlink():
        raise ValueError("unsafe output directory")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_private(target / "ctem-status.json", json.dumps(result, sort_keys=True, indent=2) + "\n")
    write_private(target / "index.html", html_view(result))
    print("CTEM_PRIVATE_REPORT_WRITTEN" if result["github_report_fresh"] and
          result["private_report_fresh"] else "CTEM_PRIVATE_REPORT_STALE_OR_UNVERIFIED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        raise SystemExit("CTEM_EVIDENCE_REJECTED") from None
