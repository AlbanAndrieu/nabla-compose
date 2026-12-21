#!/usr/bin/env python3
"""Fail-closed allowlist and schema validation for private DefectDojo imports."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "config/security/defectdojo-allowed-imports.json"


def validate_fastapi_image(report: dict, *, require_actionable: bool = True) -> bool:
    """Shared native image profile; empty findings can be observed but not imported."""
    if (not isinstance(report, dict)
            or report.get("SchemaVersion") != 2
            or report.get("ArtifactType") != "container_image"
            or report.get("ArtifactName") != "ghcr.io/albanandrieu/fastapi-sample:latest"
            or not isinstance(report.get("Results"), list)
            or not 0 < len(report["Results"]) <= 1000):
        raise ValueError("unexpected FastAPI image report provenance")
    total = 0
    for row in report["Results"]:
        if not isinstance(row, dict) or row.get("Secrets") or row.get("Misconfigurations") or row.get("Licenses"):
            raise ValueError("private non-vulnerability evidence forbidden")
        if not isinstance(row.get("Target"), str) or not row["Target"]:
            raise ValueError("missing image scan target")
        findings = row.get("Vulnerabilities")
        if findings is None:
            findings = []
        if not isinstance(findings, list) or len(findings) > 5000:
            raise ValueError("invalid image findings")
        for finding in findings:
            if (not isinstance(finding, dict)
                    or finding.get("Severity") not in {"UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
                    or not all(isinstance(finding.get(k), str) and finding[k]
                               for k in ("VulnerabilityID", "PkgName"))):
                raise ValueError("invalid native image vulnerability")
            total += 1
    if require_actionable and not total:
        raise ValueError("no actionable image findings")
    return total > 0


def validate_private_native_zap(data: bytes, approved_hosts: set[str]) -> None:
    """Review-bound native ZAP XML. Preserve HTTP evidence only on TrueNAS."""
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("XML entities and document types forbidden")
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise ValueError("invalid native ZAP XML") from exc
    if root.tag != "OWASPZAPReport":
        raise ValueError("expected native OWASP ZAP XML")
    sites = root.findall("site")
    if not 0 < len(sites) <= 20:
        raise ValueError("invalid native ZAP site count")

    def check_url(value: str) -> None:
        if not isinstance(value, str) or value != value.strip():
            raise ValueError("invalid native ZAP URL")
        url = urlsplit(value)
        if (
            url.scheme != "https" or url.hostname not in approved_hosts
            or url.username is not None or url.password is not None
            or url.port not in (None, 443) or url.fragment
        ):
            raise ValueError("native ZAP target outside the approved HTTPS site")
        # Paths and query strings are intentionally retained on PRIVATE reports.

    count = 0
    for site in sites:
        check_url(site.get("name", ""))
        host = site.get("host")
        if host is not None and host != urlsplit(site.get("name", "")).hostname:
            raise ValueError("native ZAP site host mismatch")
        alerts = site.findall("alerts/alertitem")
        if len(alerts) > 2500:
            raise ValueError("too many native ZAP alerts")
        for alert in alerts:
            pluginid = alert.findtext("pluginid", "")
            severity = alert.findtext("riskcode", "")
            if not re.fullmatch(r"[0-9]{1,10}", pluginid) or severity not in {"0", "1", "2", "3"}:
                raise ValueError("invalid native ZAP finding identity or risk")
            instances = alert.findall("instances/instance")
            if len(instances) > 2500:
                raise ValueError("too many native ZAP instances")
            for instance in instances:
                check_url(instance.findtext("uri", ""))
            count += 1
    # A valid zero-finding scan is still a complete report. Do not lose
    # remediation/closure evidence just because there were no alerts.


WORKSTATION_TITLE = re.compile(
    r"(Lynis) ([A-Z]+-[0-9]{4}): (.+)|(OpenSCAP) ([a-z0-9_-]+): (.+)", re.DOTALL
)
WORKSTATION_SEVERITY = {"Lynis": {"Medium", "Low"}, "OpenSCAP": {"High", "Medium", "Low", "Info"}}
INTERNAL_ADDRESS = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def validate_workstation_host(report: dict) -> None:
    """Exact contract of ansible-workstation files/export-defectdojo-findings.py (Lynis + OpenSCAP)."""
    if set(report) != {"name", "type", "findings"} or (
        report["name"] != "Nabla workstation host scans"
        or report["type"] != "Workstation Host Scan"
        or not isinstance(report["findings"], list)
        or not 0 < len(report["findings"]) <= 1000
    ):
        raise ValueError("invalid workstation-host Generic Findings envelope")
    seen = set()
    for row in report["findings"]:
        if not isinstance(row, dict) or set(row) != {
            "title", "severity", "description", "unique_id_from_tool", "active", "verified"
        }:
            raise ValueError("unapproved workstation-host finding fields")
        if not all(isinstance(row[k], str) for k in ("title", "severity", "description")):
            raise ValueError("workstation-host finding text must be strings")
        match = WORKSTATION_TITLE.fullmatch(row["title"])
        if not match:
            raise ValueError("workstation-host title must be '(Lynis|OpenSCAP) <id>: <text>'")
        tool, ident, text = match.group(1, 2, 3) if match[1] else match.group(4, 5, 6)
        expected_id = "workstation-" + hashlib.sha256(f"{tool}|{ident}|{text}".encode()).hexdigest()
        if (row["unique_id_from_tool"] != expected_id
                or row["severity"] not in WORKSTATION_SEVERITY[tool]
                or row["active"] is not True
                or row["verified"] is not False
                or not 0 < len(row["description"]) <= 2000
                or INTERNAL_ADDRESS.search(row["title"] + " " + row["description"])
                or expected_id in seen):
            raise ValueError("unapproved workstation-host finding, internal address or duplicate")
        seen.add(expected_id)


SECURITY_AUDIT_SEVERITY = {"Critical", "High", "Medium", "Low", "Info"}
SECURITY_AUDIT_FIELDS = {
    "title", "severity", "description", "file_path", "line", "unique_id_from_tool", "active", "verified"
}
SECURITY_AUDIT_PATH = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_./@+-]{0,299}")


def validate_security_audit(repo: str, report: dict) -> None:
    """Exact contract of scripts/security/export-security-audit-findings.py (security-audit skill)."""
    if set(report) != {"name", "type", "findings"} or (
        report["name"] != f"Nabla security-audit {repo}"
        or report["type"] != "Security Audit Skill"
        or not isinstance(report["findings"], list)
        or not 0 < len(report["findings"]) <= 500
    ):
        raise ValueError("invalid security-audit Generic Findings envelope")
    seen = set()
    for row in report["findings"]:
        if not isinstance(row, dict) or set(row) != SECURITY_AUDIT_FIELDS:
            raise ValueError("unapproved security-audit finding fields")
        if not all(isinstance(row[k], str) for k in ("title", "severity", "description", "file_path")):
            raise ValueError("security-audit finding text must be strings")
        uid = row["unique_id_from_tool"]
        if (not isinstance(uid, str) or not re.fullmatch(r"security-audit-[0-9a-f]{64}", uid)
                or row["severity"] not in SECURITY_AUDIT_SEVERITY
                or (row["title"].startswith("[needs validation] ") and row["severity"] != "Info")
                or not 0 < len(row["title"]) <= 300
                or not 0 < len(row["description"]) <= 4000
                or not SECURITY_AUDIT_PATH.fullmatch(row["file_path"]) or ".." in row["file_path"].split("/")
                or type(row["line"]) is not int or row["line"] < 1
                or row["active"] is not True
                or row["verified"] is not False
                or INTERNAL_ADDRESS.search(row["title"] + " " + row["description"])
                or uid in seen):
            raise ValueError("unapproved security-audit finding, internal address or duplicate")
        seen.add(uid)


FPF_SEVERITY = {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO", "UNASSIGNED"}


def validate_dependency_track_fpf(report: dict) -> None:
    """Export FPF d'un projet Dependency-Track : composants et identifiants de vulnérabilité seulement."""
    findings = report.get("findings")
    if (set(report) - {"version", "meta", "project", "findings"}
            or not isinstance(report.get("version"), str)
            or not isinstance(report.get("project"), dict)
            or not isinstance(report["project"].get("name"), str)
            or not isinstance(findings, list) or not 0 < len(findings) <= 5000):
        raise ValueError("invalid Dependency-Track FPF envelope")
    for row in findings:
        component = row.get("component") if isinstance(row, dict) else None
        vuln = row.get("vulnerability") if isinstance(row, dict) else None
        if (not isinstance(component, dict) or not isinstance(vuln, dict)
                or set(row) - {"component", "vulnerability", "analysis", "attribution", "matrix"}
                or not isinstance(component.get("name"), str) or not component["name"]
                or not isinstance(vuln.get("vulnId"), str) or not vuln["vulnId"]
                or vuln.get("severity") not in FPF_SEVERITY):
            raise ValueError("unapproved Dependency-Track FPF finding")


def validate_strix_dast(report: dict) -> None:
    """Only minimized, unverified DAST findings from the private FastAPI collector."""
    if set(report) != {"name", "type", "findings"} or (
        report["name"] != "Nabla FastAPI Strix DAST"
        or report["type"] != "Strix DAST"
        or not isinstance(report["findings"], list)
        or not 0 < len(report["findings"]) <= 1000
    ):
        raise ValueError("invalid Strix DAST envelope")
    seen = set()
    for row in report["findings"]:
        if not isinstance(row, dict) or set(row) != {
            "title", "description", "severity", "unique_id_from_tool",
            "active", "verified", "static_finding", "dynamic_finding",
        }:
            raise ValueError("unapproved Strix DAST fields")
        identity = row["unique_id_from_tool"]
        title = row["title"]
        if not isinstance(identity, str) or not re.fullmatch(r"strix-[a-f0-9]{64}", identity):
            raise ValueError("invalid Strix identity")
        if (
            not isinstance(title, str)
            or not re.fullmatch(r"Strix DAST (?:CWE-[1-9][0-9]{0,5}|CVE-[0-9]{4}-[0-9]{4,10}|UNCLASSIFIED) \(" + identity + r"\)", title)
            or row["description"] != "Unverified Strix finding; review the private native SARIF before remediation."
            or not isinstance(row["severity"], str)
            or row["severity"] not in SECURITY_AUDIT_SEVERITY
            or row["active"] is not True
            or row["verified"] is not False
            or row["static_finding"] is not False
            or row["dynamic_finding"] is not True
            or identity in seen
        ):
            raise ValueError("unapproved Strix finding or duplicate")
        seen.add(identity)


def validate(service: str, scanner: str, data: bytes, *, private_zap_native: bool = False) -> None:
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    if not policy.get("defaultDeny"):
        raise ValueError("policy must default deny")
    spec = policy["producers"].get(service)
    if not spec or scanner not in spec["allow"] or scanner in policy["deny"]:
        raise ValueError("project/scan parser not on the explicit allowlist")
    max_bytes = 100_000_000 if private_zap_native else 10_000_000
    if len(data) == 0 or len(data) > max_bytes:
        raise ValueError("invalid report size")
    if private_zap_native and scanner != "ZAP Scan":
        raise ValueError("native ZAP profile requires ZAP Scan parser")
    if scanner == "Nuclei Scan":
        results = []
        for line in data.splitlines():
            if line.strip():
                results.append(json.loads(line))
        if not results:
            raise ValueError("empty Nuclei report")
        for entry in results:
            if not isinstance(entry, dict):
                raise ValueError("invalid Nuclei finding")
            url = entry.get("matched-at") or entry.get("host", "")
            parsed = urlsplit(url)
            if parsed.scheme != "https" or parsed.hostname not in spec["hosts"]:
                raise ValueError("Nuclei target is not in the permitted HTTPS domain set")
            if service in {"nabla-site-alban", "nabla-compose-external"}:
                if parsed.username or parsed.password or parsed.port not in (None, 443):
                    raise ValueError("Nuclei userinfo and custom ports forbidden")
                if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
                    raise ValueError("Nuclei URL must be minimized to origin")
                info = entry.get("info")
                if not isinstance(info, dict) or info.get("severity") not in {"high", "critical"}:
                    raise ValueError("unexpected Nuclei severity")
                if not isinstance(entry.get("template-id"), str) or not entry["template-id"]:
                    raise ValueError("Nuclei template identity missing")
                if set(entry) - {"template-id", "type", "info", "matched-at"}:
                    raise ValueError("raw Nuclei HTTP evidence forbidden")
                if set(info) - {"name", "severity"}:
                    raise ValueError("unapproved Nuclei description or evidence")
        return
    if scanner == "ZAP Scan":
        if private_zap_native:
            if service != "nabla-site-alban":
                raise ValueError("private native ZAP limited to Site Alban")
            validate_private_native_zap(data, set(spec["hosts"]))
            return
        if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
            raise ValueError("XML entities and document types forbidden")
        try:
            root = ElementTree.fromstring(data)
        except ElementTree.ParseError as exc:
            raise ValueError("invalid ZAP XML report") from exc
        if root.tag != "OWASPZAPReport":
            raise ValueError("expected OWASP ZAP XML report")
        sites = root.findall("site")
        if not sites:
            raise ValueError("empty ZAP XML target set")
        total = 0
        for site in sites:
            uri = urlsplit(site.get("name", ""))
            if uri.scheme != "https" or uri.hostname not in spec["hosts"] or uri.query or uri.fragment:
                raise ValueError("ZAP target outside permitted HTTPS hosts")
            for alert in site.findall("alerts/alertitem"):
                if alert.findtext("riskcode") != "3" or not (alert.findtext("pluginid") or "").isdecimal():
                    raise ValueError("unexpected ZAP alert content")
                if alert.find("requestheader") is not None or alert.find("responseheader") is not None:
                    raise ValueError("raw ZAP requests forbidden")
                for instance in alert.findall("instances/instance"):
                    url = urlsplit(instance.findtext("uri", ""))
                    if (
                        url.scheme != "https"
                        or url.hostname not in spec["hosts"]
                        or url.query or url.fragment
                    ):
                        raise ValueError("unsafe ZAP instance URL")
                    if any(instance.find(p) is not None for p in ("requestheader", "requestbody", "responseheader", "responsebody", "evidence", "param", "attack")):
                        raise ValueError("raw ZAP HTTP evidence forbidden")
                total += 1
        if total == 0:
            raise ValueError("no actionable ZAP alerts")
        return
    report = json.loads(data)
    if not isinstance(report, dict):
        raise ValueError("report must be a JSON object")
    if scanner == "Dependency Track Finding Packaging Format (FPF) Export":
        validate_dependency_track_fpf(report)
        return
    if scanner == "Generic Findings Import":
        if service == "fastapi-sample-strix":
            validate_strix_dast(report)
            return
        if service == "workstation-host":
            validate_workstation_host(report)
            return
        if service.endswith("-security-audit"):
            validate_security_audit(service.removesuffix("-security-audit"), report)
            return
        if service != "ctem-mail":
            raise ValueError("Generic Findings Import only approved for CTEM mail and workstation-host")
        if set(report) != {"name", "type", "findings"} or (
            report["name"] != "Nabla CTEM mail authentication"
            or report["type"] != "CTEM Mail Policy"
            or not isinstance(report["findings"], list)
            or not 0 < len(report["findings"]) <= 12
        ):
            raise ValueError("invalid CTEM mail Generic Findings envelope")
        controls = {
            "Invalid SPF configuration": "spf_valid",
            "Invalid DMARC configuration": "dmarc_valid",
            "DMARC policy does not enforce rejection": "dmarc_p",
        }
        seen = set()
        for row in report["findings"]:
            if not isinstance(row, dict) or set(row) != {
                "title", "severity", "description", "unique_id_from_tool", "active", "verified"
            }:
                raise ValueError("unapproved CTEM mail finding fields")
            match = re.fullmatch(r"(.+) \(([a-z0-9.-]+)\)", row["title"])
            if not match or match[1] not in controls or match[2] not in spec["hosts"]:
                raise ValueError("CTEM mail finding out of approved scope")
            key = controls[match[1]]
            expected_id = "ctem-mail-" + hashlib.sha256(
                f"ctem-mail|{match[2]}|{key}".encode()
            ).hexdigest()
            expected_description = (
                "Reviewed checkdmarc policy anomaly: " + key
                + " for the authorized domain " + match[2]
                + ". Verify DNS and sending services before remediation."
            )
            if (row["unique_id_from_tool"] != expected_id
                    or row["description"] != expected_description
                    or row["severity"] != "Medium"
                    or row["active"] is not True
                    or row["verified"] is not False
                    or expected_id in seen):
                raise ValueError("unapproved CTEM mail finding or duplicate")
            seen.add(expected_id)
        return
    if scanner == "Trivy Scan":
        if service == "fastapi-sample-image":
            validate_fastapi_image(report)
            return
        results = report.get("Results")
        if not isinstance(results, list):
            raise ValueError("not a Trivy report")
        if set(report) - {"SchemaVersion", "ArtifactName", "ArtifactType", "Results"}:
            raise ValueError("raw Trivy report metadata forbidden")
        approved_fields = {"VulnerabilityID", "PkgName", "InstalledVersion", "FixedVersion", "Severity"}
        rows = {"nabla-site-alban": {"package-lock.json"}, "nabla-site-bababou": {"package-lock.json"},
                "fastapi-sample": {"uv.lock"}}
        allowed_targets = rows.get(service)
        for row in results:
            if not isinstance(row, dict):
                raise ValueError("invalid Trivy result")
            if "Secrets" in row:
                raise ValueError("Trivy secret evidence forbidden from import")
            if set(row) - {"Target", "Class", "Type", "Vulnerabilities"}:
                raise ValueError("raw Trivy evidence forbidden")
            target = row.get("Target")
            if not isinstance(target, str):
                raise ValueError("Trivy target missing")
            if allowed_targets is not None and target not in allowed_targets:
                raise ValueError("unapproved project lockfile target")
            if service == "nabla-compose":
                if not re.fullmatch(
                    r"(?:uv[.]lock|poetry[.]lock|Pipfile[.]lock|package-lock[.]json|"
                    r"pnpm-lock[.]yaml|requirements[A-Za-z0-9._-]*[.]txt)", target
                ):
                    raise ValueError("compose report must target an approved lockfile")
            findings = row.get("Vulnerabilities")
            if not isinstance(findings, list) or not findings:
                raise ValueError("Trivy report row has no actionable findings")
            for finding in findings:
                if (
                    not isinstance(finding, dict)
                    or finding.get("Severity") not in {"HIGH", "CRITICAL"}
                    or not all(
                        isinstance(finding.get(k), str) and finding[k]
                        for k in ("VulnerabilityID", "PkgName")
                    )
                    or set(finding) - approved_fields
                ):
                    raise ValueError("unapproved Trivy evidence or severity")
        if service in {"nabla-site-alban", "nabla-site-bababou", "fastapi-sample"} and not results:
            raise ValueError("empty lockfile report")
    elif scanner == "SARIF":
        # Seul le SARIF Nuclei assaini de Bababou ; la liste blanche par producteur borne le service.
        if len(data) > 1_000_000:
            raise ValueError("SARIF report exceeds the minimized budget")
        profile = runpy.run_path(str(Path(__file__).resolve().with_name("sarif_report_contract.py")))
        if service.endswith("-opengrep"):
            # SAST OpenGrep déjà minimisé : chemin relatif, ligne, ruleId, message de règle.
            profile["validate_opengrep_minimal"](report)
            return
        minimal = profile["minimize_nuclei"](report, spec["hosts"])
        if minimal is None or minimal != report:
            raise ValueError("SARIF carries unapproved content or no finding")
    elif scanner == "CodeQL Scan":
        profile = runpy.run_path(str(Path(__file__).resolve().with_name("sarif_report_contract.py")))
        profile["validate_runs"](report, "CodeQL")
    elif scanner == "Semgrep JSON Report":
        if not isinstance(report.get("results"), list):
            raise ValueError("not a Semgrep report")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--service", required=True)
    parser.add_argument("--scan-type", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--private-zap-native", action="store_true",
                        help="reviewed native ZAP XML, accepted only via TrueNAS importer")
    args = parser.parse_args()
    if not args.report.is_absolute() or args.report.is_symlink() or not args.report.is_file():
        parser.error("absolute regular non-symlink report required")
    try:
        validate(args.service, args.scan_type, args.report.read_bytes(),
                 private_zap_native=args.private_zap_native)
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
        parser.error(f"report rejected: {exc}")
    print(f"ACCEPTABLE: {args.service} / {args.scan_type} (offline schema and scope only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
