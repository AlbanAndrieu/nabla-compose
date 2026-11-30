terraform {
  required_providers {
    libvirt = {
      source  = "dmacvicar/libvirt"
      version = "~> 0.8.3"
    }
  }
}

# Local libvirt/KVM on the workstation (172.17.0.57), not TrueNAS: run plans
# from the workstation itself. See docs/runbooks/talos-workstation-worker-node.md.
provider "libvirt" {
  uri = var.libvirt_uri
}
