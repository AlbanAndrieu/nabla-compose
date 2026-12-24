"""Hermetic contract: Suricata log rotation, Suricata dashboard and Loki alerts, ntopng exporter."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]
GRAFANA = ROOT / "apps/grafana"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_suricata_entrypoint_installs_an_hourly_size_bounded_rotation() -> None:
    entrypoint = read("apps/suricata/entrypoint.sh")
    config = re.search(r"cat >/etc/logrotate\.d/suricata <<'EOF'\n(.*?)\nEOF\n", entrypoint, re.S)
    assert config, "logrotate config must be written by the entrypoint"
    body = config.group(1)
    for directive in ("su suricata suricata", "maxsize 1G", "rotate 7", "suricatasc -c reopen-log-files"):
        assert directive in body
    assert "/etc/cron.d/nabla-logrotate" in entrypoint
    assert "/usr/sbin/logrotate /etc/logrotate.d/suricata" in entrypoint
    # Written before the image entrypoint starts crond.
    assert entrypoint.index("nabla-logrotate") < entrypoint.index("exec /docker-entrypoint.sh")
    # Rotated files (eve.json.1) must not match the Alloy tail, or Loki ingests them again.
    assert '"/var/log/suricata/*.json"' in (GRAFANA / "config/alloy.alloy").read_text(encoding="utf-8")


def test_entrypoint_is_valid_posix_shell() -> None:
    subprocess.run(["sh", "-n", str(ROOT / "apps/suricata/entrypoint.sh")], check=True)


def test_suricata_dashboard_reads_loki_with_a_host_filter() -> None:
    dashboard = json.loads(read("apps/grafana/config/dashboards/security/suricata.json"))
    assert dashboard["uid"] == "nabla_suricata_ids"
    assert [v["name"] for v in dashboard["templating"]["list"]] == ["host"]
    targets = [t for p in dashboard["panels"] for t in p["targets"]]
    assert targets
    for panel in dashboard["panels"]:
        assert panel["datasource"] == {"type": "loki", "uid": "loki"}
    for target in targets:
        assert '{job="suricata", filename="/var/log/suricata/eve.json"}' in target["expr"]
        assert "$host" in target["expr"]
    ids = [p["id"] for p in dashboard["panels"]]
    assert len(ids) == len(set(ids))


def test_loki_ruler_sends_suricata_alerts_to_alertmanager() -> None:
    loki = yaml.safe_load(read("apps/grafana/config/loki.yml"))
    assert loki["ruler"]["alertmanager_url"] == "http://172.17.0.24:9093"
    assert loki["ruler"]["storage"]["local"]["directory"] == "/etc/loki/rules"
    assert loki["limits_config"]["max_query_series"] >= 5000
    loki_service = yaml.safe_load(read("apps/grafana/compose.yml"))["services"]["loki"]
    # auth_enabled is false: Loki's single tenant is "fake".
    assert "./config/loki-rules:/etc/loki/rules/fake:ro" in loki_service["volumes"]
    rules = yaml.safe_load(read("apps/grafana/config/loki-rules/suricata.yml"))["groups"][0]["rules"]
    by_name = {r["alert"]: r for r in rules}
    assert set(by_name) == {"SuricataHighSeverityAlert", "WorkstationSuricataAlert", "SuricataEventsAbsent"}
    assert '| sev = "1"' in by_name["SuricataHighSeverityAlert"]["expr"]
    assert "172.17.0.57" in by_name["WorkstationSuricataAlert"]["expr"]
    for rule in rules:
        assert rule["labels"]["severity"] in {"warning", "critical"}


def test_loki_alert_history_goes_to_mimir() -> None:
    ruler = yaml.safe_load(read("apps/grafana/config/loki.yml"))["ruler"]
    services = yaml.safe_load(read("apps/grafana/compose.yml"))["services"]
    # The default WAL directory is relative: outside the volume, and lost with the container.
    assert ruler["wal"]["dir"].startswith("/loki/")
    assert "/mnt/cpool/loki:/loki" in services["loki"]["volumes"]
    assert ruler["remote_write"]["enabled"] is True
    [client] = ruler["remote_write"]["clients"].values()
    port = yaml.safe_load(read("apps/grafana/config/mimir.yml"))["server"]["http_listen_port"]
    assert client["url"] == f"http://{services['mimir']['container_name']}:{port}/api/v1/push"
    # Only the alert state leaves Loki, and every rule label survives for the summary.
    assert client["write_relabel_configs"] == [{"source_labels": ["__name__"], "regex": "ALERTS", "action": "keep"}]


def test_ntopng_exporter_uses_an_unprivileged_token_and_is_scraped() -> None:
    exporter = yaml.safe_load(read("apps/ntopng-exporter/compose.yml"))["services"]["ntopng-exporter"]
    assert re.fullmatch(r"aauren/ntopng-exporter:v[\d.]+@sha256:[0-9a-f]{64}", exporter["image"])
    assert exporter["env_file"] == ["/mnt/cpool/secrets/runtime/ntopng-exporter/.env.secrets"]
    # The ntopng App itself keeps its admin password as a file secret, never an env_file.
    assert "env_file" not in yaml.safe_load(read("apps/ntopng/compose.yml"))["services"]["ntopng"]
    assert exporter["ports"] == ["172.17.0.24:9475:3001"]
    assert exporter["read_only"] is True

    config = yaml.safe_load(read("apps/ntopng-exporter/ntopng-exporter.yaml"))
    assert config["ntopng"]["authMethod"] == "token"
    assert not {"token", "password", "user"} & set(config["ntopng"])
    assert config["metric"]["localSubnetsOnly"] == ["172.17.0.0/24", "10.200.0.0/16"]

    prometheus = yaml.safe_load(read("apps/prometheus/prometheus.yml"))
    job = next(j for j in prometheus["scrape_configs"] if j["job_name"] == "ntopng")
    assert job["static_configs"][0]["targets"] == ["172.17.0.24:9475"]

    manifest = json.loads(read("config/secrets/manifest.json"))
    entry = next(a for a in manifest["items"] if a["app"] == "ntopng-exporter")
    assert entry["secrets"][0]["env"] == "NTOPNG_TOKEN"
    control = read("scripts/ntopng/control.sh")
    field = entry["secrets"][0]["field"]
    assert f'"nabla-exporter|ntopng-exporter|{entry["item"]}|{field}|unprivileged|' in control
