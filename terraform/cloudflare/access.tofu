locals {
  # Reusable policies stay dashboard-managed: "nabla" is shared with other apps.
  access_policy_nabla_id                  = "beb35e5c-9eeb-4e6b-9410-572433c59e12" # gitleaks:allow
  access_policy_fastapi_sample_monitor_id = "98b72202-f5eb-4fdb-b259-fb664eb20752" # gitleaks:allow
  access_policy_everyone_bypass_id        = "5f5d0275-01eb-4a76-aaff-dee444b5fa54" # gitleaks:allow

  # Shared ZAP DAST identity, distinct from the monitor token: attached only
  # once the owner has created the token and set zap_dast_service_token_id.
  zap_dast_policies = [
    for policy in cloudflare_zero_trust_access_policy.zap_dast : {
      id         = policy.id
      precedence = 3
    }
  ]
}

# One Access service token shared by every ZAP scan (GitHub environment
# dast-truenas). It is created outside OpenTofu so its secret never lands in
# the state; only its id is declared here. Revoking it stops ZAP, not monitoring.
resource "cloudflare_zero_trust_access_policy" "zap_dast" {
  count      = var.zap_dast_service_token_id == "" ? 0 : 1
  account_id = var.account_id
  decision   = "non_identity"
  include = [
    {
      service_token = {
        token_id = var.zap_dast_service_token_id
      }
    },
  ]
  name = "zap-dast-service-auth"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_zero_trust_access_application" "fastapi_sample" {
  account_id                = var.account_id
  app_launcher_visible      = true
  auto_redirect_to_identity = false
  destinations = [
    {
      type = "public"
      uri  = "fastapi-sample.albandrieu.com"
    },
    {
      cidr       = "172.17.0.24/32"
      port_range = "8091"
      type       = "private"
    },
  ]
  domain                     = "fastapi-sample.albandrieu.com"
  enable_binding_cookie      = false
  http_only_cookie_attribute = false
  name                       = "fastapi-sample"
  options_preflight_bypass   = false
  policies = concat([
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
    {
      id         = local.access_policy_fastapi_sample_monitor_id
      precedence = 2
    },
  ], local.zap_dast_policies)
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_zero_trust_access_application" "fastapi_sample_api" {
  account_id                = var.account_id
  app_launcher_visible      = true
  auto_redirect_to_identity = false
  destinations = [
    {
      type = "public"
      uri  = "fastapi-sample.albandrieu.com/api"
    },
  ]
  domain                     = "fastapi-sample.albandrieu.com/api"
  enable_binding_cookie      = false
  http_only_cookie_attribute = false
  name                       = "fastapi-sample-api"
  options_preflight_bypass   = false
  # Same reusable policies as the host app: its service-token policy (ZAP DAST,
  # dast-truenas) was missing here, so /api answered the Access login (302).
  policies = concat([
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
    {
      id         = local.access_policy_fastapi_sample_monitor_id
      precedence = 2
    },
  ], local.zap_dast_policies)
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# The account answers 403 "error code: 1050" for tunnel hostnames without an
# Access app, so public endpoints need an explicit bypass app.

# OIDC clients and browsers must reach the nabla realm without an Access login;
# /realms/master and every other path keep the default deny.
resource "cloudflare_zero_trust_access_application" "keycloak_oidc" {
  account_id           = var.account_id
  app_launcher_visible = false
  destinations = [
    {
      type = "public"
      uri  = "keycloak.albandrieu.com/realms/nabla"
    },
    {
      type = "public"
      uri  = "keycloak.albandrieu.com/resources"
    },
  ]
  domain = "keycloak.albandrieu.com/realms/nabla"
  name   = "keycloak-oidc"
  policies = [
    {
      id         = local.access_policy_everyone_bypass_id
      precedence = 1
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# The dashboard-managed "vaultwarden" app bypasses Access on the whole host for
# Bitwarden clients; this more specific path keeps /admin behind the nabla policy.
resource "cloudflare_zero_trust_access_application" "vaultwarden_admin" {
  account_id           = var.account_id
  app_launcher_visible = false
  destinations = [
    {
      type = "public"
      uri  = "vaultwarden.albandrieu.com/admin"
    },
  ]
  domain = "vaultwarden.albandrieu.com/admin"
  name   = "vaultwarden-admin"
  policies = [
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# Joplin sync clients cannot complete an interactive Access login: Joplin's own
# authentication protects the server (roadmap decision, 10/11/2026).
# Honeypot on login (owner decision, 20/11/2026): the trap must be reachable by
# anyone, collectors included. Without an Access app the account answers 403
# error code 1050 (Default-Deny) and the page is never seen. The tunnel route
# refuses with 404 until the honeypot App runs (tunnel.tofu).
resource "cloudflare_zero_trust_access_application" "honeypot_login" {
  account_id           = var.account_id
  app_launcher_visible = false
  destinations = [
    {
      type = "public"
      uri  = "login.albandrieu.com"
    },
  ]
  domain = "login.albandrieu.com"
  name   = "honeypot-login"
  policies = [
    {
      id         = local.access_policy_everyone_bypass_id
      precedence = 1
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# MTA-STS (RFC 8461): sending servers fetch the policy anonymously. Without an
# Access app the account's Default-Deny answers 403 "error code: 1050" instead
# of the Worker (mail.tofu), and the policy check fails. Only the policy path is
# bypassed; every other path of mta-sts.<domain> keeps the default deny.
resource "cloudflare_zero_trust_access_application" "mta_sts" {
  account_id           = var.account_id
  app_launcher_visible = false
  destinations = [
    for domain in sort(keys(local.mta_sts_mx)) : {
      type = "public"
      uri  = "mta-sts.${domain}/.well-known/mta-sts.txt"
    }
  ]
  domain = "mta-sts.${sort(keys(local.mta_sts_mx))[0]}/.well-known/mta-sts.txt"
  name   = "mta-sts"
  policies = [
    {
      id         = local.access_policy_everyone_bypass_id
      precedence = 1
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_zero_trust_access_application" "joplin" {
  account_id           = var.account_id
  app_launcher_visible = false
  destinations = [
    {
      type = "public"
      uri  = "joplin.albandrieu.com"
    },
  ]
  domain = "joplin.albandrieu.com"
  name   = "joplin"
  policies = [
    {
      id         = local.access_policy_everyone_bypass_id
      precedence = 1
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# Affine is public behind the nabla policy; the monitor token keeps it probed.
resource "cloudflare_zero_trust_access_application" "affine" {
  account_id           = var.account_id
  app_launcher_visible = true
  destinations = [
    {
      type = "public"
      uri  = "affine.albandrieu.com"
    },
  ]
  domain = "affine.albandrieu.com"
  name   = "affine"
  policies = [
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
    {
      id         = local.access_policy_fastapi_sample_monitor_id
      precedence = 2
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# immich and ha answered Error 1050 (no Access app, 16/11): nabla policy plus
# the monitor token, like affine.
# Workstation Apache, published only through the workstation tunnel (15/11/2026).
# Without an Access application the account answers 403 "error code: 1050".
resource "cloudflare_zero_trust_access_application" "famp_albandrieu" {
  account_id           = var.account_id
  app_launcher_visible = true
  destinations = [
    {
      type = "public"
      uri  = "famp-albandrieu.albandrieu.com"
    },
  ]
  domain = "famp-albandrieu.albandrieu.com"
  name   = "famp-albandrieu"
  # The ZAP DAST token also lets the Nuclei door scan (external-attack-surface)
  # reach this Access-gated host; it never bypasses Access for anyone else.
  policies = concat([
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
  ], local.zap_dast_policies)
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# nabla-site-alban reads the GReader API with its own service token
# (FRESHRSS_CF_ACCESS_CLIENT_ID/SECRET); the owner creates it, then sets
# freshrss_site_service_token_id. No public bypass.

resource "cloudflare_zero_trust_access_application" "immich" {
  account_id           = var.account_id
  app_launcher_visible = true
  destinations = [
    {
      type = "public"
      uri  = "immich.albandrieu.com"
    },
  ]
  domain = "immich.albandrieu.com"
  name   = "immich"
  policies = [
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
    {
      id         = local.access_policy_fastapi_sample_monitor_id
      precedence = 2
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_zero_trust_access_application" "ha" {
  account_id           = var.account_id
  app_launcher_visible = true
  destinations = [
    {
      type = "public"
      uri  = "ha.albandrieu.com"
    },
  ]
  domain = "ha.albandrieu.com"
  name   = "ha"
  policies = [
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
    {
      id         = local.access_policy_fastapi_sample_monitor_id
      precedence = 2
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# nabla-site-alban reads the GReader API with its own service token
# (FRESHRSS_CF_ACCESS_CLIENT_ID/SECRET); the owner creates it, then sets
# freshrss_site_service_token_id. No public bypass.
resource "cloudflare_zero_trust_access_policy" "freshrss_site" {
  count      = var.freshrss_site_service_token_id == "" ? 0 : 1
  account_id = var.account_id
  decision   = "non_identity"
  include = [
    {
      service_token = {
        token_id = var.freshrss_site_service_token_id
      }
    },
  ]
  name = "freshrss-site-service-auth"

  lifecycle {
    prevent_destroy = true
  }
}

# nabla-site-alban's support chat reaches Open WebUI's API from Vercel with its own
# service token (SUPPORT_CF_ACCESS_CLIENT_ID/SECRET). The token is created outside
# OpenTofu so its secret never lands in the state; only its id is declared here.
resource "cloudflare_zero_trust_access_policy" "site_support" {
  count      = var.site_support_service_token_id == "" ? 0 : 1
  account_id = var.account_id
  decision   = "non_identity"
  include = [
    {
      service_token = {
        token_id = var.site_support_service_token_id
      }
    },
  ]
  name = "site-support-service-auth"

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_zero_trust_access_application" "freshrss" {
  account_id           = var.account_id
  app_launcher_visible = true
  destinations = [
    {
      type = "public"
      uri  = "freshrss.albandrieu.com"
    },
  ]
  domain = "freshrss.albandrieu.com"
  name   = "freshrss"
  policies = concat(
    [
      {
        id         = local.access_policy_nabla_id
        precedence = 1
      },
      {
        id         = local.access_policy_fastapi_sample_monitor_id
        precedence = 2
      },
    ],
    [
      for policy in cloudflare_zero_trust_access_policy.freshrss_site : {
        id         = policy.id
        precedence = 3
      }
    ],
  )
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# GitHub Actions CI calls the Plumber API with the fastapi-sample monitor token.
resource "cloudflare_zero_trust_access_application" "plumber_api" {
  account_id           = var.account_id
  app_launcher_visible = false
  destinations = [
    {
      type = "public"
      uri  = "plumber-api-albandrieu.albandrieu.com"
    },
  ]
  domain = "plumber-api-albandrieu.albandrieu.com"
  name   = "plumber-api"
  policies = [
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
    {
      id         = local.access_policy_fastapi_sample_monitor_id
      precedence = 2
    },
  ]
  session_duration = "24h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# GitHub cannot supply interactive Access credentials for webhook delivery.
# Enable ONLY after the signed receiver and exact path/method/IP WAF have been
# accepted. No change to hostname-wide policies, /api, or the legacy alias.
resource "cloudflare_zero_trust_access_application" "fastapi_github_webhook" {
  count                = var.fastapi_github_webhook_edge_ready ? 1 : 0
  account_id           = var.account_id
  app_launcher_visible = false
  destinations = [{
    type = "public"
    uri  = "fastapi-sample.albandrieu.com/webhooks/github"
  }]
  domain = "fastapi-sample.albandrieu.com/webhooks/github"
  name   = "fastapi-github-webhook"
  policies = [{
    id         = local.access_policy_everyone_bypass_id
    precedence = 1
  }]
  type = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}

# TrueNAS administration must be gated by Access identity; local login remains.
resource "cloudflare_zero_trust_access_application" "truenas_admin" {
  account_id           = var.account_id
  app_launcher_visible = true
  destinations = [
    {
      type = "public"
      uri  = "truenas.albandrieu.com"
    },
  ]
  domain = "truenas.albandrieu.com"
  name   = "truenas-admin"
  policies = [
    {
      id         = local.access_policy_nabla_id
      precedence = 1
    },
  ]
  session_duration = "8h"
  type             = "self_hosted"

  lifecycle {
    prevent_destroy = true
  }
}
