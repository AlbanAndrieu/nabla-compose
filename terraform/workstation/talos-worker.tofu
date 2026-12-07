locals {
  worker = var.enabled ? { (var.worker.name) = var.worker } : {}
}

check "enabled_configuration" {
  assert {
    condition = !var.enabled || (var.talos_image_path != "" &&
    length(trimspace(var.lan_macvtap != "" ? var.lan_macvtap : var.lan_bridge)) > 0)
    error_message = "When enabled=true, set talos_image_path and lan_macvtap (or an existing LAN bridge); talos_seed_iso_path for the first boot only."
  }
}

# nocloud image (no installer, no maintenance mode): the base is read-only, the
# system disk is a copy-on-write overlay that Talos grows to disk_size_gib.
resource "libvirt_volume" "talos_base" {
  for_each = local.worker

  name   = "${each.key}-nocloud-base.raw"
  pool   = var.storage_pool
  source = var.talos_image_path
  format = "raw"
}

resource "libvirt_volume" "talos_disk" {
  for_each = local.worker

  name           = "${each.key}-disk0.qcow2"
  pool           = var.storage_pool
  format         = "qcow2"
  base_volume_id = libvirt_volume.talos_base[each.key].id
  size           = each.value.disk_size_gib * 1024 * 1024 * 1024
}

# cidata volume (label cidata, user-data = machine config): uploaded content is
# not stored in the state. First boot only: once Talos has saved the config to
# STATE, apply with an empty talos_seed_iso_path (and -replace the domain) to drop it.
resource "libvirt_volume" "talos_seed" {
  for_each = var.talos_seed_iso_path != "" ? local.worker : {}

  name   = "${each.key}-cidata.img" # .img: a virtio disk; an .iso file became an IDE CD-ROM Talos did not read (07/12)
  pool   = var.storage_pool
  source = var.talos_seed_iso_path
  format = "raw"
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

  # file (the volume path), not volume_id: virt-aa-helper leaves type='volume' disks
  # and their backing chain out of the VM AppArmor profile, which denied QEMU the
  # nocloud base and the seed (07/12).
  disk {
    file = libvirt_volume.talos_disk[each.key].id
  }

  # Raw virtio disk holding the iso9660 cidata filesystem; Talos nocloud finds it by label.
  dynamic "disk" {
    for_each = [for name, seed in libvirt_volume.talos_seed : seed.id if name == each.key]
    content {
      file = disk.value
    }
  }

  boot_device {
    dev = ["hd"]
  }

  xml {
    xslt = file("${path.module}/qcow2-driver.xsl")
  }

  # On the LAN with the static Talos address of config/talos/nodes/taloswkws.yaml;
  # never a NAT libvirt network, so the node cannot pick up a foreign lease.
  network_interface {
    bridge  = var.lan_macvtap == "" ? var.lan_bridge : null
    macvtap = var.lan_macvtap != "" ? var.lan_macvtap : null
    mac     = each.value.mac
  }

  # No GPU hostdev: the RTX 2060 is the host's only display GPU and serves
  # ollama-gpu; passthrough would take the desktop down.
}
