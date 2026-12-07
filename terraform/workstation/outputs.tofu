output "talos_worker_inventory" {
  description = "Non-sensitive inventory for the worker machine-configuration step."
  value = {
    for name, vm in libvirt_domain.talos_worker : name => {
      id   = vm.id
      mac  = var.worker.mac
      lan  = var.lan_macvtap != "" ? "macvtap:${var.lan_macvtap}" : "bridge:${var.lan_bridge}"
      disk = "/dev/vda"
    }
  }
}
