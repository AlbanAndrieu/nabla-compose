include "root" {
  path = find_in_parent_folders("root.hcl")
}

terraform {
  source = find_in_parent_folders("terraform/adguard")
}

# ADGUARD_USERNAME and ADGUARD_PASSWORD stay in the operator process (Vaultwarden).
# Plan/apply only through scripts/infra/terragrunt-safe.sh from the LAN, never from CI.
inputs = {
  adguard_host = get_env("ADGUARD_LAN_HOST", "172.17.0.24:30004")
}
