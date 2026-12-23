"""The alert chain observer: TrueNAS loss, transient failures, maintenance and secret handling."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/workstation/observe-alert-chain.py"
UNITS = ROOT / "config/workstation/systemd"
SPEC = importlib.util.spec_from_file_location("observe_alert_chain", SCRIPT)
assert SPEC and SPEC.loader
chain = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(chain)

T0 = 1_800_000_000.0
STEP = 300
LOST = ["ALERTMANAGER_UNREACHABLE", "APPRISE_UNREACHABLE"]
WEBHOOK = chain.SLACK_PREFIX + "T000/B000/" + "x" * 24


def answers(alerts: object = None, apprise: bool = True, silences: object = ()):
    def get(url: str) -> bytes:
        if "/api/v2/silences" in url:
            return json.dumps(silences).encode()
        if "/api/v2/alerts" in url:
            if alerts is None:
                raise OSError
            return alerts if isinstance(alerts, bytes) else json.dumps(alerts).encode()
        if not apprise:
            raise OSError
        return b"OK"

    return get


def test_observation_names_each_broken_link() -> None:
    assert chain.observe(answers([{"labels": {}}])) == []
    assert chain.observe(answers([])) == ["HEARTBEAT_ABSENT"]
    assert chain.observe(answers(b"<html>")) == ["ALERTMANAGER_UNREACHABLE"]
    assert chain.observe(answers([{}], apprise=False)) == ["APPRISE_UNREACHABLE"]
    assert chain.observe(answers(None, apprise=False)) == LOST


def play(steps: list[tuple[float, list[str]]], state: dict | None = None) -> tuple[dict, list[str | None]]:
    state, messages = state or {}, []
    for now, reasons in steps:
        state, message = chain.decide(state, reasons, now)
        if message:
            state["notified_at"] = now
            if not reasons:
                del state["notified_at"]
        messages.append(message)
    return state, messages


def test_truenas_loss_is_notified_within_30_minutes_then_recovery() -> None:
    state, messages = play([(T0 + i * STEP, LOST) for i in range(5)] + [(T0 + 5 * STEP, []), (T0 + 6 * STEP, [])])
    assert messages[0] is None  # transient
    assert messages[1] and messages[1].startswith("VISIBILITE_PERDUE: alert chain, ALERTMANAGER_UNREACHABLE")
    assert messages[2:5] == [None] * 3  # no repetition before the reminder
    assert messages[5] and messages[5].startswith("RETABLIE")
    assert messages[6] is None and "notified_at" not in state
    # Worst case: 10 min LogQL window, 4 min Alertmanager expiry, then two timer periods.
    window = int(re.findall(r"\[(\d+)m\]", (ROOT / "apps/grafana/config/loki-rules/heartbeat.yml").read_text())[0])
    assert window + 4 + chain.FAILURES_BEFORE_NOTICE * STEP / 60 < 30


def test_reminder_after_four_hours_and_no_alert_after_a_resume() -> None:
    _, messages = play([(T0, LOST), (T0 + STEP, LOST), (T0 + STEP + chain.REMINDER, LOST)])
    assert messages[1] and messages[2]
    _, messages = play([(T0, LOST), (T0 + 8 * 3600, LOST), (T0 + 8 * 3600 + STEP, [])])
    assert messages == [None, None, None]  # one failure before sleep, one after: not an outage


def silenced(state: str, ends: float, name: str = "s1") -> dict:
    return {"id": name, "status": {"state": state}, "endsAt": chain.utc(ends, "%Y-%m-%dT%H:%M:%S.000Z"), "createdBy": "observe-alert-chain"}


def test_a_silence_nobody_declared_is_reported() -> None:
    def reasons(silences: object, known: list[str] | None = None) -> list[str]:
        return chain.observe(answers([{}], silences=silences), known, T0)

    assert reasons([]) == []
    for state, ends in (("active", T0 + 60), ("pending", T0 + 9999), ("expired", T0 - 2 * STEP)):
        # createdBy is free text: only the recorded id proves the origin.
        assert reasons([silenced(state, ends)]) == [chain.UNDECLARED]
        assert reasons([silenced(state, ends)], ["s1"]) == []
    assert reasons([silenced("expired", T0 - 86400)]) == []
    assert reasons([{"id": "s1"}]) == ["ALERTMANAGER_UNREACHABLE"]  # unreadable is not "none"
    assert chain.EXPIRED_WINDOW > chain.FAILURES_BEFORE_NOTICE * STEP


def test_a_silence_is_notified_during_a_maintenance_and_hides_no_later_outage() -> None:
    mute = [chain.UNDECLARED]
    _, messages = play([(T0, mute), (T0 + STEP, mute)], {"maintenance_until": T0 + 7200, "last_run": T0})
    assert messages[0] is None and messages[1] and chain.UNDECLARED in messages[1]
    state = {"last_run": T0, "notified_at": T0, "notified_reasons": mute, "failures": 2, "lost_since": T0}
    _, messages = play([(T0 + STEP, LOST), (T0 + 2 * STEP, LOST)], state)
    assert messages[0] is None and messages[1] and LOST[0] in messages[1]


def test_accepted_silence_is_recorded(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["x", "accept-silence", "abc"])
    assert chain.main() == 0
    assert chain.load_state()["known_silences"] == ["abc"]


def test_bounded_maintenance_defers_then_resumes_alone() -> None:
    until = T0 + 3 * STEP
    _, messages = play([(T0 + i * STEP, LOST) for i in range(5)], {"maintenance_until": until, "last_run": T0})
    assert messages[:3] == [None] * 3 and messages[3] and messages[3].endswith(chain.SHEET)
    assert messages[4] is None


def test_undelivered_notice_is_retried(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr(chain, "observe", lambda **_: LOST)
    monkeypatch.setattr(chain, "desktop", lambda message: None)
    sent: list[str] = []
    monkeypatch.setattr(chain, "send", lambda message: bool(sent.append(message)) or len(sent) > 1)
    assert [chain.run(T0 + i * STEP) for i in range(4)] == [0, 1, 0, 0]
    assert len(sent) == 2


def test_webhook_stays_private(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = chain.config_file()
    path.parent.mkdir()
    calls: list[tuple[list[str], str]] = []

    def curl(command, **kwargs):
        calls.append((command, kwargs["input"]))
        return SimpleNamespace(returncode=6 if len(calls) == 1 else 0)  # LAN resolver down, DoH works

    monkeypatch.setattr(chain.subprocess, "run", curl)
    path.write_text(f"{chain.SECRET_KEY}={WEBHOOK}\n")
    path.chmod(0o644)
    assert chain.send("x") is False and calls == []
    path.chmod(0o600)
    assert chain.send('a "quoted" text') is True
    assert "--doh-url" not in calls[0][0] and "--doh-url" in calls[1][0]
    assert all(WEBHOOK not in " ".join(command) and WEBHOOK in config for command, config in calls)
    path.write_text(f'{chain.SECRET_KEY}={WEBHOOK}"evil\n')
    assert chain.send("x") is False
    path.write_text(f"{chain.SECRET_KEY}=https://example.com/hook\n")
    assert chain.send("x") is False
    output = capsys.readouterr()
    assert WEBHOOK not in output.out + output.err


@pytest.mark.parametrize("hours", ["25", "-1", "nan"])
def test_maintenance_is_bounded(monkeypatch, tmp_path, hours) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["x", "maintenance", f"--hours={hours}"])
    with pytest.raises(SystemExit):
        chain.main()
    assert not chain.state_file().exists()


def test_maintenance_silences_planned_work_only_and_ends_the_previous_silence(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    calls = []

    def call(request) -> bytes:
        calls.append((request.get_method(), request.full_url, request.data))
        return b'{"silenceID": "new"}'

    monkeypatch.setattr(chain.silence, "__defaults__", (call,))
    chain.save_state({"silence_id": "old/1"})
    assert chain.maintenance(T0, 2) == 0
    assert chain.load_state() == {"silence_id": "new", "maintenance_until": T0 + 7200, "known_silences": ["new"]}
    (method, url, data), (deleted, old_url, _) = calls
    assert (method, deleted) == ("POST", "DELETE")
    assert url.endswith("/api/v2/silences") and old_url.endswith("/api/v2/silence/old%2F1")
    body = json.loads(data)
    assert (body["startsAt"], body["endsAt"]) == ("2027-01-15T08:00:00Z", "2027-01-15T10:00:00Z")
    asset, names = body["matchers"]
    assert (asset["name"], asset["value"]) == ("asset", "workstation")
    silenced = set(names["value"].split("|"))
    [group] = yaml.safe_load((ROOT / "apps/grafana/config/loki-rules/workstation.yml").read_text())["groups"]
    assert silenced < {r["alert"] for r in group["rules"]}
    assert not silenced & {"WorkstationSshLogin", "WorkstationPreloadChanged", "WorkstationAuditAbsent", "WorkstationJournalAbsent"}

    calls.clear()
    assert chain.maintenance(T0, 0) == 0
    assert [c[0] for c in calls] == ["DELETE"] and chain.load_state()["silence_id"] is None

    def down(request) -> bytes:
        raise OSError

    monkeypatch.setattr(chain.silence, "__defaults__", (down,))
    assert chain.maintenance(T0, 1) == 1
    assert chain.load_state()["maintenance_until"] == T0 + 3600 and "ERROR" in capsys.readouterr().err


def test_heartbeat_rule_and_units_match_the_observer() -> None:
    [group] = yaml.safe_load((ROOT / "apps/grafana/config/loki-rules/heartbeat.yml").read_text())["groups"]
    [rule] = group["rules"]
    assert rule["alert"] in SCRIPT.read_text(encoding="utf-8") and "for" not in rule
    assert '{job="workstation-journal"}' in rule["expr"]
    assert f"OnUnitActiveSec={STEP // 60}min" in (UNITS / "nabla-alert-chain.timer").read_text()
    assert "observe-alert-chain.py run" in (UNITS / "nabla-alert-chain.service").read_text()
    assert SCRIPT.stat().st_mode & 0o100
