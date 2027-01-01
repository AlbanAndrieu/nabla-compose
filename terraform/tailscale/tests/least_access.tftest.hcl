# Offline contract (mocked provider, no API call):
#   tofu -chdir=terraform/tailscale init -backend=false
#   tofu -chdir=terraform/tailscale test
mock_provider "tailscale" {}

run "least_access" {
  command = plan

  assert {
    condition     = alltrue([for grant in local.policy.grants : grant.src == ["autogroup:owner"] && !contains(grant.dst, "*")])
    error_message = "only the owner is a source, and no grant targets every device"
  }
  assert {
    condition     = toset(keys(local.policy.autoApprovers.routes)) == toset(["172.17.0.24/32", "172.17.0.57/32"])
    error_message = "never advertise the whole LAN"
  }
  assert {
    condition     = tailscale_tailnet_settings.tailnet.devices_approval_on
    error_message = "a new device must be approved"
  }
  assert {
    condition     = tailscale_acl.policy.overwrite_existing_content != true
    error_message = "the live policy must be imported and reviewed, not overwritten blindly"
  }
}
