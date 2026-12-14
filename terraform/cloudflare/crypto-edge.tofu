# Existing zone settings: import-first, no new DNS, tunnel or Access resources.
# After adoption keep the settings managed; rollback by restoring reviewed values.
variable "crypto_edge_observed" {
  description = "Private reviewed GET values for the three existing zone settings. Empty before adoption."
  type        = map(string)
  default     = {}

  validation {
    condition = length(var.crypto_edge_observed) == 0 || (
      length(var.crypto_edge_observed) == 3 &&
      contains(["1.0", "1.1", "1.2", "1.3"], lookup(var.crypto_edge_observed, "min_tls_version", "")) &&
      contains(["on", "off", "zrt"], lookup(var.crypto_edge_observed, "tls_1_3", "")) &&
      contains(["on", "off"], lookup(var.crypto_edge_observed, "0rtt", ""))
    )
    error_message = "Provide exactly the three verified current edge settings, or an empty map before adoption."
  }
}

variable "crypto_edge_harden" {
  description = "After import and no-change adoption, explicitly request the modern baseline."
  type        = bool
  default     = false
}

locals {
  crypto_edge_desired = var.crypto_edge_harden && length(var.crypto_edge_observed) == 3 ? {
    min_tls_version = lookup(var.crypto_edge_observed, "min_tls_version", "") == "1.3" ? "1.3" : "1.2"
    tls_1_3         = "on"
    "0rtt"          = "off"
  } : var.crypto_edge_observed
}

check "crypto_edge_adopt_before_hardening" {
  assert {
    condition     = !var.crypto_edge_harden || length(var.crypto_edge_observed) == 3
    error_message = "Capture and adopt all three settings before requesting hardening."
  }
}

import {
  for_each = var.crypto_edge_observed
  to       = cloudflare_zone_setting.crypto_edge[each.key]
  id       = "${var.zone_id}/${each.key}"
}

resource "cloudflare_zone_setting" "crypto_edge" {
  for_each   = local.crypto_edge_desired
  zone_id    = var.zone_id
  setting_id = each.key
  value      = each.value

  lifecycle {
    prevent_destroy = true
  }
}
