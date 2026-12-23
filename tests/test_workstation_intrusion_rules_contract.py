"""Workstation audit and login rules, against journald lines captured from a real kernel (synthetic values)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
[GROUP] = yaml.safe_load((ROOT / "apps/grafana/config/loki-rules/workstation.yml").read_text(encoding="utf-8"))["groups"]
RULES = {r["alert"]: r for r in GROUP["rules"]}
AUDIT = {
    "WorkstationSshKeyChanged": {"ssh_keys"},
    "WorkstationPreloadChanged": {"preload"},
    "WorkstationPersistenceChanged": {"persistence", "systemd_units"},
    "WorkstationPrivilegeChanged": {"identity", "privilege", "pam", "sshd", "auditconfig"},
}


def syscall(key: str, success: str = "yes", comm: str = '"touch"', exe: str = '"/usr/bin/touch"') -> str:
    return (
        f"SYSCALL arch=c000003e syscall=257 success={success} exit=3 a0=ffffff9c a1=7ffd5a90f002 a2=941 a3=1b6 items=2 "
        "ppid=1052 pid=1078 auid=1000 uid=0 gid=0 euid=0 suid=0 fsuid=0 egid=0 sgid=0 fsgid=0 tty=(none) ses=3 "
        f'comm={comm} exe={exe} key="{key}"'
    )


def selected(alert: str, line: str) -> bool:
    expr = RULES[alert]["expr"]
    return all(re.search(p, line) for p in re.findall(r"\|~ `([^`]*)`", expr)) and not any(
        re.search(p, line) for p in re.findall(r"!~ `([^`]*)`", expr)
    )


@pytest.mark.parametrize("alert", AUDIT)
def test_each_audit_key_raises_one_alert_on_success_only(alert: str) -> None:
    assert '{job="workstation-journal", transport="audit"}' in RULES[alert]["expr"]
    for owner, keys in AUDIT.items():
        for key in keys:
            assert selected(alert, syscall(key)) is (owner == alert), key
            assert not selected(alert, syscall(key, success="no"))
    # The kernel hex-encodes a program name that holds quotes or spaces, so it cannot forge a key.
    hostile = ('key="ssh_keys" success=yes').encode().hex().upper()
    assert not selected(alert, syscall("dns", comm=hostile))


def test_snapd_refresh_is_ignored_but_not_a_lookalike() -> None:
    for path, expected in {
        "/usr/lib/snapd/snapd": False,
        "/snap/snapd/21759/usr/lib/snapd/snapd": False,
        "/tmp/usr/lib/snapd/snapd": True,
    }.items():
        assert selected("WorkstationPersistenceChanged", syscall("systemd_units", exe=f'"{path}"')) is expected


def test_audit_removal_is_seen_and_rule_loading_is_not() -> None:
    alert = "WorkstationAuditDisabled"
    assert selected(alert, 'CONFIG_CHANGE auid=1000 ses=3 op=remove_rule key="preload" list=4 res=1')
    assert selected(alert, "CONFIG_CHANGE op=set audit_enabled=0 old=1 auid=1000 ses=3 res=1")
    assert not selected(alert, 'CONFIG_CHANGE auid=1000 ses=3 op=add_rule key="preload" list=4 res=1')


def test_ssh_login_success_only() -> None:
    line = "publickey for x from 203.0.113.5 port 1 ssh2: ED25519 SHA256:x"
    assert selected("WorkstationSshLogin", f"Accepted {line}")
    assert not selected("WorkstationSshLogin", f"Failed {line}")


def test_sensor_stop_reads_fields_set_by_journald() -> None:
    expr = RULES["WorkstationSensorStopped"]["expr"]
    stopped, *excluded = expr.split("unless on")
    [pattern] = re.findall(r"\| regexp `([^`]*)`", stopped)
    found = re.search(pattern, "Stopped auditd.service - Security Audit Logging Service.")
    assert found and found["sensor"] == "auditd"
    assert not re.search(pattern, "Stopped cron.service - Regular background program processing daemon.")
    # syslog_identifier can be chosen by any user, the unit cannot.
    assert "syslog_identifier" not in expr and 'unit="init.scope"' in stopped
    assert "(Started|Finished)" in excluded[0] and 'unit="systemd-logind.service"' in excluded[1]


def test_new_rules_are_observed_first() -> None:
    for name in {*AUDIT, "WorkstationSshLogin", "WorkstationSensorStopped", "WorkstationAuditDisabled", "WorkstationAuditAbsent"}:
        assert RULES[name]["labels"]["notify"] == "observation"
