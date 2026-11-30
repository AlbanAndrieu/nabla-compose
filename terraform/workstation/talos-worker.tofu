locals {
  worker = var.enabled ? { (var.worker.name) = var.worker } : {}
}

check "enabled_configuration" {
  assert {
    condition     = !var.enabled || (var.talos_iso_path != "" && length(trimspace(var.lan_bridge)) > 0)
    error_message = "When enabled=true, set talos_iso_path and an existing LAN bridge before planning."
  }
}

resource "libvirt_volume" "talos_disk" {
  for_each = local.worker

  name   = "${each.key}-disk0.qcow2"
  pool   = var.storage_pool
  format = "qcow2"
  size   = each.value.disk_size_gib * 1024 * 1024 * 1024
}

resource "libvirt_domain" "talos_worker" {
  for_each = local.worker

  name        = each.key
  description = "Talos test worker joining nabla-talos, managed by OpenTofu"
  memory      = each.value.memory_mib
  vcpu        = each.value.vcpus
  autostart   = var.autostart
  qemu_agent  = true
  # Talos ships the qemu-guest-agent extension (config/talos/image-factory.yaml).
  firmware = "/usr/share/OVMF/OVMF_CODE_4M.fd"

  cpu {
    mode = "host-passthrough"
  }

  disk {
    volume_id = libvirt_volume.talos_disk[each.key].id
  }

  # Install media; harmless once Talos is on /dev/vda (disk boots first).
  disk {
    file = var.talos_iso_path
  }

  boot_device {
    dev = ["hd", "cdrom"]
  }

  # Bridged on the LAN with a static Talos address (config/talos/nodes); never
  # a NAT libvirt network, so the node cannot pick up a foreign lease.
  network_interface {
    bridge = var.lan_bridge
    mac    = each.value.mac
  }

  # No GPU hostdev: the RTX 2060 is the host's only display GPU and serves
  # ollama-gpu; passthrough would take the desktop down.
}
