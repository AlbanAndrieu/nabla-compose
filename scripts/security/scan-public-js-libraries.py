#!/usr/bin/env python3
"""Outside-in retire.js scan of the JavaScript libraries the public pages load.

Downloads each reviewed page and the scripts it references (GET only, bounded
size and count), runs the pinned retire.js on them and keeps only the library,
its version and the advisories. No page content, cookie or header is kept.
"""
from __future__ import annotations

import argparse
import datetime as dt
from html.parser import HTMLParser
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
ATTRIBUTION = runpy.run_path(str(Path(__file__).with_name("scan_attribution.py")))
EXCLUSIONS = ROOT / "config/security/retire-exclusions.json"
# Reviewed public web frontends; the same owned names as the TLS audit.
TARGETS = (
    "https://www.albanandrieu.com/",
    "https://www.bababou.com/",
    "https://famp-albandrieu.albandrieu.com/",
    "https://truenas.albandrieu.com/",
)
OWNED = ("albandrieu.com", "albanandrieu.com", "bababou.com")
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_SCRIPT_BYTES = 3 * 1024 * 1024
MAX_SCRIPTS = 40
TIMEOUT = 15
SEVERITIES = ("critical", "high", "medium", "low")


class ScriptSources(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.sources: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        src = dict(attrs).get("src")
        if tag == "script" and src:
            self.sources.append(src)


def owned(url: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in OWNED)


class SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect to another host (an SSO login page, a parked domain) is not the
    page to audit: scanning it would report the login page as the application."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (new.scheme != "https" or new.hostname != old.hostname
                or (new.port or 443) != (old.port or 443)
                or new.username is not None or new.password is not None):
            raise Redirected("redirect outside the approved origin")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Redirected(Exception):
    pass


OPENER = urllib.request.build_opener(SameHostRedirects)


def fetch(url: str, limit: int) -> bytes:
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise ValueError("unapproved HTTPS URL")
    request = urllib.request.Request(url, headers=ATTRIBUTION["http_scan_headers"]("retire"))
    # Direct CDN references are allowed, but redirects must stay on their origin.
    # No credentials are supplied by this public scanner.
    with OPENER.open(request, timeout=TIMEOUT) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("oversized response")
    return body


def script_inventory(page_url: str, html: str) -> tuple[list[str], int, int]:
    """Bound external script downloads; report rejected and truncated references."""
    parser = ScriptSources()
    parser.feed(html)
    urls = []
    rejected = 0
    for src in parser.sources:
        try:
            url = urllib.parse.urljoin(page_url, src.strip())
            parsed = urllib.parse.urlsplit(url)
            if (parsed.scheme != "https" or not parsed.hostname
                    or parsed.username is not None or parsed.password is not None):
                rejected += 1
                continue
        except ValueError:
            rejected += 1
            continue
        if url not in urls:
            urls.append(url)
    return urls[:MAX_SCRIPTS], rejected, max(0, len(urls) - MAX_SCRIPTS)


def script_urls(page_url: str, html: str) -> list[str]:
    return script_inventory(page_url, html)[0]


def load_exclusions(today: dt.date, file: Path = EXCLUSIONS) -> tuple[set[tuple[str, str]], list[str]]:
    """Active (host, component) exclusions, and an error for each expired one: an
    expired exclusion is not applied, so the finding comes back until reviewed."""
    data = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {"exclusions": []}
    active, errors = set(), []
    for row in data.get("exclusions", []):
        if not row.get("reason"):
            raise ValueError("an exclusion needs a reason")
        key = (row["host"], row["component"])
        if dt.date.fromisoformat(row["until"]) < today:
            errors.append(f"retire.js exclusion {key[0]}:{key[1]} expired on {row['until']}: review it again")
        else:
            active.add(key)
    return active, errors


def project(raw: dict, host: str, excluded: set[tuple[str, str]]) -> list[dict]:
    findings = {}
    for entry in raw.get("data", []):
        for result in entry.get("results", []):
            component, version = result.get("component"), result.get("version")
            if (host, component) in excluded:
                continue
            for vuln in result.get("vulnerabilities", []):
                severity = vuln.get("severity", "low")
                if severity not in SEVERITIES:
                    continue
                key = (component, version, vuln.get("below", ""), severity)
                ids = vuln.get("identifiers", {})
                findings.setdefault(key, {
                    "component": component, "version": version, "severity": severity,
                    "fixed_in": vuln.get("below", ""), "cves": sorted(ids.get("CVE", [])),
                    "summary": str(ids.get("summary", ""))[:200],
                })
    return sorted(findings.values(), key=lambda f: (SEVERITIES.index(f["severity"]), f["component"]))


def retire(scanner: Path, folder: Path) -> dict:
    # Exit code 13 means "vulnerabilities found", not a failure.
    done = subprocess.run([str(scanner), "--outputformat", "json", "--path", str(folder)],
                          capture_output=True, text=True, timeout=300, check=False)
    if done.returncode not in (0, 13):
        raise RuntimeError(f"retire.js exit {done.returncode}")
    report = json.loads(done.stdout)
    if not isinstance(report, dict) or not isinstance(report.get("data"), list) or report.get("errors"):
        raise ValueError("invalid or incomplete retire.js report")
    return report


def scan(scanner: Path, today: dt.date) -> dict:
    excluded, tool_errors = load_exclusions(today)
    results = []
    for page in TARGETS:
        host = urllib.parse.urlsplit(page).hostname
        row = {"host": host, "status": "INCOMPLETE", "scripts": 0, "findings": []}
        try:
            html = fetch(page, MAX_PAGE_BYTES).decode("utf-8", "replace")
            urls, rejected, truncated = script_inventory(page, html)
            row["scripts_expected"] = len(urls) + rejected + truncated
            row["scripts_skipped"] = rejected + truncated
            if row["scripts_skipped"]:
                tool_errors.append(f"{host}: {row['scripts_skipped']} script references not audited")
            if not urls:
                tool_errors.append(f"{host}: no eligible external script observed")
            with tempfile.TemporaryDirectory(prefix="ctem-retire-") as folder:
                for index, url in enumerate(urls):
                    try:
                        body = fetch(url, MAX_SCRIPT_BYTES)
                        if not body:
                            raise ValueError("empty script response")
                        Path(folder, f"script-{index}.js").write_bytes(body)
                        row["scripts"] += 1
                    except (OSError, ValueError, Redirected, urllib.error.URLError) as exc:
                        tool_errors.append(f"{host}: script {index} not fetched ({type(exc).__name__})")
                if row["scripts"]:
                    row["findings"] = project(retire(scanner, Path(folder)), host, excluded)
            if urls and not row["scripts_skipped"] and row["scripts"] == len(urls):
                row["status"] = "OBSERVED_NOT_CERTIFIED"
        except Redirected:
            # Behind an SSO or moved: not audited, and not a tool failure either.
            row["status"] = "REDIRECTED_OFF_HOST"
            tool_errors.append(f"{host}: redirected outside approved origin, page not audited")
        except urllib.error.HTTPError as exc:
            tool_errors.append(f"{host}: HTTP {exc.code} (WAF or rate limit blocks the scanner)")
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, urllib.error.URLError) as exc:
            tool_errors.append(f"{host}: {type(exc).__name__}")
        results.append(row)
    incomplete = bool(tool_errors) or any(r["status"] != "OBSERVED_NOT_CERTIFIED" for r in results)
    return {"scan_run_ref": ATTRIBUTION["scan_run_ref"]("retire"),
            "status": "INCOMPLETE" if incomplete else "OBSERVED_NOT_CERTIFIED",
            "results": results, "tool_errors": tool_errors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retire", required=True, type=Path, help="pinned retire.js CLI")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not all(owned(t) and t.startswith("https://") for t in TARGETS):
        parser.error("target outside the reviewed scope")
    report = scan(args.retire.resolve(), dt.date.today())
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    count = sum(len(r["findings"]) for r in report["results"])
    print(f"js_hosts={len(report['results'])} vulnerable_libraries={count} status={report['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
