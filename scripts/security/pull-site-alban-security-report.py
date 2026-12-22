"""Pull a strictly allowlisted master security artifact into a private inbox.

No public DefectDojo URL is used. A separate existing, explicitly approved
import-scan-defectdojo.sh command owns any mutation of DefectDojo.
"""

from __future__ import annotations

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zipfile import BadZipFile, ZipFile

SOURCES = {
    "alban": {
        "repository": "AlbanAndrieu/nabla-site-alban",
        "hosts": frozenset({"www.albanandrieu.com", "albanandrieu.com"}),
        "kinds": frozenset({"trivy", "nuclei", "zap"}),
    },
    "bababou": {
        "repository": "AlbanAndrieu/nabla-site-bababou",
        "hosts": frozenset({"www.bababou.com", "bababou.com"}),
        "kinds": frozenset({"zap", "trivy", "nuclei"}),
    },
    # ZAP hebdomadaire des deux déploiements (TrueNAS via Access et FastAPI Cloud).
    "fastapi-sample": {
        "repository": "AlbanAndrieu/fastapi-sample",
        "hosts": frozenset({"fastapi-sample.albandrieu.com", "fastapi-sample.fastapicloud.dev"}),
        "kinds": frozenset({"zap"}),
    },
    # Nuclei externe hebdomadaire : hôtes = config/security/external-attack-surface.txt.
    "compose": {
        "repository": "AlbanAndrieu/nabla-compose",
        "hosts": frozenset(),  # résolus par external_hosts() : une seule liste versionnée
        "kinds": frozenset({"nuclei"}),
    },
}
INBOX_ROOT = Path("/mnt/cpool/defectdojo/imports")
MAX_ZIP_BYTES = 10_000_000
MAX_REPORT_BYTES = 8_000_000
KINDS = {
    "trivy": ("Supply Chain Security (Trivy)", "trivy-security.json", "Trivy Scan"),
    # upload-artifact retire le dossier commun `nuclei-results/` : le membre est à la racine du ZIP.
    "nuclei": ("Nuclei public DAST (Site Alban)", "nuclei.jsonl", "Nuclei Scan"),
    "zap": ("Production DAST", "report_json.json", "ZAP Scan"),
}
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
# Bababou : le workflow `Security deep scan (master)` porte Trivy et Nuclei. Chaque
# artefact est nommé par `run_id` (rétention 3 jours) ; ses membres sont énumérés.
DEEP_SCAN = "Security deep scan (master)"
KINDS_BY_SOURCE = {
    "bababou": {
        "trivy": (DEEP_SCAN, "trivy-master.json", "Trivy Scan"),
        # Nuclei sorti du scan profond (quotidien) vers son workflow hebdomadaire (20/12/2026).
        "nuclei": ("Nuclei public DAST (Bababou)", "nuclei-master.sarif", "SARIF"),
    },
    "fastapi-sample": {"zap": ("OWASP ZAP Web and API", "report_json.json", "ZAP Scan")},
    "compose": {"nuclei": ("External attack surface (homelab)", "nuclei.jsonl", "Nuclei Scan")},
}
ARTIFACT_PREFIX = {
    ("bababou", "trivy"): "trivy-master-", ("bababou", "nuclei"): "nuclei-master-",
    ("fastapi-sample", "zap"): "zap-fastapi-report-",
    ("compose", "nuclei"): "external-attack-surface-",
}
ARTIFACT_MEMBERS = {
    ("bababou", "trivy"): frozenset({"trivy-master.json", "sbom-master.cdx.json"}),
    ("bababou", "nuclei"): frozenset({"nuclei-master.sarif"}),
    ("compose", "nuclei"): frozenset({"nuclei.jsonl"}),
}
EXTERNAL_TARGETS = Path(__file__).resolve().parents[2] / "config/security/external-attack-surface.txt"


def external_hosts(path: Path = EXTERNAL_TARGETS) -> frozenset[str]:
    """Hôtes HTTPS déclarés pour le scan externe de Compose (commentaires et options ignorés)."""
    hosts = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        url = line.split("#", 1)[0].split()
        if url:
            parsed = urlsplit(url[0])
            if parsed.scheme != "https" or not parsed.hostname:
                fail("invalid external attack surface target")
            hosts.add(parsed.hostname)
    return frozenset(hosts)


def fail(message: str) -> None:
    raise SystemExit("REJECTED: " + message)


def kind_spec(source: str, kind: str) -> tuple[str, str, str]:
    """(workflow, fichier dans l'archive, parser DefectDojo) pour ce dépôt."""
    return KINDS_BY_SOURCE.get(source, {}).get(kind, KINDS[kind])


# Read-only API client; Authorization never crosses a storage redirect.
from github_actions_artifact_api import api, artifact_expired, metadata, GitHubArtifactError  # noqa: E402
from github_app_auth import installation_token  # noqa: E402
from sarif_report_contract import minimize_nuclei  # noqa: E402
from zap_report_contract import decode_report, validate_minimized  # noqa: E402


def allowed_artifact(kind: str, run: dict, run_id: int, source: str = "alban") -> str:
    workflow, _, _ = kind_spec(source, kind)
    if (
        run.get("name") != workflow
        or run.get("head_branch") != "master"
        or run.get("conclusion") != "success"
        or run.get("event") not in {"schedule", "workflow_dispatch", "push"}
        or not isinstance(run.get("head_sha"), str)
        or not SHA_RE.fullmatch(run["head_sha"])
    ):
        fail("run is not a successful trusted master scan")
    if (source, kind) in ARTIFACT_PREFIX:
        return f"{ARTIFACT_PREFIX[(source, kind)]}{run_id}"
    if kind == "trivy":
        return "trivy-master-" + run["head_sha"]
    if kind == "nuclei":
        return f"nuclei-public-{run_id}"
    return "zap-production-report"


APPROVED_HOSTS = SOURCES["alban"]["hosts"]


def public_origin(value: object, approved_hosts=None) -> str:
    """Retain only the canonical HTTPS origin, never credentials or URL paths."""
    if approved_hosts is None:
        approved_hosts = APPROVED_HOSTS
    if not isinstance(value, str):
        fail("missing approved public target")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in approved_hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
    ):
        fail("scan result references a non-allowlisted target")
    return f"https://{parsed.hostname}"


def filter_findings(kind: str, raw: bytes, approved_hosts=None, source: str = "alban") -> bytes:
    """Produce a minimal, parser-compatible report; never stage raw HTTP evidence."""
    if approved_hosts is None:
        approved_hosts = APPROVED_HOSTS
    if len(raw) > MAX_REPORT_BYTES:
        fail("extracted report exceeds private size budget")
    if source == "bababou" and kind == "nuclei":
        # SARIF déjà assaini à la source : on le reconstruit, on ne l'« ajuste » pas.
        if len(raw) > 1_000_000:
            fail("Nuclei SARIF exceeds the minimized budget")
        minimal = minimize_nuclei(json.loads(raw), approved_hosts)
        return b"" if minimal is None else json.dumps(minimal, separators=(",", ":")).encode()
    if kind == "nuclei":
        kept: list[str] = []
        for line in raw.decode("utf8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if source == "compose" and isinstance(item, dict):
                # Format déjà minimisé par minimize-external-nuclei.py : {host, severity, template_id}.
                if set(item) - {"host", "severity", "template_id", "matcher"}:
                    fail("unexpected external Nuclei field")
                item = {"template-id": item.get("template_id"), "host": f"https://{item.get('host')}",
                        "info": {"severity": item.get("severity")}}
            if not isinstance(item, dict) or not isinstance(item.get("info"), dict):
                fail("invalid Nuclei finding")
            severity = str(item["info"].get("severity", "")).lower()
            if severity not in {"critical", "high"}:
                continue
            origin = public_origin(item.get("matched-at") or item.get("host"), approved_hosts)
            template = item.get("template-id") or item.get("templateID")
            if not isinstance(template, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,150}", template):
                fail("invalid Nuclei template identity")
            # Reflected template titles can contain HTTP content; use the ID.
            name = template
            kept.append(
                json.dumps(
                    {
                        "template-id": template,
                        "type": "http",
                        "info": {"name": name, "severity": severity},
                        "matched-at": origin,
                    },
                    separators=(",", ":"),
                )
            )
        return ("\n".join(kept) + ("\n" if kept else "")).encode()

    if kind == "zap":
        try:
            payload = decode_report(raw)
            validate_minimized(payload, approved_hosts)
        except (ValueError, TypeError, KeyError):
            fail("invalid minimized ZAP producer report")
    else:
        payload = json.loads(raw)
    if not isinstance(payload, dict):
        fail("invalid report object")

    if kind == "trivy":
        results = payload.get("Results")
        if not isinstance(results, list):
            fail("invalid Trivy results")
        safe_results = []
        fields = ("VulnerabilityID", "PkgName", "InstalledVersion", "FixedVersion", "Severity")
        for result in results:
            if not isinstance(result, dict):
                fail("invalid Trivy result")
            target = result.get("Target")
            # Only the npm lockfile is approved for the site-alban product.
            if not isinstance(target, str) or not re.fullmatch(r"(?:[^/]+/)*package-lock\.json", target):
                continue
            safe_vulnerabilities = []
            for vuln in result.get("Vulnerabilities") or []:
                if not isinstance(vuln, dict):
                    fail("invalid Trivy vulnerability")
                if str(vuln.get("Severity", "")).upper() not in {"CRITICAL", "HIGH"}:
                    continue
                candidate = {k: vuln[k] for k in fields if isinstance(vuln.get(k), str)}
                if not all(k in candidate for k in ("VulnerabilityID", "PkgName", "Severity")):
                    fail("invalid Trivy vulnerability identity")
                safe_vulnerabilities.append(candidate)
            if safe_vulnerabilities:
                safe_results.append(
                    {
                        "Target": "package-lock.json",
                        "Class": "lang-pkgs",
                        "Type": "npm",
                        "Vulnerabilities": safe_vulnerabilities,
                    }
                )
        if not safe_results:
            return b""
        return json.dumps(
            {"SchemaVersion": 2, "ArtifactName": f"nabla-site-{source}",
             "ArtifactType": "filesystem", "Results": safe_results},
            separators=(",", ":"),
        ).encode()

    if kind == "zap":
        # Defense in depth: only accept ZAP already minimized by its producer.
        # Filtering a raw GitHub artifact after download cannot undo disclosure.
        report = ElementTree.Element("OWASPZAPReport", {"version": "2.17"})
        count = 0
        for site in payload["site"]:
            origin = site["@name"]
            host = urlsplit(origin).hostname
            element = ElementTree.SubElement(
                report, "site",
                {"name": origin, "host": host, "port": "443", "ssl": "true"},
            )
            alerts_element = ElementTree.SubElement(element, "alerts")
            for alert in site["alerts"]:
                pluginid = alert["pluginid"]
                title = alert["alert"]
                node = ElementTree.SubElement(alerts_element, "alertitem")
                for key, value in (
                    ("pluginid", pluginid),
                    ("alert", title),
                    ("riskcode", "3"),
                    ("confidence", "2"),
                    ("desc", "High-risk passive ZAP alert; raw HTTP evidence withheld."),
                    ("solution", "Review the finding against the private scanner evidence."),
                    ("reference", f"https://www.zaproxy.org/docs/alerts/{pluginid}/"),
                ):
                    ElementTree.SubElement(node, key).text = value
                instances = ElementTree.SubElement(node, "instances")
                instance = ElementTree.SubElement(instances, "instance")
                ElementTree.SubElement(instance, "uri").text = origin
                ElementTree.SubElement(instance, "method").text = "GET"
                count += 1
        if count == 0:
            return b""
        # DefectDojo's ZAP Scan importer uses XML, not ZAP JSON.
        return ElementTree.tostring(report, encoding="utf-8", xml_declaration=True)
    fail("unsupported report type")

def fetch_raw(source: str, kind: str, run_id: int, token: str) -> bytes | None:
    """Télécharge l'artefact allowlisté d'un run master réussi, renvoie son seul rapport.

    None : l'artefact a expiré (rétention de 3 jours) avant la collecte.
    """
    repo = SOURCES[source]["repository"]
    _, filename, _ = kind_spec(source, kind)
    run = metadata(f"repos/{repo}/actions/runs/{run_id}", token)
    artifact_name = allowed_artifact(kind, run, run_id, source)
    artifacts = metadata(f"repos/{repo}/actions/runs/{run_id}/artifacts", token)
    matches = [
        a for a in artifacts.get("artifacts", [])
        if a.get("name") == artifact_name and not a.get("expired")
    ]
    if not matches and artifact_expired(artifacts, artifact_name, run):
        return None  # rétention écoulée avant la collecte : rien à importer, pas un rejet
    if len(matches) != 1:
        fail("required allowlisted master artifact missing or ambiguous")
    artifact = matches[0]
    if not isinstance(artifact.get("id"), int) or not 0 < artifact.get("size_in_bytes", 0) <= MAX_ZIP_BYTES:
        fail("artifact size/id invalid")
    archive = api(f"repos/{repo}/actions/artifacts/{artifact['id']}/zip", token)
    if len(archive) > MAX_ZIP_BYTES:
        fail("download exceeds zip limit")
    expected = ARTIFACT_MEMBERS.get((source, kind))
    try:
        with ZipFile(BytesIO(archive)) as zipped:
            members = zipped.infolist()
            matching = [m for m in members if m.filename == filename]
            if len(matching) != 1 or matching[0].file_size > MAX_REPORT_BYTES:
                fail("archive does not contain the expected bounded report")
            if kind == "zap" and (len(members) != 1 or members[0].filename != filename):
                fail("ZAP producer uploaded unapproved additional raw files")
            if expected is not None:
                # Seuls les membres énumérés sont admis ; les autres (SBOM) ne sont jamais lus.
                names = [m.filename for m in members]
                if len(set(names)) != len(names) or not set(names) <= expected:
                    fail("producer uploaded unapproved additional raw files")
                if any(m.is_dir() or ((m.external_attr >> 16) & 0o170000) == 0o120000 for m in members):
                    fail("unsafe ZIP member")
            if any(m.is_dir() or ((m.external_attr >> 16) & 0o170000) == 0o120000
                   or m.file_size > MAX_REPORT_BYTES for m in matching):
                fail("unsafe ZIP report member")
            return zipped.read(matching[0])
    except (ValueError, KeyError, UnicodeError, OSError, BadZipFile, GitHubArtifactError):
        fail("malformed archive or report")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=sorted(SOURCES), default="alban")
    parser.add_argument("--kind", choices=sorted(KINDS), required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--pull", action="store_true", help="fetch and filter; NEVER import automatically")
    args = parser.parse_args()
    if args.run_id <= 0:
        fail("run id must be positive")
    source = dict(SOURCES[args.source])
    if args.source == "compose":
        source["hosts"] = external_hosts()
    if args.kind not in source["kinds"]:
        fail("scan type not allowlisted for this repository")
    repo = source["repository"]
    inbox = INBOX_ROOT / f"site-{args.source}"
    workflow, _, scan_type = kind_spec(args.source, args.kind)
    print(f"Policy: {args.kind} -> {scan_type}; source=successful master {workflow}")
    if not args.pull:
        print("CHECK_ONLY: no network, no token, no DefectDojo mutation")
        return

    token = installation_token(repo)
    raw = fetch_raw(args.source, args.kind, args.run_id, token)
    if raw is None:
        print("ARTIFACT_EXPIRED: retention elapsed before collection; nothing imported")
        return
    try:
        filtered = filter_findings(args.kind, raw, source["hosts"], args.source)
    except (ValueError, KeyError, UnicodeError, OSError, GitHubArtifactError):
        fail("malformed archive or report")
    if not filtered or not filtered.strip():
        print("NO_ACTIONABLE_FINDINGS: nothing imported")
        return
    if inbox.is_symlink():
        fail("inbox must not be a symlink")
    inbox.mkdir(parents=True, exist_ok=True, mode=0o700)
    inbox.chmod(0o700)  # ACL NFSv4 héritées (dataset defectdojo) : mkdir donne 770, chmod explicite
    if inbox.stat().st_uid != 0 or inbox.stat().st_mode & 0o077:
        fail("inbox ownership/permissions must be root-only")
    suffix = "xml" if args.kind == "zap" else "json"
    out = inbox / f"site-{args.source}-{args.run_id}-{args.kind}.{suffix}"
    descriptor = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    # L'ACL ZFS héritée de l'inbox ignore le mode d'os.open (fichier créé en 0770) : l'import le rejetterait.
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(filtered)
    print(f"READY: restricted report {out}; manually approve import as {scan_type}")


if __name__ == "__main__":
    main()
