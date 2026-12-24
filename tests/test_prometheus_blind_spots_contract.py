"""No scrape job may fail silently: missing metrics never mean healthy (H05)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROMETHEUS = ROOT / "apps/prometheus"
DASHBOARD = ROOT / "apps/grafana/config/dashboards/observability/stack-health.json"

# No alert is built on these jobs and Gatus probes the service itself.
PROBED_BY_GATUS = {"docling", "fastapi_sample", "garage", "influxdb", "kafka_exporter", "n8n", "ntopng", "pyroscope"}
# Alert files whose metrics no job collects: receive-observability-h05-h14, task 3.3.
WITHOUT_SOURCE = {"minio.rules.yml"}


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def jobs() -> set[str]:
    return {job["job_name"] for job in load(PROMETHEUS / "prometheus.yml")["scrape_configs"]}


def alerts() -> list[tuple[str, dict]]:
    return [(path.name, rule) for path in sorted((PROMETHEUS / "rules").glob("*.rules.yml"))
            for group in load(path)["groups"] for rule in group["rules"] if "alert" in rule]


def selected(expr: str) -> set[str]:
    """Scrape jobs named by the job matchers of an expression."""
    found = set()
    for operator, value in re.findall(r'\bjob(=~|=)"([^"]+)"', expr):
        found |= {job for job in jobs() if (re.fullmatch(value, job) if operator == "=~" else value == job)}
    return found


def watched() -> set[str]:
    return {job for _, rule in alerts()
            if re.search(r"\bup\{[^}]*\}\s*==\s*0|\babsent\(", rule["expr"]) for job in selected(rule["expr"])}


def test_every_job_is_watched_or_exempt() -> None:
    assert jobs() - watched() == PROBED_BY_GATUS


def test_exempt_jobs_feed_no_alert_and_have_a_gatus_probe() -> None:
    used = set().union(*(selected(rule["expr"]) for _, rule in alerts()))
    assert not used & PROBED_BY_GATUS
    probes = (ROOT / "config/monitoring/gatus-endpoints.yml").read_text(encoding="utf-8")
    names = re.sub(r"[^a-z0-9]", "", " ".join(re.findall(r"- name: (.*)", probes)).lower())
    assert not [job for job in PROBED_BY_GATUS if job.replace("_", "") not in names]


def test_alert_files_without_source_are_known() -> None:
    assert WITHOUT_SOURCE <= {name for name, _ in alerts()}
    assert "minio" not in {job.split("_")[0] for job in jobs()}, "MinIO is collected: drop its exemption"


def test_no_dashboard_turns_missing_alerts_into_zero() -> None:
    text = DASHBOARD.read_text(encoding="utf-8")
    json.loads(text)
    assert "vector(0)" not in text
    tested = load(PROMETHEUS / "tests/nabla-core.test.yml")["tests"][-1]["promql_expr_test"][0]["expr"]
    assert json.dumps(tested)[1:-1] in text, "the tested expression is the one displayed"
