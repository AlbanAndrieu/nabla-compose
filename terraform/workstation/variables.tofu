variable "enabled" {
  description = "Create the workstation Talos worker VM. false keeps plans empty."
  type        = bool
  default     = false
}

variable "libvirt_uri" {
  description = "Local libvirt connection URI."
  type        = string
  default     = "qemu:///system"
}

variable "storage_pool" {
  description = "Existing libvirt storage pool for the worker disk."
  type        = string
  default     = "default"
}

variable "lan_bridge" {
  description = "Host Linux bridge enslaving the LAN NIC (eno1). Must exist before apply: the workstation has none yet, and it is owned by ansible-workstation, not this repository."
  type        = string
  default     = "br0"
}

variable "talos_iso_path" {
  description = "Workstation-local Talos ISO built from config/talos/image-factory.yaml at config/talos/VERSION."
  type        = string
  default     = ""

  validation {
    condition     = var.talos_iso_path == "" || startswith(var.talos_iso_path, "/")
    error_message = "talos_iso_path must be empty or an absolute workstation-local path."
  }
}

variable "autostart" {
  description = "Start the worker with the workstation. false keeps its RAM for the desktop/GPU stack until a test needs it."
  type        = bool
  default     = false
}

variable "worker" {
  description = "Worker VM sizing. memory_mib is fixed (no balloon): on 30/11/2026 TrueNAS ballooned taloscp01 down to its 2 GiB floor and starved etcd/kube-apiserver."
  type = object({
    name          = string
    memory_mib    = number
    vcpus         = number
    disk_size_gib = number
    mac           = string
  })
  default = {
    name          = "taloswkws"
    memory_mib    = 8192
    vcpus         = 4
    disk_size_gib = 32
    mac           = "02:00:00:00:20:03"
  }

  validation {
    condition     = can(regex("^[a-z0-9]+$", var.worker.name))
    error_message = "worker.name must be lowercase letters and digits, matching config/talos/nodes/<name>.yaml."
  }

  # Host: 8 threads, 62 GiB, with Ollama/LiteLLM and the desktop on top.
  validation {
    condition     = var.worker.memory_mib >= 2048 && var.worker.memory_mib <= 16384 && var.worker.vcpus >= 1 && var.worker.vcpus <= 4 && var.worker.disk_size_gib >= 16
    error_message = "worker needs 2048-16384 MiB, 1-4 vCPU (half of the host threads at most) and a 16 GiB disk."
  }

  validation {
    condition     = can(regex("^02:([0-9a-f]{2}:){4}[0-9a-f]{2}$", lower(var.worker.mac)))
    error_message = "worker.mac must be a locally administered 02: MAC in colon notation."
  }
}
