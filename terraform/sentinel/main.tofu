# Microsoft Sentinel pilot on the personal free-trial subscription (owner
# decision 05/12/2026: Sentinel + Entra ID P2 trials). Cost guards: 1 GB/day
# ingestion cap, 30-day retention, subscription budget alerts, and the free
# trial's spending limit, which this unit never touches.

locals {
  # Entra audit logs export without a premium license; the others need P1/P2.
  entra_free_logs    = ["AuditLogs"]
  entra_premium_logs = ["SignInLogs", "NonInteractiveUserSignInLogs", "ServicePrincipalSignInLogs", "ManagedIdentitySignInLogs", "RiskyUsers", "UserRiskEvents"]
  entra_logs         = concat(local.entra_free_logs, var.entra_premium_logs ? local.entra_premium_logs : [])
}

resource "azurerm_resource_group" "sentinel" {
  name     = "rg-nabla-sentinel"
  location = var.location
}

resource "azurerm_log_analytics_workspace" "sentinel" {
  name                = "law-nabla-sentinel"
  location            = azurerm_resource_group.sentinel.location
  resource_group_name = azurerm_resource_group.sentinel.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = var.daily_quota_gb
}

resource "azurerm_sentinel_log_analytics_workspace_onboarding" "sentinel" {
  workspace_id = azurerm_log_analytics_workspace.sentinel.id
}

# Tenant-level setting: stream Entra logs to the workspace.
resource "azurerm_monitor_aad_diagnostic_setting" "entra" {
  name                       = "nabla-sentinel"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sentinel.id

  dynamic "enabled_log" {
    for_each = local.entra_logs
    content {
      category = enabled_log.value
    }
  }

  depends_on = [azurerm_sentinel_log_analytics_workspace_onboarding.sentinel]
}

resource "azurerm_consumption_budget_subscription" "pilot" {
  name            = "nabla-sentinel-pilot"
  subscription_id = "/subscriptions/${var.subscription_id}"
  amount          = var.budget_eur
  time_grain      = "Monthly"

  time_period {
    start_date = var.budget_start_date
  }

  notification {
    enabled        = true
    threshold      = 50
    operator       = "GreaterThan"
    threshold_type = "Actual"
    contact_emails = [var.budget_contact_email]
  }

  notification {
    enabled        = true
    threshold      = 90
    operator       = "GreaterThan"
    threshold_type = "Forecasted"
    contact_emails = [var.budget_contact_email]
  }
}
