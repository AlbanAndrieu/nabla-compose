include "root" {
  path = find_in_parent_folders("root.hcl")
}

terraform {
  source = find_in_parent_folders("terraform/workstation")
}

# Run on the workstation only: the provider talks to the local libvirtd.
inputs = {
  enabled             = tobool(get_env("WORKSTATION_TALOS_ENABLED", "false"))
  lan_bridge          = get_env("WORKSTATION_LAN_BRIDGE", "br0")
  lan_macvtap         = get_env("WORKSTATION_LAN_MACVTAP", "")
  talos_image_path    = get_env("WORKSTATION_TALOS_IMAGE_PATH", "")
  talos_seed_iso_path = get_env("WORKSTATION_TALOS_SEED_ISO_PATH", "")
  autostart           = tobool(get_env("WORKSTATION_TALOS_AUTOSTART", "false"))
}
