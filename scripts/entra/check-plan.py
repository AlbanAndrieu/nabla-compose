#!/usr/bin/env python3
"""Fail closed on dangerous plan changes; never print plan/state contents."""
import json
from pathlib import Path
import sys

ALLOWED = {
    "terraform_data.personal_tenant_guard",
    'azuread_application_registration.workload["reader"]',
    'azuread_application_registration.workload["denied"]',
    'azuread_service_principal.workload["reader"]',
    'azuread_service_principal.workload["denied"]',
    'azuread_application_registration.keycloak_broker["0"]',
    'azuread_application_redirect_uris.keycloak_broker["0"]',
    'azuread_service_principal.keycloak_broker["0"]',
}
KEYCLOAK_BROKER_APP = "nabla-iam-keycloak-broker"
KEYCLOAK_BROKER_REDIRECTS = ["https://keycloak.albandrieu.com/realms/nabla/broker/entra/endpoint"]


def _check_after(address, kind, after):
    """Content rules for an allowed create; returns the violations."""
    errors = []
    if kind == "azuread_application_registration":
        name = after.get("display_name", "")
        if ".keycloak_broker[" in address:
            if name != KEYCLOAK_BROKER_APP or after.get("sign_in_audience") != "AzureADMyOrg":
                errors.append("Keycloak broker app must be the single-tenant " + KEYCLOAK_BROKER_APP)
        elif not isinstance(name, str) or not name.startswith("nabla-iam-workload-"):
            errors.append("Application outside disposable namespace")
        if after.get("required_resource_access") not in (None, []):
            errors.append("Graph API permission grant blocked")
    if kind == "azuread_application_redirect_uris":
        if after.get("type") != "Web" or sorted(after.get("redirect_uris") or []) != KEYCLOAK_BROKER_REDIRECTS:
            errors.append("Keycloak broker redirect URI outside the realm nabla endpoint")
    if address.endswith('workload["denied"]') and kind == "azuread_service_principal":
        if after.get("account_enabled") is not False:
            errors.append("Disabled test principal must remain disabled")
    return errors


def evaluate(plan):
    errors = []
    count = 0
    for item in plan.get("resource_changes", []):
        address = item.get("address", "")
        change = item.get("change", {})
        actions = change.get("actions", [])
        if address == "data.azuread_client_config.current" and actions in (["read"], ["no-op"]):
            continue
        if actions == ["no-op"]:
            continue
        if actions != ["create"]:
            errors.append("Non-create operation blocked: " + address)
            continue
        if address not in ALLOWED:
            errors.append("Resource outside allowlist: " + address)
            continue
        errors.extend(_check_after(address, item.get("type"), change.get("after") or {}))
        count += 1
    return count, errors


def main():
    if len(sys.argv) != 2:
        return 2
    try:
        plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        if not isinstance(plan, dict) or not isinstance(plan.get("resource_changes"), list):
            raise ValueError("Invalid plan schema")
    except (OSError, ValueError):
        print("ENTRA_PLAN_DENIED: invalid private JSON", file=sys.stderr)
        return 2
    count, errors = evaluate(plan)
    if errors:
        print("ENTRA_PLAN_DENIED: " + "; ".join(errors), file=sys.stderr)
        return 2
    print("ENTRA_PLAN_OK: " + str(count) + " creates; no updates/deletes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
