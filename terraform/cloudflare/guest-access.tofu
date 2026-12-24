# Named, expiring access for outsiders (a lawyer...). The committed registry
# guest-access.json holds pseudonymous ids, rights and end dates only: this
# repository is public, so e-mail addresses come from TF_VAR_guest_access_identities.
#
# An Access policy has no native end date. Two locks replace it: a guest past
# expiresOn leaves the policy at the next plan/apply, and every session needs the
# approval of guest_access_approvers, even before that apply has run.

variable "guest_access_identities" {
  description = "E-mail address of each guest, keyed by guest-access.json id. Operator process only (TF_VAR_), never committed."
  type        = map(string)
  default     = {}
  sensitive   = true
}

variable "guest_access_approvers" {
  description = "E-mail addresses allowed to approve a guest session. Operator process only (TF_VAR_), never committed."
  type        = list(string)
  default     = []
  sensitive   = true
}

locals {
  guest_access = jsondecode(file("${path.module}/guest-access.json"))

  # Only apps with a managed Access application here; the others stay closed.
  guest_access_apps = toset([
    for app in ["openwebui", "openrag"] : app if local.guest_access.apps[app].ready
  ])

  guest_access_active = {
    for app in local.guest_access_apps : app => sort([
      for guest in local.guest_access.guests : guest.id
      if contains(guest.apps, app)
      && timecmp(plantimestamp(), "${guest.startsOn}T00:00:00Z") >= 0
      && timecmp(plantimestamp(), "${guest.expiresOn}T23:59:59Z") <= 0
    ])
  }
}

resource "cloudflare_zero_trust_access_policy" "guest" {
  for_each   = local.guest_access_apps
  account_id = var.account_id
  name       = "guest-${each.key}"
  decision   = "allow"

  # Access refuses an empty include. ".invalid" is reserved (RFC 2606): it
  # matches nobody, so the policy stays closed when no guest is active.
  include = length(local.guest_access_active[each.key]) == 0 ? [
    { email = { email = "no-active-guest@access.invalid" } },
    ] : [
    for id in local.guest_access_active[each.key] : { email = { email = var.guest_access_identities[id] } }
  ]

  approval_required = true
  approval_groups = [{
    approvals_needed = 1
    email_addresses  = var.guest_access_approvers
  }]
  purpose_justification_required = true
  purpose_justification_prompt   = "Rôle et motif de consultation, sans donnée personnelle."
  session_duration               = "8h"

  mfa_config = {
    allowed_authenticators = ["security_key", "totp"]
    mfa_disabled           = false
    session_duration       = "0m"
  }

  lifecycle {
    prevent_destroy = true
    precondition {
      condition     = length(var.guest_access_approvers) > 0
      error_message = "Set TF_VAR_guest_access_approvers before opening an app to guests."
    }
  }
}
