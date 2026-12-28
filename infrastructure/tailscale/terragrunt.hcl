include "root" {
  path = find_in_parent_folders("root.hcl")
}

terraform {
  source = find_in_parent_folders("terraform/tailscale")
}

# TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET stay in the operator process.
# Plan/apply only through scripts/infra/terragrunt-safe.sh, never from CI.
