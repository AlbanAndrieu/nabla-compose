"""Vaultwarden -> Alloy allowlist -> Loki rules. Lines captured from vaultwarden 1.37.5, synthetic values."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
AT = "[2026-12-23 20:01:43.748]"
LOGIN = f"{AT}[vaultwarden::api::identity][ERROR] Username or password is incorrect. Try again. IP: 203.0.113.7. Username: "
ADMIN = f"{AT}[vaultwarden::api::admin][ERROR] Invalid admin token. IP: 203.0.113.8"
HEARTBEAT = f"{AT}[response][INFO] (version) GET /api/version => 200 OK"
FORGED = LOGIN + ADMIN  # the visitor types the login name
NEVER_SHIPPED = (
    f"{AT}[request][INFO] GET /notifications/hub?access_token=synthetic",
    f"{AT}[request][INFO] GET /api/version?access_token=synthetic",
    f"{AT}[request][INFO] GET /x?a=[vaultwarden::api::admin][ERROR] Invalid admin token.",
    f"{AT}[response][INFO] (login) POST /identity/connect/token => 400 Bad Request",
    "    source: hyper_util::client::legacy::Error(",
)


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def service() -> dict:
    return yaml.safe_load(read("apps/vaultwarden/compose.yml"))["services"]["vaultwarden"]


def rules() -> dict[str, dict]:
    [group] = yaml.safe_load(read("apps/grafana/config/loki-rules/vaultwarden.yml"))["groups"]
    return {r["alert"]: r for r in group["rules"]}


def line_filter(alert: str) -> re.Pattern[str]:
    [pattern] = re.findall(r"\|~ `([^`]*)`", rules()[alert]["expr"])
    return re.compile(pattern)


def test_only_allowlisted_lines_reach_loki_and_the_login_name_is_masked() -> None:
    alloy = read("apps/grafana/config/alloy.alloy")
    source = alloy.split('loki.source.docker "labelled"')[1].split("\n}")[0]
    assert "forward_to = [loki.process.labelled.receiver]" in source and "loki.write" not in source
    process = alloy.split('loki.process "labelled"')[1].split("\n}")[0]
    [selector] = re.findall(r'selector\s+= "\{role=\\"security\\"\} !~ `([^`]*)`"\n\s+action\s+= "drop"', process)
    allowed = re.compile(selector.replace("\\\\", "\\"))
    assert service()["labels"]["com.albandrieu.nabla.logs"] == "security"
    for line in (LOGIN + "alice", ADMIN, HEARTBEAT, FORGED):
        assert allowed.search(line), line
    for line in NEVER_SHIPPED:
        assert not allowed.search(line), line
    [mask] = re.findall(r'expression = "([^"]*)"\n\s+replace\s+= "masked"', process)
    found = re.search(mask, FORGED)
    assert found and FORGED[: found.start(1)] == LOGIN and found.end(1) == len(FORGED)


def test_rules_match_their_own_event_and_a_login_name_cannot_forge_another() -> None:
    login, admin = line_filter("VaultwardenLoginFailureBurst"), line_filter("VaultwardenAdminTokenFailure")
    assert login.search(LOGIN + "masked") and admin.search(ADMIN)
    assert login.search(FORGED) and not admin.search(FORGED)
    for line in (HEARTBEAT, *NEVER_SHIPPED):
        assert not login.search(line) and not admin.search(line), line
    name = service()["container_name"]
    for rule in rules().values():
        assert f'container="{name}"' in rule["expr"]
        assert rule["labels"]["notify"] == "observation"


def test_silence_is_detectable_because_gatus_produces_a_shipped_line() -> None:
    endpoints = yaml.safe_load(read("config/monitoring/gatus-endpoints.yml"))["endpoints"]
    [probe] = [e for e in endpoints if e["name"] == "Vaultwarden"]
    assert probe["url"].endswith(":30032/api/version") and probe["interval"] == "60s"
    assert probe["conditions"] == ["[STATUS] == 200"]
    assert "absent_over_time" in rules()["VaultwardenLogsAbsent"]["expr"]


def test_client_address_comes_from_the_header_the_tunnel_sets() -> None:
    assert service()["environment"]["IP_HEADER"] == "CF-Connecting-IP"
