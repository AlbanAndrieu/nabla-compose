#!/usr/bin/env python3
"""Watch the TrueNAS alert chain from the workstation and report its loss to Slack.

Loki, Alertmanager and Apprise all run on TrueNAS, and so does the Talos control plane: none of them
can announce its own death. This observer runs from a systemd user timer every 5 minutes, reads the
AlertChainHeartbeat alert, the silences and Apprise /status, and writes to Slack directly, without TrueNAS.
It sends closed reason codes only, never an alert, a log line or an account name.

  observe-alert-chain.py check                 read-only, sends nothing (exit 1 when the chain is lost)
  observe-alert-chain.py run                   timer entry point: remembers failures, notifies
  observe-alert-chain.py maintenance --hours 2 defer notifications for at most 24 h (0 ends it), and
                                               silence the workstation alerts that planned work triggers
  observe-alert-chain.py accept-silence ID     stop reporting a silence that you created yourself

Procedure: docs/runbooks/intrusion-alerts.md#alertchainheartbeat
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

ALERTMANAGER = os.environ.get("NABLA_ALERTMANAGER_URL", "http://172.17.0.24:9093")
APPRISE = os.environ.get("NABLA_APPRISE_URL", "http://172.17.0.24:38080")
SHEET = "https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/runbooks/intrusion-alerts.md#alertchainheartbeat"
SECRET_KEY = "NABLA_ALERT_CHAIN_SLACK_WEBHOOK_URL"
SLACK_PREFIX = "https://hooks.slack.com/services/"

FAILURES_BEFORE_NOTICE = 2  # one slow answer, or the first run after a resume, is not an outage
STALE_RUN = 15 * 60  # the workstation slept: older failures prove nothing
REMINDER = 4 * 3600
MAX_MAINTENANCE_HOURS = 24
# Alertmanager does not authenticate the LAN: anyone there can mute Slack. An expired silence stays
# reportable long enough for two runs, so a short one, or one deleted afterwards, is still seen.
UNDECLARED = "SILENCE_UNDECLARED"
EXPIRED_WINDOW = 15 * 60
MAX_KNOWN_SILENCES = 50
# Never silenced: an SSH login, ld.so.preload, or audit events that stop arriving. A silence only mutes
# Slack: Alertmanager lists it, it expires alone, and Mimir keeps the state of the alert.
PLANNED_WORK = (
    "WorkstationAuditDisabled",
    "WorkstationPersistenceChanged",
    "WorkstationPrivilegeChanged",
    "WorkstationSensorStopped",
    "WorkstationSshKeyChanged",
)


def config_file() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nabla/alert-chain.env"


def state_file() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nabla/alert-chain.json"


def fetch(url: str | urllib.request.Request) -> bytes:
    # LAN addresses only: never through a proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=10) as response:
        return response.read(1_000_000)


def undeclared(silences: list[dict], known: list[str], now: float) -> bool:
    """A silence, active, planned or just ended, that neither `maintenance` nor `accept-silence` recorded."""
    return any(
        s["id"] not in known
        and (s["status"]["state"] != "expired" or datetime.fromisoformat(s["endsAt"]).timestamp() > now - EXPIRED_WINDOW)
        for s in silences
    )


def observe(get: Callable[[str], bytes] = fetch, known: list[str] | None = None, now: float | None = None) -> list[str]:
    """Closed reason codes; an empty list means that every link answered."""
    reasons = []
    query = urllib.parse.urlencode({"active": "true", "filter": 'alertname="AlertChainHeartbeat"'})
    try:
        if not json.loads(get(f"{ALERTMANAGER}/api/v2/alerts?{query}")):
            reasons.append("HEARTBEAT_ABSENT")
        if undeclared(json.loads(get(f"{ALERTMANAGER}/api/v2/silences")), known or [], now or time.time()):
            reasons.append(UNDECLARED)
    except (OSError, ValueError, KeyError, TypeError):
        reasons.append("ALERTMANAGER_UNREACHABLE")
    try:
        get(f"{APPRISE}/status")
    except (OSError, ValueError):
        reasons.append("APPRISE_UNREACHABLE")
    return reasons


def load_state() -> dict:
    try:
        state = json.loads(state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def save_state(state: dict) -> None:
    path = state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state), encoding="utf-8")
    temporary.replace(path)


def decide(state: dict, reasons: list[str], now: float) -> tuple[dict, str | None]:
    """Next state and the message to send, if any. `notified_at` is set by the caller once delivered."""
    state = dict(state)
    if now - state.get("last_run", 0) > STALE_RUN and not state.get("notified_at"):
        state.pop("failures", None)
        state.pop("lost_since", None)
    state["last_run"] = now
    if state.get("maintenance_until", 0) <= now:
        state.pop("maintenance_until", None)

    if not reasons:
        lost_since, notified = state.pop("lost_since", None), state.get("notified_at")
        for key in ("failures", "seen", "notified_reasons"):
            state.pop(key, None)
        if notified:
            return state, f"RETABLIE: alert chain, lost since {utc(lost_since or notified)}. {SHEET}"
        return state, None

    state["failures"] = state.get("failures", 0) + 1
    state["seen"] = {reason: state.get("seen", {}).get(reason, 0) + 1 for reason in reasons}
    state.setdefault("lost_since", now)
    # Planned work explains a broken link, never a silence that nobody declared.
    if state["failures"] < FAILURES_BEFORE_NOTICE or ("maintenance_until" in state and UNDECLARED not in reasons):
        return state, None
    # Within the reminder period, only a reason that was not notified yet, and that lasts, is worth a message.
    told = state.get("notified_reasons", reasons)
    new = any(n >= FAILURES_BEFORE_NOTICE and reason not in told for reason, n in state["seen"].items())
    if state.get("notified_at") and now - state["notified_at"] < REMINDER and not new:
        return state, None
    return state, f"VISIBILITE_PERDUE: alert chain, {', '.join(reasons)} since {utc(state['lost_since'])}. {SHEET}"


def utc(timestamp: float, layout: str = "%Y-%m-%dT%H:%MZ") -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime(layout)


def webhook() -> str:
    path = config_file()
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise PermissionError(f"{path} must be mode 0600")
    for line in path.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        value = value.strip().strip("\"'")
        # The value is written into a curl config: refuse anything that could close the quoted string.
        if key.strip() == SECRET_KEY and value.startswith(SLACK_PREFIX) and value.replace("/", "").replace(":", "").replace(".", "").isalnum():
            return value
    raise ValueError(f"{SECRET_KEY} is missing or is not a Slack webhook in {path}")


def send(message: str) -> bool:
    """Slack without TrueNAS: the second attempt resolves over HTTPS, as the LAN resolver may be down too."""
    try:
        url = webhook()
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return False
    # The webhook goes through stdin: never on the command line, never in an error message.
    config = f'url = "{url}"\nheader = "Content-Type: application/json"\ndata = {json.dumps(json.dumps({"text": message}))}\n'
    for extra in ([], ["--doh-url", "https://1.1.1.1/dns-query"]):
        command = ["curl", "--silent", "--fail", "--max-time", "15", "--output", os.devnull, *extra, "--config", "-"]
        if subprocess.run(command, input=config, text=True, stderr=subprocess.DEVNULL, check=False).returncode == 0:
            return True
    print("ERROR: Slack did not accept the notification; retried at the next run", file=sys.stderr)
    return False


def desktop(message: str) -> None:
    try:
        subprocess.run(["notify-send", "--urgency=critical", "Nabla", message], stderr=subprocess.DEVNULL, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass  # no desktop session: Slack stays the channel of record


def silence(previous: str | None, now: float, until: float, call: Callable = fetch) -> str | None:
    """Replace the maintenance silence in Alertmanager; returns the new id, None once ended."""
    created = None
    if until > now:
        body = {
            "matchers": [
                {"name": "asset", "value": "workstation", "isRegex": False, "isEqual": True},
                {"name": "alertname", "value": "|".join(PLANNED_WORK), "isRegex": True, "isEqual": True},
            ],
            "startsAt": utc(now, "%Y-%m-%dT%H:%M:%SZ"),
            "endsAt": utc(until, "%Y-%m-%dT%H:%M:%SZ"),
            "createdBy": "observe-alert-chain",
            "comment": "Declared workstation maintenance",
        }
        request = urllib.request.Request(
            f"{ALERTMANAGER}/api/v2/silences", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        created = str(json.loads(call(request))["silenceID"])
    if previous:
        try:
            call(urllib.request.Request(f"{ALERTMANAGER}/api/v2/silence/{urllib.parse.quote(previous, safe='')}", method="DELETE"))
        except urllib.error.HTTPError as error:
            if error.code not in {404, 500}:  # already expired or forgotten
                raise
    return created


def remember(state: dict, silence_id: str) -> None:
    state["known_silences"] = [*state.get("known_silences", []), silence_id][-MAX_KNOWN_SILENCES:]


def maintenance(now: float, hours: float) -> int:
    until = now + hours * 3600
    state = load_state() | {"maintenance_until": until}
    save_state(state)
    print(f"maintenance_until={utc(until)}")
    try:
        state["silence_id"] = silence(state.get("silence_id"), now, until)
        if state["silence_id"]:
            remember(state, state["silence_id"])
    except (OSError, ValueError, KeyError, TypeError):
        print("ERROR: Alertmanager did not change its silence: workstation alerts are handled as before", file=sys.stderr)
        return 1
    save_state(state)
    return 0


def run(now: float) -> int:
    state = load_state()
    reasons = observe(known=state.get("known_silences"), now=now)
    state, message = decide(state, reasons, now)
    delivered = True
    if message:
        desktop(message)
        delivered = send(message)
        if delivered and reasons:
            state["notified_at"], state["notified_reasons"] = now, reasons
        elif delivered:
            state.pop("notified_at", None)
    save_state(state)
    print("alert_chain=" + (",".join(reasons) or "OK"))
    return 0 if delivered else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("run")
    commands.add_parser("maintenance").add_argument("--hours", type=float, required=True)
    commands.add_parser("accept-silence").add_argument("id")
    options = parser.parse_args()
    if options.command == "accept-silence":
        state = load_state()
        remember(state, options.id)
        save_state(state)
        return 0
    if options.command == "check":
        reasons = observe(known=load_state().get("known_silences"))
        print("alert_chain=" + (",".join(reasons) or "OK"))
        return 1 if reasons else 0
    if options.command == "maintenance":
        if not 0 <= options.hours <= MAX_MAINTENANCE_HOURS:
            parser.error(f"--hours must be between 0 and {MAX_MAINTENANCE_HOURS}")
        return maintenance(time.time(), options.hours)
    return run(time.time())


if __name__ == "__main__":
    sys.exit(main())
