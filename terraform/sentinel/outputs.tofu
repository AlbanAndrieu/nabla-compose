output "workspace_id" {
  description = "Log Analytics workspace resource ID (for AMA data collection rules)."
  value       = azurerm_log_analytics_workspace.sentinel.id
}

output "workspace_customer_id" {
  description = "Workspace GUID used by KQL queries and agents (not a secret)."
  value       = azurerm_log_analytics_workspace.sentinel.workspace_id
}

output "entra_logs_exported" {
  description = "Entra log categories streamed to the workspace."
  value       = var.entra_log_export ? local.entra_logs : []
}
