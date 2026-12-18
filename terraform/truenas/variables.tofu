variable "enabled" {
  description = "Enable creation of the TrueNAS Talos test resources."
  type        = bool
  default     = false
}

variable "truenas_url" {
  description = "TrueNAS HTTPS base URL."
  type        = string
  default     = ""
}

variable "truenas_username" {
  description = "TrueNAS service-account username that owns the API key. Required by the modern auth flow and recommended on TrueNAS 26+."
  type        = string
  default     = ""
}

variable "truenas_api_key" {
  description = "API key used by the TrueNAS OpenTofu provider."
  type        = string
  sensitive   = true
  default     = ""
}

variable "truenas_read_only" {
  description = "Block all provider mutations. Keep true for the first plans."
  type        = bool
  default     = true
}

variable "truenas_destroy_protection" {
  description = "Block destructive provider calls during the first write tests."
  type        = bool
  default     = true
}

variable "truenas_insecure_skip_verify" {
  description = "Disable TLS certificate verification. Prefer trusting the TrueNAS CA instead."
  type        = bool
  default     = false
}

variable "truenas_pool" {
  description = "Existing TrueNAS ZFS pool used for Talos VM zvols."
  type        = string
  default     = "cpool"
}

variable "talos_zvol_parent" {
  description = "Existing dataset path, relative to the pool, that will contain Talos VM zvols."
  type        = string
  default     = "k8s/talos-vms"

  validation {
    condition     = length(trimspace(var.talos_zvol_parent)) > 0 && !startswith(var.talos_zvol_parent, "/") && !endswith(var.talos_zvol_parent, "/")
    error_message = "talos_zvol_parent must be a non-empty pool-relative dataset path without leading or trailing slashes."
  }
}

variable "vm_bridge" {
  description = "Existing TrueNAS bridge attached to Talos VM NICs."
  type        = string
  default     = "br0"
}

variable "talos_vm_autostart" {
  description = "Start the Talos VMs when TrueNAS boots. false parks the cluster (28/11/2026: idle VMs held RAM away from the ZFS ARC); set TALOS_VM_AUTOSTART=true when a workload needs Kubernetes."
  type        = bool
  default     = false
}

variable "talos_vm_shutdown_timeout" {
  description = "Graceful TrueNAS VM shutdown timeout in seconds. Talos normally drains through talosctl first; this is the hypervisor-side safety window."
  type        = number
  default     = 180

  validation {
    condition     = var.talos_vm_shutdown_timeout >= 5 && var.talos_vm_shutdown_timeout <= 300
    error_message = "talos_vm_shutdown_timeout must be between 5 and 300 seconds."
  }
}

variable "talos_iso_path" {
  description = "Optional TrueNAS-local Talos ISO path. Leave empty to create VMs without a CDROM device."
  type        = string
  default     = ""

  validation {
    condition     = var.talos_iso_path == "" || startswith(var.talos_iso_path, "/")
    error_message = "talos_iso_path must be empty or an absolute TrueNAS-local path."
  }
}

variable "talos_vms" {
  description = "Minimal Talos test VMs with explicit cluster roles and deterministic locally administered MAC addresses for DHCP reservations."
  type = map(object({
    role           = string
    memory_mib     = number
    min_memory_mib = optional(number)
    cores          = number
    disk_size_gib  = number
    mac            = string
  }))

  # 29/11/2026: single-node cluster (config/talos/patches/single-node-scheduling.yaml).
  # Since H11/SF-05 both workers run with autostart (observed 18/12, vm.query).
  # min_memory_mib enables virtio-balloon: the guest starts at memory_mib and
  # TrueNAS may reclaim unused pages down to it. No VM uses it any more: on
  # 30/11 ballooning cp01 to its floor starved kube-apiserver.
  default = {
    taloscp01 = {
      role = "controlplane"
      # 2026-11-29: raised 3072 -> 6144 so the single scheduling node can host
      # Keycloak (JVM ~1.5 GiB) plus Traefik on top of the k8s/Cilium baseline.
      memory_mib = 6144
      # 2026-11-30: no min_memory_mib (fixed RAM, no balloon). Under ARC pressure
      # TrueNAS ballooned cp01 to its 2048 floor: MemAvailable 0.45 GiB, memory
      # PSI 35 %, kube-apiserver handler/TLS timeouts.
      # 2026-11-30: 2 -> 4. On 2 vCPU the Keycloak first-start Quarkus build
      # saturated both cores and starved etcd/apiserver (control-plane flap).
      # The Ryzen 7 7700 host has 16 threads; 4 vCPU leaves the control plane
      # ~3 cores while Keycloak builds. Applied via midclt (terragrunt auth was
      # unavailable); IaC kept in sync so the next apply is a no-op.
      cores         = 4
      disk_size_gib = 32
      mac           = "02:00:00:00:10:01"
    }
    taloswk01 = {
      role = "worker"
      # 4 GiB fixed for the OpenHands control plane (H11/SF-05), applied by
      # scripts/truenas/prepare-talos-factory-worker.py together with the extra
      # zvol taloswk01-openhands (20 GiB), which this module does not manage.
      memory_mib    = 4096
      cores         = 2
      disk_size_gib = 32
      mac           = "02:00:00:00:20:01"
    }
    taloswk02 = {
      role          = "worker"
      memory_mib    = 2048
      cores         = 2
      disk_size_gib = 32
      mac           = "02:00:00:00:20:02"
    }
  }

  validation {
    condition     = length(var.talos_vms) > 0
    error_message = "talos_vms must declare at least one VM."
  }

  validation {
    condition     = alltrue([for name in keys(var.talos_vms) : can(regex("^[A-Za-z0-9]+$", name))])
    error_message = "Talos VM names must contain only letters and digits; hyphens and underscores are not allowed by the current TrueNAS VM naming constraint."
  }

  validation {
    condition = alltrue([
      for vm in values(var.talos_vms) :
      contains(["controlplane", "worker"], lower(trimspace(vm.role)))
    ])
    error_message = "Each Talos VM role must be either controlplane or worker."
  }

  validation {
    condition = alltrue([
      for vm in values(var.talos_vms) :
      vm.memory_mib >= 2048 && vm.cores >= 1 && vm.disk_size_gib >= 16
    ])
    error_message = "Each Talos VM must have at least 2048 MiB RAM, 1 CPU core, and a 16 GiB disk."
  }

  validation {
    condition = alltrue([
      for vm in values(var.talos_vms) :
      vm.min_memory_mib == null ? true : (vm.min_memory_mib >= 1024 && vm.min_memory_mib <= vm.memory_mib)
    ])
    error_message = "min_memory_mib (balloon floor) must be between 1024 MiB and memory_mib."
  }

  validation {
    condition = alltrue([
      for vm in values(var.talos_vms) :
      can(regex("^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$", vm.mac)) && startswith(lower(vm.mac), "02:")
    ])
    error_message = "Each Talos VM MAC must use colon notation and the locally administered unicast 02: prefix."
  }

  validation {
    condition     = length(distinct([for vm in values(var.talos_vms) : lower(vm.mac)])) == length(var.talos_vms)
    error_message = "Talos VM MAC addresses must be unique."
  }
}
