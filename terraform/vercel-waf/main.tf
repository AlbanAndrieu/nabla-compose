# Bababou project and its deployments are managed outside this unit.
# This resource must be IMPORTED into the shared Garage state before any apply.
variable "bababou_project_id" {
  type        = string
  description = "Existing Vercel project ID for nabla-site-bababou"
  default     = "prj_9eUAYmWQtHFIRKIOBYsumhU3QLU0"
}

variable "vercel_team_id" {
  type        = string
  description = "Vercel team that owns the existing Bababou project"
  default     = "team_3vukFMXCzaUZEyGAqLAGmXaf"
}

# OWASP Core managed ruleset requires Enterprise. On Hobby/Pro, keep the
# previously observed LOG baseline so rate limiting can be reviewed separately.
variable "enable_owasp_blocking" {
  type        = bool
  description = "Enable managed SQLi/XSS/RCE deny only after confirming Vercel Enterprise entitlement"
  default     = false
}

# Valeur secrète de l'en-tête X-Nabla-Scan-Token envoyé par le scan Nuclei planifié
# de nabla-site-bababou (secret GitHub NUCLEI_WAF_BYPASS_TOKEN). Jamais commitée :
# générée dans Vaultwarden, passée par TF_VAR_nuclei_waf_bypass_token (pas -var).
# Le provider Vercel ne marque PAS la valeur d'une condition comme sensible : le
# jeton est donc en clair dans l'état Garage et dans la sortie de `tofu show -json`.
variable "nuclei_waf_bypass_token" {
  type        = string
  sensitive   = true
  description = "Secret header value that lets the scheduled Nuclei scan bypass the Vercel WAF on www.bababou.com"

  validation {
    condition     = length(var.nuclei_waf_bypass_token) >= 32 && trimspace(var.nuclei_waf_bypass_token) == var.nuclei_waf_bypass_token
    error_message = "nuclei_waf_bypass_token must be at least 32 characters, without leading or trailing whitespace."
  }
}

locals {
  owasp_attack_action = var.enable_owasp_blocking ? "deny" : "log"
}

resource "vercel_firewall_config" "bababou" {
  project_id = var.bababou_project_id
  team_id    = var.vercel_team_id
  enabled    = true

  # Observed on 2026-11-21: gen was LOG and the three attack groups were LOG.
  # Enterprise opt-in: BLOCK SQLi/XSS/RCE; otherwise keep existing LOG baseline.
  # while checking false positives. Preserve existing bot challenges.
  managed_rulesets {
    owasp {
      gen  = { action = "log", active = true }
      sqli = { action = local.owasp_attack_action, active = true }
      xss  = { action = local.owasp_attack_action, active = true }
      rce  = { action = local.owasp_attack_action, active = true }
    }

    bot_protection {
      action = "challenge"
      active = true
    }
  }

  # Deux règles custom : le bypass du scan Nuclei, puis la limite de débit
  # publique (Hobby documente 3 règles custom ; seul le plan dira si la règle de
  # débit compte dans ce quota, et payment_required est un arrêt, pas un contournement).
  # Conditions d'un même groupe = ET ; groupes séparés = OU.
  rules {
    # Scan Nuclei planifié uniquement : hôte ET en-tête secret ET User-Agent exact
    # dans UN seul groupe. Le contournement par IP a été écarté par le propriétaire
    # le 15/12/2026. Que `bypass` écarte aussi l'inspection OWASP (en `log` sur
    # Hobby) n'est pas documenté : à vérifier par le plan puis par le contrôle live.
    rule {
      name        = "Nabla Nuclei scan bypass"
      description = "Scheduled security scan: www.bababou.com + secret X-Nabla-Scan-Token header + exact scan User-Agent"
      active      = true
      condition_group = [
        {
          conditions = [
            { type = "host", op = "eq", value = "www.bababou.com" },
            { type = "header", op = "eq", key = "x-nabla-scan-token", value = var.nuclei_waf_bypass_token },
            { type = "user_agent", op = "eq", value = "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)" },
          ]
        },
      ]
      action = {
        action = "bypass"
      }
    }

    # Scope to verified public custom domains, not the Vercel preview aliases:
    # ZAP CI is configured to run at <= 1 req/s and uses the preview aliases.
    rule {
      name        = "Bababou public traffic rate limit"
      description = "Production custom domains: per-IP 300 requests/minute; fixed-window deny"
      active      = true
      condition_group = [
        {
          conditions = [{
            type  = "host"
            op    = "eq"
            value = "www.bababou.com"
          }]
        },
        {
          conditions = [{
            type  = "host"
            op    = "eq"
            value = "bababou.com"
          }]
        },
        {
          conditions = [{
            type  = "host"
            op    = "eq"
            value = "bababou.albandrieu.com"
          }]
        },
      ]

      action = {
        action = "rate_limit"
        rate_limit = {
          limit  = 300
          window = 60
          keys   = ["ip"]
          algo   = "fixed_window"
          action = "deny"
        }
        # Persistent action_duration is Pro/Enterprise only; omit for Hobby.
      }
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}
