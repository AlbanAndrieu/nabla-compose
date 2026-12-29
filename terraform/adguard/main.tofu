terraform {
  required_version = ">= 1.10.0"

  required_providers {
    adguard = {
      source  = "gmichels/adguard"
      version = "= 1.8.1"
    }
  }
}

# ADGUARD_USERNAME and ADGUARD_PASSWORD come from the operator process only
# (Vaultwarden). Never a tfvar.
provider "adguard" {
  host   = var.adguard_host
  scheme = "http"
}

# AdGuard Home only encrypts: Pi-hole keeps filtering, statistics and private names.
# A setting left out of this block goes back to the provider default at apply.
resource "adguard_config" "dns" {
  filtering = { enabled = false }
  querylog  = { enabled = false, anonymize_client_ip = true }
  stats     = { enabled = true, interval = 24 }

  dns = {
    upstream_dns = var.upstream_dns
    # Plain DNS, used only to find the address of the DoH servers above.
    bootstrap_dns = ["1.1.1.1", "1.0.0.1"]
    # No fallback_dns: a plain fallback would leak silently. The provider removes one set by hand.

    # "load_balance" is read back as "" by v0.107.79 and would drift at every plan.
    upstream_mode    = "parallel"
    upstream_timeout = 3
    cache_optimistic = true
    dnssec_enabled   = true
    # Everything arrives from one client, Pi-hole: the default of 20 queries/s would throttle it.
    rate_limit                = 0
    protection_enabled        = false
    resolve_clients           = false
    use_private_ptr_resolvers = false
  }

  lifecycle {
    # Read back as [] instead of null after a restart; not managed here.
    ignore_changes = [dns.allowed_clients, dns.disallowed_clients]
  }
}
