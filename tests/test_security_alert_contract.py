"""Offline contract of every security alert: state, asset, rule name and response sheet.

Spec: openspec/changes/define-intrusion-alerting (tasks 2.1, 2.4, 2.6, 2.7).
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = "docs/runbooks/intrusion-alerts.md"
AUTOMATIC_STATES = {"TENTATIVE", "INTRUSION_PROBABLE", "VISIBILITE_PERDUE"}
CONFIGMAPS = ("kubernetes/keycloak/loki-rules.yaml", "kubernetes/platform-tools/falco-loki-rules.yaml")


def read(path: str | Path) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def alerts(text: str) -> list[dict]:
    return [r for g in yaml.safe_load(text)["groups"] for r in g["rules"] if "alert" in r]


def security_rules() -> dict[str, dict]:
    """All Loki rules, the CrowdSec file, and any Prometheus rule that declares scope: security."""
    found = [r for f in sorted((ROOT / "apps/grafana/config/loki-rules").glob("*.yml")) for r in alerts(read(f))]
    for path in CONFIGMAPS:
        config = yaml.safe_load(read(path))
        assert config["metadata"] == {"name": config["metadata"]["name"], "namespace": "loki", "labels": {"loki_rule": "1"}}
        found += [r for text in config["data"].values() for r in alerts(text)]
    for f in sorted((ROOT / "apps/prometheus/rules").glob("*.rules.yml")):
        found += [r for r in alerts(read(f)) if f.name == "crowdsec.rules.yml" or r["labels"].get("scope") == "security"]
    names = [r["alert"] for r in found]
    assert len(names) == len(set(names)), "the response sheet anchor needs unique alert names"
    return dict(zip(names, found, strict=True))


def sheets() -> set[str]:
    return set(re.findall(r"^### (\w+)$", read(RUNBOOK), re.M))


def violations(rule: dict, known: set[str]) -> list[str]:
    labels, problems = rule["labels"], []
    if labels.get("notify") == "heartbeat":  # proof of life, not an alert: no state to report
        expected = {"notify": "heartbeat", "asset": "alert-chain", "severity": "none", "scope": "heartbeat"}
        return [] if labels == expected and rule["alert"] in known else ["heartbeat"]
    if labels.get("state") not in AUTOMATIC_STATES:
        problems.append("state")
    if not labels.get("asset") or "$labels.user" in labels["asset"]:
        problems.append("asset")
    if labels.get("severity") not in {"warning", "critical"}:
        problems.append("severity")
    if labels.get("notify", "observation") != "observation":
        problems.append("notify")
    if rule["alert"] not in known:
        problems.append("sheet")
    if (labels.get("scope") == "observability") != (labels.get("state") == "VISIBILITE_PERDUE"):
        problems.append("blindness is a state of its own")
    return problems


def test_every_security_rule_honours_the_contract() -> None:
    rules = security_rules()
    assert len(rules) >= 17
    assert {n: v for n, r in rules.items() if (v := violations(r, sheets()))} == {}
    assert sheets() == set(rules), "a sheet without a rule is stale"


def test_coverage_matrix_names_exactly_the_existing_rules() -> None:
    matrix = read("docs/security/intrusion-coverage.md").split("## 2. ")[1].split("## 3. ")[0]
    # CamelCase names in code spans of the matrix; a removed rule must not keep a technique marked RÈGLE.
    assert set(re.findall(r"`((?:[A-Z][a-z]+){2,}\w*)`", matrix)) == set(security_rules())


@pytest.mark.parametrize(
    ("label", "value", "problem"),
    [
        ("state", None, "state"),
        ("state", "INTRUSION_CONFIRMEE", "state"),  # human decision only
        ("asset", None, "asset"),
        ("asset", "{{ $labels.user }}", "asset"),
        ("notify", "slack", "notify"),
    ],
)
def test_contract_rejects_an_incomplete_rule(label: str, value: str | None, problem: str) -> None:
    rule = copy.deepcopy(security_rules()["KeycloakLoginErrorBurstByIp"])
    rule["labels"].pop(label, None)
    if value:
        rule["labels"][label] = value
    assert problem in violations(rule, sheets())
    assert "sheet" in violations(rule, set())


def test_observed_rules_stay_silent_and_the_message_links_the_sheet() -> None:
    config = yaml.safe_load(read("apps/prometheus/alertmanager.yml"))
    [route] = config["route"]["routes"]
    assert route == {"receiver": "observation", "matchers": ['notify =~ "observation|heartbeat"']}
    receivers = {r["name"]: r for r in config["receivers"]}
    assert receivers["observation"] == {"name": "observation"}
    body = receivers["apprise"]["webhook_configs"][0]["payload"]["body"]
    for part in (".CommonLabels.state", "StartsAt", f"{RUNBOOK}#%s", ".CommonLabels.alertname | toLower"):
        assert part in body


def test_keycloak_logs_the_successes_the_rules_need() -> None:
    [container] = yaml.safe_load(read("kubernetes/keycloak/deployment.yaml"))["spec"]["template"]["spec"]["containers"]
    env = {e["name"]: e.get("value") for e in container["env"]}
    assert env["KC_SPI_EVENTS_LISTENER__JBOSS_LOGGING__SUCCESS_LEVEL"] == "info"


def test_falco_rule_selects_serious_events_and_has_a_heartbeat() -> None:
    values = yaml.safe_load(read("kubernetes/platform-tools/falco-values.yaml"))
    assert values["falco"]["json_output"] is True
    assert values["metrics"]["outputRule"] is True and values["metrics"]["interval"] == "15m"
    rules = security_rules()
    expr = rules["FalcoRuntimeAlert"]["expr"]
    [priorities] = re.findall(r'priority=~"([^"]*)"', expr)
    [exception] = re.findall(r'or rule="([^"]*)"', expr)

    def selected(priority: str, rule: str) -> bool:
        line = json.dumps({"priority": priority, "rule": rule}, separators=(",", ":"))
        assert '"priority":"' in line and '|= `"priority":"`' in expr
        return bool(re.fullmatch(priorities, priority)) or rule == exception

    assert selected("Critical", "Drop and execute new binary in container")
    assert selected("Notice", "Terminal shell in container")
    assert not selected("Notice", "Contact K8S API Server From Container")
    assert not selected("Informational", "Falco internal: metrics snapshot")
    assert "`Falco internal: metrics snapshot`" in rules["FalcoHeartbeatAbsent"]["expr"]
