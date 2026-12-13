"""Hermetic contract: ntopng history in InfluxDB, Slack alerts and DHCP ranges."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = ROOT / "apps/ntopng/entrypoint.sh"
BOOTSTRAP = ROOT / "scripts/truenas/bootstrap-ntopng-influxdb.sh"
CONTROL = ROOT / "scripts/ntopng/control.sh"


def test_entrypoint_switches_to_influxdb_only_with_a_password() -> None:
    script = ENTRYPOINT.read_text(encoding="utf-8")
    subprocess.run(["sh", "-n", str(ENTRYPOINT)], check=True)
    assert 'SET ntopng.prefs.ifid_0.dhcp_ranges "172.17.0.2-172.17.0.254"' in script
    branch = script[script.index('if [ -n "${influx_password}" ]') : script.index("exec ntopng")]
    assert "redis-cli SET ntopng.prefs.timeseries_driver influxdb" in branch
    assert "redis-cli SET ntopng.prefs.timeseries_driver rrd" in branch.split("else", 1)[1]
    # The password goes through stdin, never through redis-cli's argv.
    assert "| redis-cli -x SET ntopng.prefs.influx_password" in branch
    assert '"http://127.0.0.1:31055"' in branch
    assert script.index("dhcp_ranges") < script.index("exec ntopng")


def test_influx_password_is_an_optional_field_of_the_ntopng_item() -> None:
    manifest = json.loads((ROOT / "config/secrets/manifest.json").read_text(encoding="utf-8"))
    item = next(i for i in manifest["items"] if i["app"] == "ntopng")
    specs = {s["env"]: s for s in item["secrets"]}
    assert specs["NTOPNG_INFLUXDB_PASSWORD"]["allowEmpty"] is True
    assert specs["NTOPNG_ADMIN_PASSWORD"].get("allowEmpty", False) is False


def test_bootstrap_scopes_the_v1_user_and_hides_secrets() -> None:
    script = BOOTSTRAP.read_text(encoding="utf-8")
    subprocess.run(["bash", "-n", str(BOOTSTRAP)], check=True)
    assert BOOTSTRAP.stat().st_mode & 0o111
    assert "RETENTION_SECONDS=$((30 * 24 * 3600))" in script
    assert 'select(.token == $u)' in script
    assert script.count('{action: "read", resource: {type: "buckets", id: $b') == 1
    assert script.count('{action: "write", resource: {type: "buckets", id: $b') == 1
    assert "jq -nc '{password: $ENV.PW}'" in script
    # --check needs no admin token; --apply refuses to run without one.
    assert script.index('if [[ "${MODE}" == "--check" ]]') < script.index("INFLUXDB_ADMIN_TOKEN:-")
    assert "-u " not in script and "--user" not in script


def test_control_sends_only_serious_non_flow_alerts_to_syslog() -> None:
    script = CONTROL.read_text(encoding="utf-8")
    # One alert path (H05): ntopng -> Alloy syslog -> Loki ruler -> Alertmanager -> Apprise.
    assert 'endpoint_conf_type: "syslog"' in script
    assert 'syslog_alert_format: "plaintextrfc"' in script  # RFC 5424, what Alloy parses
    assert "SYSLOG_HOST=172.17.0.24" in script and "SYSLOG_PORT=1514" in script
    assert 'recipient_minimum_severity: "5"' in script
    assert 'recipient_check_entities: "0,1,2,9"' in script  # 4 = flow, kept off
    # No direct Slack webhook any more.
    assert "ALERTMANAGER_SLACK_WEBHOOK_URL" not in script
    assert "slack_webhook" not in script
    rule = (ROOT / "apps/grafana/config/loki-rules/ntopng.yml").read_text(encoding="utf-8")
    assert '{job="syslog", app="ntopng"}' in rule


def test_control_replaces_slack_only_once_syslog_delivers() -> None:
    script = CONTROL.read_text(encoding="utf-8")
    assert "POST /lua/edit_notification_recipient.lua" in script
    # The state is ok only once the recipient exists, so a half creation is repaired.
    assert "SYSLOG=no-recipient" in script
    assert script.index('if [[ "${SYSLOG}" == absent ]]') < script.index(
        'if [[ "${SYSLOG}" == no-recipient ]]'
    ) < script.index('if [[ "${SLACK}" == present && "${SYSLOG}" == ok ]]')
    # Slack goes only once the ruler serves the rule, so alerts never stop.
    assert script.index("! ruler_has_ntopng") < script.index('action: "remove"')
    # A remaining Slack endpoint is drift: check never reports CONVERGED with two paths.
    assert '"${SLACK}" == absent ]] || status=DRIFT' in script
    assert "--app ntopng --apply --update-existing" in script


def test_control_syncs_the_vault_before_reading_it() -> None:
    script = CONTROL.read_text(encoding="utf-8")
    # A stale cache would make apply rotate a password that already exists.
    assert script.index("bw sync >/dev/null") < script.index("read_state\n")


def test_bootstrap_treats_a_missing_bucket_or_user_as_absent() -> None:
    script = BOOTSTRAP.read_text(encoding="utf-8")
    # InfluxDB 2.9 answers 404 for both on the first --apply; curl -f made it fail.
    assert 'bucket_id="$(lookup "/api/v2/buckets' in script
    assert 'auth_id="$(lookup "/private/legacy/authorizations' in script
    assert "404) printf '{}'" in script


def _run_abuse_lists(tmp_path, secret_line: str) -> dict:
    import re
    import subprocess

    script = (ROOT / "apps/ntopng/entrypoint.sh").read_text(encoding="utf-8")
    block = re.search(r"^abuse_key=.*?^unset abuse_key\n", script, re.S | re.M).group(0)
    block = block.replace("/usr/share/ntopng/httpdocs/misc/lists/custom", str(tmp_path))
    block = block.replace('chown root:ntop "${list}"', ":")
    secrets = tmp_path / "secrets"
    secrets.write_text(secret_line + "\n", encoding="utf-8")
    subprocess.run(["sh", "-c", f'set -eu; secret_file="{secrets}"\n{block}'], check=True)
    lists = {}
    for name in ("urlhaus", "threatfox"):
        listing = tmp_path / f"{name}.list"
        assert listing.stat().st_mode & 0o007 == 0  # the URL holds the Auth-Key
        lists[name] = json.loads(listing.read_text(encoding="utf-8"))
    return lists


def test_abuse_lists_use_the_keyed_export_urls(tmp_path) -> None:
    key = "k" * 20  # built at run time: not a credential
    got = _run_abuse_lists(tmp_path, f"NTOPNG_ABUSECH_AUTH_KEY='{key}'")
    assert got["urlhaus"] == {
        "name": "Abuse.ch URLhaus", "format": "hosts", "enabled": True, "update_interval": 86400,
        "url": f"https://urlhaus-api.abuse.ch/v2/files/exports/{key}/hostfile.txt",
        "category": "malware",
    }
    assert got["threatfox"]["name"] == "ThreatFox"
    assert got["threatfox"]["url"] == f"https://threatfox-api.abuse.ch/v2/files/exports/{key}/hostfile.txt"


def test_abuse_lists_are_disabled_without_a_safe_key(tmp_path) -> None:
    for line in ("OTHER=1", 'NTOPNG_ABUSECH_AUTH_KEY=abc","enabled":true,"x":"0123456789'):
        got = _run_abuse_lists(tmp_path, line)
        assert got["urlhaus"]["enabled"] is False
        assert got["threatfox"]["url"] == "https://threatfox.abuse.ch/"
