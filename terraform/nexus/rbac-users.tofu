# Passwords are read from Vaultwarden at plan time, never generated into state-only values.
resource "sonatyperepo_user" "home-ops" {
  count = var.manage_rbac ? 1 : 0

  user_id       = "home-ops"
  first_name    = "HomeOps"
  last_name     = "ServiceAccount"
  email_address = "homeops@albandrieu.com"
  password      = var.nexus_user_passwords["home-ops"]
  status        = "active"
  roles         = [sonatyperepo_role.docker_readwrite[0].id]
}
