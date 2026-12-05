# Keycloak realm `nabla` brokers Entra ID (fastapi-sample ADR 0001): Entra is an
# upstream OIDC IdP, Keycloak stays the only issuer fastapi-sample trusts.
# Single-tenant, sign-in only (openid profile email by dynamic consent): no
# Graph API permission. The client secret is NOT managed here, so it never
# lands in the HCP state: scripts/entra/mint-keycloak-broker-secret.py creates
# it with the operator's az session and stores it straight in Vaultwarden.
locals {
  keycloak_broker = var.enable_keycloak_broker ? toset(["0"]) : toset([])
}

resource "azuread_application_registration" "keycloak_broker" {
  for_each         = local.keycloak_broker
  display_name     = "${var.name_prefix}-keycloak-broker"
  description      = "Keycloak realm nabla identity brokering (OIDC sign-in only)"
  sign_in_audience = "AzureADMyOrg"
  depends_on       = [terraform_data.personal_tenant_guard]
}

resource "azuread_application_redirect_uris" "keycloak_broker" {
  for_each       = local.keycloak_broker
  application_id = azuread_application_registration.keycloak_broker[each.key].id
  type           = "Web"
  redirect_uris  = [var.keycloak_broker_redirect_uri]
}

# Enterprise app so tenant users can sign in. shortcut: any user of this
# personal tenant may sign in (no app role assignment, which would need a
# Graph permission the CI apply identity does not hold); upgrade with
# app_role_assignment_required once the tenant holds more than test users.
resource "azuread_service_principal" "keycloak_broker" {
  for_each   = local.keycloak_broker
  client_id  = azuread_application_registration.keycloak_broker[each.key].client_id
  depends_on = [terraform_data.personal_tenant_guard]
}

output "keycloak_broker_client_id" {
  description = "Public client ID for the Keycloak Entra identity provider (not a secret)."
  value       = [for app in azuread_application_registration.keycloak_broker : app.client_id]
}
