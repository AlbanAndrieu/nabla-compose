"""Offline Sentinel pilot guardrails: no Azure account, billing or network calls."""

from __future__ import annotations

from pathlib import Path
import re

TF = Path(__file__).resolve().parents[1] / "terraform/sentinel"


def _source() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(TF.glob("*.tofu")))


def test_workspace_ingestion_is_capped_and_retention_short() -> None:
    src = _source()
    assert re.search(r"daily_quota_gb\s+=\s+var\.daily_quota_gb", src)
    assert re.search(r"default\s+=\s+1\n", src)
    assert "var.daily_quota_gb <= 5" in src  # never -1 (unlimited)
    assert re.search(r"retention_in_days\s+=\s+30\b", src)


def test_no_paid_switch_or_spending_limit_change() -> None:
    src = _source()
    for forbidden in (
        "azurerm_security_center_subscription_pricing",
        "azurerm_subscription",
        "azurerm_role_assignment",
        "azurerm_virtual_machine",
        "azurerm_linux_virtual_machine",
        "spending_limit",
    ):
        assert forbidden not in src, forbidden


def test_tenant_subscription_and_backend_are_pinned() -> None:
    src = _source()
    assert 'backend "remote" {}' in src
    assert "use_oidc        = false" in src  # workstation only, never CI
    assert 'resource_provider_registrations = "none"' in src
    assert src.count('== "441414ec-960f-4d6a-a00c-d0d14955a7f1"') == 1
    assert src.count('== "6391d770-8956-47ab-8696-18ad1d52ecc5"') == 1


def test_entra_export_is_switchable_and_email_is_not_committed() -> None:
    src = _source()
    # Azure refuses any Entra diagnostic setting without a P1/P2 license (05/12).
    assert re.search(r'variable "entra_log_export" \{[^}]*default\s+=\s+(true|false)', src, re.S)
    assert "count                      = var.entra_log_export ? 1 : 0" in src
    assert re.search(r'variable "budget_contact_email" \{[^}]*sensitive\s+=\s+true', src, re.S)
    assert "default" not in re.search(r'variable "budget_contact_email" \{.*?\n\}', src, re.S).group(0)
    # The only "@" allowed is the address-format validation regex.
    assert all("regex(" in line for line in src.splitlines() if "@" in line)


def test_keycloak_rules_cover_the_broker_and_alert_on_any_hit() -> None:
    src = (TF / "keycloak-rules.tofu").read_text(encoding="utf-8")
    ids = re.findall(r"^    (kc\d\d-[a-z0-9-]+) = \{", src, re.M)
    assert ids == sorted(ids) and len(ids) == 6
    # Every query is scoped to the broker app (or its audit target) and stays
    # valid before its table holds a first row.
    assert src.count("        union isfuzzy=true") == 6
    assert src.count('AppId == "${local.kc_app}"') == 5
    assert 'trigger_threshold          = 0' in src and "enabled                    = true" in src
    variables = (TF / "variables.tofu").read_text(encoding="utf-8")
    assert '"61aa33b4-811d-45b4-854f-ff34e80f68a3"' in variables
    assert re.search(r'variable "keycloak_allowed_countries" \{[^}]*\["FR"\]', variables, re.S)
