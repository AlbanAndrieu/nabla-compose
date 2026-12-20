# nabla-site-alban firewall (www.albanandrieu.com), adopted on 27/11/2026 at the
# live baseline read from the Vercel API: bot challenge, OWASP in log, no custom
# rule. The project and its deployments stay in nabla-site-alban.
# One Hobby-compatible per-IP rule is scoped to /api/support-chat only; one bypass
# rule (H17) lets the catalog probe through the bot challenge.
variable "alban_project_id" {
  type        = string
  description = "Existing Vercel project ID for nabla-site-alban"
  default     = "prj_x6leAdsVXdHRcoG1zsSiy5pngEYa"
}

# Adopt the existing firewall into the Garage state, never create a second one.
import {
  to = vercel_firewall_config.alban
  id = "team_3vukFMXCzaUZEyGAqLAGmXaf/prj_x6leAdsVXdHRcoG1zsSiy5pngEYa"
}

variable "alban_support_kill_switch" {
  type        = bool
  default     = false
  description = "Emergency WAF kill switch: deny all production support-chat requests at the edge"
}

# H17 (19/12/2026) : la sonde extérieure FastAPI Cloud lit /api/homelab-catalog-v2
# et reçoit le challenge anti-bot (429). L'exception ne vaut que pour ce chemin, avec
# l'en-tête secret de la sonde ou depuis l'IP publique du LAN ; la route continue de
# refuser l'appelant anonyme (401/403) : l'en-tête ne donne aucun accès applicatif.
# Valeur : Vaultwarden nabla/prod/fastapisample, champ SITE_CATALOG_PROBE_KEY (TF_VAR).
variable "alban_catalog_probe_key" {
  type        = string
  sensitive   = true
  default     = ""
  description = "Valeur de l'en-tête x-nabla-catalog-probe envoyé par la sonde H17 (vide : seule l'IP du LAN passe)"
}

variable "alban_catalog_probe_lan_ip" {
  type        = string
  default     = "82.66.4.247"
  description = "IP publique du LAN (observateur TrueNAS), règle posée à la main le 13/12/2026 et adoptée ici"
}

locals {
  catalog_probe_path = { type = "path", op = "eq", value = "/api/homelab-catalog-v2" }
  catalog_probe_groups = concat(
    [{ conditions = [local.catalog_probe_path, { type = "ip_address", op = "eq", value = var.alban_catalog_probe_lan_ip }] }],
    var.alban_catalog_probe_key == "" ? [] : [
      { conditions = [local.catalog_probe_path, { type = "header", key = "x-nabla-catalog-probe", op = "eq", value = var.alban_catalog_probe_key }] },
    ],
  )
}

resource "vercel_firewall_config" "alban" {
  project_id = var.alban_project_id
  team_id    = var.vercel_team_id
  enabled    = true

  managed_rulesets {
    # Hobby : l'API refuse toute mise à jour contenant le bloc OWASP (voir main.tf).
    dynamic "owasp" {
      for_each = var.manage_owasp_ruleset || var.enable_owasp_blocking ? [1] : []
      content {
        gen  = { action = "log", active = true }
        sqli = { action = local.owasp_attack_action, active = true }
        xss  = { action = local.owasp_attack_action, active = true }
        rce  = { action = local.owasp_attack_action, active = true }
      }
    }

    bot_protection {
      action = "challenge"
      active = true
    }
  }

  # ONE rule on Hobby, matching only the real paid assistant endpoint.
  # Switch action to deny for immediate shutdown without consuming model tokens.
  rules {
    rule {
      name            = "h17-catalog-v2-probe-bypass"
      description     = "H17: bot challenge bypass for /api/homelab-catalog-v2, probe header or LAN IP only; the route still refuses anonymous callers"
      active          = true
      condition_group = local.catalog_probe_groups
      action = {
        action = "bypass"
      }
    }

    rule {
      name        = "Site Alban support chatbot budget guard"
      description = "Per-IP 6 questions / 5 minutes, or immediate deny when the emergency switch is set"
      active      = true
      condition_group = [
        {
          conditions = [
            { type = "host", op = "eq", value = "www.albanandrieu.com" },
            { type = "path", op = "eq", value = "/api/support-chat" },
          ]
        },
        {
          conditions = [
            { type = "host", op = "eq", value = "albanandrieu.com" },
            { type = "path", op = "eq", value = "/api/support-chat" },
          ]
        },
      ]
      action = {
        action = var.alban_support_kill_switch ? "deny" : "rate_limit"
        rate_limit = var.alban_support_kill_switch ? null : {
          limit  = 6
          window = 300
          keys   = ["ip"]
          algo   = "fixed_window"
          action = "deny"
        }
      }
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}
