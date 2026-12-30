"""Offline contract for the Keycloak (Kubara Loki) and workstation (TrueNAS Loki) LogQL alerts."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LOGIN_ERROR = (
    '2026-12-07 20:44:59,620 WARN  [org.keycloak.events] (executor-thread-4) type="LOGIN_ERROR", '
    'realmId="e667", realmName="nabla", clientId="nabla", userId="null", ipAddress="203.0.113.7", '
    'error="invalid_user_credentials", username="alice"'
)
LOGIN_OK = LOGIN_ERROR.replace("LOGIN_ERROR", "LOGIN").replace(', error="invalid_user_credentials"', "")


def keycloak_rules() -> dict[str, dict]:
    [cm] = yaml.safe_load_all((ROOT / "kubernetes/keycloak/loki-rules.yaml").read_text(encoding="utf-8"))
    assert cm["metadata"]["namespace"] == "loki"
    assert cm["metadata"]["labels"] == {"loki_rule": "1"}
    [group] = yaml.safe_load(cm["data"]["keycloak.yaml"])["groups"]
    return {r["alert"]: r for r in group["rules"]}


def line_filters(expr: str) -> list[str]:
    return re.findall(r"\|= `([^`]*)`", expr)


def regexp(expr: str) -> re.Pattern[str]:
    [pattern] = re.findall(r"\| regexp `([^`]*)`", expr)
    return re.compile(pattern)  # LogQL RE2 named groups are Python-compatible here


ADMIN = (
    '2026-12-07 20:44:59,620 INFO  [org.keycloak.events] (executor-thread-4) operationType="CREATE", realmId="m", '
    'realmName="master", clientId="c", userId="u", ipAddress="10.0.0.1", resourceType="USER", resourcePath="users/1"'
)


def matches(expr: str, line: str) -> dict[str, str] | None:
    if not all(f in line for f in line_filters(expr)):
        return None
    found = regexp(expr).search(line)
    return found.groupdict() if found else None


def test_keycloak_rules_extract_realm_ip_and_user_from_login_errors_only() -> None:
    rules = keycloak_rules()
    assert set(rules) == {
        "KeycloakLoginErrorBurstByIp",
        "KeycloakLoginErrorBurstByUser",
        "KeycloakLoginAfterFailureBurstByIp",
        "KeycloakLoginAfterFailureBurstByUser",
        "KeycloakAccountLockout",
        "KeycloakAdminAction",
        "KeycloakLogsAbsent",
    }
    by_ip, by_user = rules["KeycloakLoginErrorBurstByIp"]["expr"], rules["KeycloakLoginErrorBurstByUser"]["expr"]
    assert matches(by_ip, LOGIN_ERROR) == {"realm": "nabla", "ip": "203.0.113.7"}
    assert matches(by_user, LOGIN_ERROR) == {"realm": "nabla", "user": "alice"}
    # A successful login never counts.
    assert matches(by_ip, LOGIN_OK) is None and matches(by_user, LOGIN_OK) is None
    assert "absent_over_time" in rules["KeycloakLogsAbsent"]["expr"]
    for rule in rules.values():
        assert rule["labels"]["severity"] in {"warning", "critical"}


def test_keycloak_success_after_burst_joins_the_same_source() -> None:
    rules = keycloak_rules()
    for name, key, value, threshold in (
        ("KeycloakLoginAfterFailureBurstByIp", "ip", "203.0.113.7", 10),
        ("KeycloakLoginAfterFailureBurstByUser", "user", "alice", 5),
    ):
        expr = rules[name]["expr"]
        success, failures = expr.split(f"and on (realm, {key})")
        assert matches(success, LOGIN_OK) == matches(failures, LOGIN_ERROR) == {"realm": "nabla", key: value}
        assert matches(success, LOGIN_ERROR) is None and matches(failures, LOGIN_OK) is None
        assert expr.rstrip().endswith(f"> {threshold}")
        # Keycloak escapes the quotes of a hostile username: it cannot forge a success or another source.
        hostile = LOGIN_ERROR.replace("alice", r"x\" type=\"LOGIN\", ipAddress=\"192.0.2.9\"")
        assert matches(success, hostile) is None
        assert rules[name]["labels"]["state"] == "INTRUSION_PROBABLE"


def test_keycloak_admin_rule_reads_admin_events_only() -> None:
    expr = keycloak_rules()["KeycloakAdminAction"]["expr"]
    assert matches(expr, ADMIN) == {"operation": "CREATE", "realm": "master", "resource": "USER"}
    assert matches(expr, LOGIN_OK) is None and matches(expr, LOGIN_ERROR) is None


def test_workstation_rules_watch_the_alloy_journal() -> None:
    [group] = yaml.safe_load((ROOT / "apps/grafana/config/loki-rules/workstation.yml").read_text())["groups"]
    rules = {r["alert"]: r for r in group["rules"]}
    assert {"WorkstationAuthFailureBurst", "WorkstationJournalAbsent"} < set(rules)
    burst = rules["WorkstationAuthFailureBurst"]["expr"]
    assert '{job="workstation-journal"}' in burst
    pam = "pam_unix(sudo:auth): authentication failure; logname=alice uid=1000 euid=0 tty=/dev/pts/1"
    assert all(f in pam for f in line_filters(burst))
    assert not all(f in "pam_unix(sudo:session): session opened for user root" for f in line_filters(burst))


def test_grafana_reads_loki_mimir_prometheus_and_the_talos_loki() -> None:
    sources = yaml.safe_load((ROOT / "apps/grafana/config/grafana-datasources.yml").read_text())["datasources"]
    by_uid = {s["uid"]: s for s in sources}
    assert {"mimir", "loki", "tempo", "prometheus", "loki-talos"} <= set(by_uid)
    assert [s["uid"] for s in sources if s.get("isDefault")] == ["mimir"]
    assert by_uid["prometheus"]["url"] == "http://172.17.0.24:9090"
    # LAN NodePort of the Kubara Loki (kubara/nabla-talos values-nabla.yaml), never a WAN hostname.
    assert by_uid["loki-talos"]["url"] == "http://172.17.0.50:31100"
