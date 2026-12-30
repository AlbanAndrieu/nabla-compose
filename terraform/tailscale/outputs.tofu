output "policy" {
  description = "Rendered tailnet policy, for review."
  value       = jsonencode(local.policy)
}
