# Sentinel analytics rules for the Keycloak realm nabla, as Entra sees it: the
# broker app nabla-iam-keycloak-broker (IdP "Microsoft" of the realm). The
# Keycloak events themselves (LOGIN_ERROR, admin events) stay on Talos until a
# log shipper sends them here; these rules cover the Entra side only.
#
# `union isfuzzy=true` keeps a rule valid while its table has not received a
# first row yet (Sentinel validates the query at creation).

locals {
  kc_app       = var.keycloak_broker_app_id
  kc_allowed   = jsonencode(var.keycloak_allowed_user_object_ids)
  kc_countries = jsonencode(var.keycloak_allowed_countries)

  keycloak_rules = {
    kc01-broker-brute-force = {
      display_name = "Keycloak broker: repeated Entra sign-in failures"
      description  = "Five or more failed Entra sign-ins to the Keycloak broker app by one account or IP within 10 minutes."
      severity     = "Medium"
      frequency    = "PT10M"
      period       = "PT10M"
      tactics      = ["CredentialAccess"]
      techniques   = ["T1110"]
      query        = <<-KQL
        union isfuzzy=true SigninLogs
        | where AppId == "${local.kc_app}" and ResultType != "0"
        | summarize Failures = count(), Codes = make_set(ResultType, 10) by UserPrincipalName, IPAddress
        | where Failures >= 5
      KQL
    }

    kc02-broker-unknown-user-success = {
      display_name = "Keycloak broker: successful sign-in by a non-allowed account"
      description  = "A tenant account other than the owner's signed in to the Keycloak broker app."
      severity     = "High"
      frequency    = "PT15M"
      period       = "PT15M"
      tactics      = ["InitialAccess"]
      techniques   = ["T1078"]
      query        = <<-KQL
        union isfuzzy=true SigninLogs
        | where AppId == "${local.kc_app}" and ResultType == "0"
        | where UserId !in (dynamic(${local.kc_allowed}))
        | project TimeGenerated, UserPrincipalName, UserId, IPAddress, Location
      KQL
    }

    kc03-broker-foreign-account = {
      display_name = "Keycloak broker: account from another tenant or unknown account"
      description  = "Sign-in attempts refused because the account does not exist in tenant 441414ec (AADSTS50020, 50034)."
      severity     = "Low"
      frequency    = "PT1H"
      period       = "PT1H"
      tactics      = ["InitialAccess"]
      techniques   = ["T1078"]
      query        = <<-KQL
        union isfuzzy=true SigninLogs
        | where AppId == "${local.kc_app}" and ResultType in ("50020", "50034")
        | summarize Attempts = count() by UserPrincipalName, IPAddress, ResultType
      KQL
    }

    kc04-broker-unexpected-country = {
      display_name = "Keycloak broker: successful sign-in outside the expected countries"
      description  = "A successful sign-in to the Keycloak broker app from a country outside the allowed list."
      severity     = "Medium"
      frequency    = "PT1H"
      period       = "PT1H"
      tactics      = ["InitialAccess"]
      techniques   = ["T1078"]
      query        = <<-KQL
        union isfuzzy=true SigninLogs
        | where AppId == "${local.kc_app}" and ResultType == "0"
        | extend Country = tostring(LocationDetails.countryOrRegion)
        | where isnotempty(Country) and Country !in (dynamic(${local.kc_countries}))
        | project TimeGenerated, UserPrincipalName, IPAddress, Country
      KQL
    }

    kc05-broker-risky-sign-in = {
      display_name = "Keycloak broker: risky Entra sign-in"
      description  = "Entra ID Protection (P2) rated a sign-in to the Keycloak broker app medium or high risk."
      severity     = "High"
      frequency    = "PT1H"
      period       = "PT1H"
      tactics      = ["CredentialAccess"]
      techniques   = ["T1078"]
      query        = <<-KQL
        union isfuzzy=true SigninLogs
        | where AppId == "${local.kc_app}"
        | where RiskLevelDuringSignIn in ("medium", "high") or RiskState == "atRisk"
        | project TimeGenerated, UserPrincipalName, IPAddress, RiskLevelDuringSignIn, RiskState, RiskEventTypes_V2
      KQL
    }

    kc06-broker-app-credential-change = {
      display_name = "Keycloak broker: app credential, consent or redirect change"
      description  = "A secret, certificate, consent or redirect URI change on nabla-iam-keycloak-broker; expected only with mint-keycloak-broker-secret.py or an OpenTofu apply."
      severity     = "Medium"
      frequency    = "PT1H"
      period       = "PT1H"
      tactics      = ["Persistence"]
      techniques   = ["T1098"]
      query        = <<-KQL
        union isfuzzy=true AuditLogs
        | where tostring(TargetResources) has "nabla-iam-keycloak-broker"
        | where OperationName has_any ("Certificates and secrets", "credentials", "Consent", "permission grant", "Update application")
        | project TimeGenerated, OperationName, Result, Initiator = coalesce(tostring(InitiatedBy.user.userPrincipalName), tostring(InitiatedBy.app.displayName))
      KQL
    }
  }
}

resource "azurerm_sentinel_alert_rule_scheduled" "keycloak" {
  for_each = local.keycloak_rules

  name                       = each.key
  log_analytics_workspace_id = azurerm_sentinel_log_analytics_workspace_onboarding.sentinel.workspace_id
  display_name               = each.value.display_name
  description                = each.value.description
  severity                   = each.value.severity
  query                      = each.value.query
  query_frequency            = each.value.frequency
  query_period               = each.value.period
  trigger_operator           = "GreaterThan"
  trigger_threshold          = 0
  tactics                    = each.value.tactics
  techniques                 = each.value.techniques
  enabled                    = true
}
