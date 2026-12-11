# Passwords are read from Vaultwarden at plan time, never generated into state-only values.
resource "sonatyperepo_user" "home-ops" {
  count = var.manage_rbac ? 1 : 0

  user_id       = "home-ops"
  first_name    = "HomeOps"
  last_name     = "ServiceAccount"
  email_address = "homeops@albandrieu.com"
  # Write-only in practice: Nexus never returns it. The drift check plans without it
  # (null), so a later rotation goes through Nexus + Vaultwarden, not a plan diff.
  password = lookup(var.nexus_user_passwords, "home-ops", null)
  status   = "active"
  roles    = [sonatyperepo_role.docker_readwrite[0].id]

  lifecycle {
    ignore_changes = [password]
  }
}
