terraform {
  required_version = ">= 1.10.0"

  required_providers {
    tailscale = {
      source  = "tailscale/tailscale"
      version = "= 0.30.0"
    }
  }
}

# TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET come from the operator
# process only. Never a tfvar.
provider "tailscale" {}

locals {
  truenas     = "172.17.0.24"
  workstation = "172.17.0.57"
  gateway     = "tag:homelab"

  # Everything not granted is denied. The gateway itself is never a source: a compromised
  # TrueNAS cannot reach the owner's devices.
  policy = {
    tagOwners = { (local.gateway) = [var.operator] }

    autoApprovers = {
      routes   = { for host in [local.truenas, local.workstation] : "${host}/32" => [local.gateway] }
      exitNode = [local.gateway]
    }

    grants = [
      # HTTPS (Traefik), SSH and Pi-hole for the private names.
      { src = [var.operator], dst = ["${local.truenas}/32"], ip = ["tcp:443", "tcp:22", "tcp:53", "udp:53"] },
      { src = [var.operator], dst = ["${local.workstation}/32"], ip = ["tcp:22"] },
      # Exit node: Internet only, not the rest of the LAN.
      { src = [var.operator], dst = ["autogroup:internet"], ip = ["*"] },
    ]

    # Checked by Tailscale at plan time.
    tests = [{ src = local.gateway, deny = ["${local.truenas}:22", "${local.workstation}:22"] }]
  }
}

# Replaces the whole policy of the tailnet, whose default lets every device reach every other.
# overwrite_existing_content stays unset: the current policy must be imported and reviewed first.
resource "tailscale_acl" "policy" {
  acl = jsonencode(local.policy)
}

resource "tailscale_tailnet_settings" "tailnet" {
  acls_externally_managed_on = true
  acls_external_link         = "https://github.com/AlbanAndrieu/nabla-compose/tree/master/terraform/tailscale"
  # A stolen key or account is not enough to add a device.
  devices_approval_on = true
  users_approval_on   = true
}

# *.int.albandrieu.com answers only from Pi-hole; every other name keeps the device resolver.
resource "tailscale_dns_split_nameservers" "private_zone" {
  domain      = "int.albandrieu.com"
  nameservers = [local.truenas]
}
