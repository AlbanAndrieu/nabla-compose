"""Static security contracts; runtime signature and decoder acceptance are separate gates."""

from pathlib import Path
import re
import xml.etree.ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_trusted_proxy_and_monitoring_sources_match() -> None:
    keycloak = ROOT / "kubernetes/keycloak"
    deployment = yaml.safe_load((keycloak / "deployment.yaml").read_text())
    env = {item["name"]: item.get("value") for item in deployment["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert env["KC_PROXY_TRUSTED_ADDRESSES"] == "172.17.0.24/32"
    policies = list(yaml.safe_load_all((keycloak / "networkpolicy.yaml").read_text()))
    ingress = next(policy for policy in policies if policy["metadata"]["name"] == "keycloak-ingress")["spec"]["ingress"]
    assert ingress[0]["from"] == [{"ipBlock": {"cidr": env["KC_PROXY_TRUSTED_ADDRESSES"]}}]
    realm = yaml.safe_load((keycloak / "config-cli/realms/nabla.yaml").read_text())
    assert realm["eventsListeners"] == ["jboss-logging"]
    assert realm["adminEventsDetailsEnabled"] is False
    assert realm["eventsExpiration"] == 604800


def test_passive_rule_and_wazuh_integration_share_signature() -> None:
    rule = (ROOT / "apps/suricata/keycloak-direct.rules").read_text().splitlines()[-1]
    service = yaml.safe_load((ROOT / "kubernetes/keycloak/service.yaml").read_text())
    ports = ",".join(str(item["nodePort"]) for item in service["spec"]["ports"])
    assert f"alert tcp !172.17.0.24 any -> 172.17.0.50 [{ports}]" in rule
    assert "sid:9901310;" in rule and "threshold:" in rule
    config = ROOT / "apps/wazuh/config/keycloak"
    rules = ET.parse(config / "nabla-keycloak-rules.xml").getroot()  # noqa: S314 (tracked local fixture)
    assert rules.find("rule/field[@name='alert.signature_id']").text == "^9901310$"
    assert rules.find("active-response") is None
    localfile = ET.parse(config / "suricata-localfile.xml").getroot()  # noqa: S314 (tracked local fixture)
    assert localfile.findtext("log_format") == "json"
    overlay = yaml.safe_load((ROOT / "apps/wazuh/compose.keycloak-security.yml").read_text())
    mount = overlay["services"]["wazuh.manager"]["volumes"][0]
    assert mount["read_only"] is True and mount["bind"]["create_host_path"] is False
    assert localfile.findtext("location") == mount["target"] + "/eve.json"


def test_keycloak_decoder_fixture_and_tentative_admin_action() -> None:
    decoder = ET.parse(ROOT / "apps/wazuh/config/keycloak/nabla-keycloak-decoders.xml").getroot()  # noqa: S314 (tracked local fixture)
    prematch, extraction = decoder.findtext("prematch"), decoder.findtext("regex")
    line = '[org.keycloak.events] type="LOGIN_ERROR", realmName="nabla", error="invalid_user_credentials"'
    assert re.search(prematch, line)
    assert re.search(extraction, line).groups() == ("type", "LOGIN_ERROR")
    assert re.search(prematch, 'unrelated service type="LOGIN_ERROR"') is None
    raw = yaml.safe_load((ROOT / "kubernetes/keycloak/loki-rules.yaml").read_text())
    rules = yaml.safe_load(raw["data"]["keycloak.yaml"])["groups"][0]["rules"]
    by_alert = {entry["alert"]: entry for entry in rules}
    assert by_alert["KeycloakAdminAction"]["labels"]["state"] == "TENTATIVE"
    assert by_alert["KeycloakAccountLockout"]["labels"]["state"] == "TENTATIVE"
