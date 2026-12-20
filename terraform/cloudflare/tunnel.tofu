# Replaces the WHOLE ingress of the shared tunnel: a route missing here is
# deleted at apply. Keep every hostname and the final http_status:404 rule.

locals {
  # Every public hostname route of the shared tunnel. dns.tofu derives the
  # proxied CNAME of each route from this list, so a route and its DNS record
  # are always added or removed together.
  tunnel_ingress = [
    {
      hostname = "heimdall.albandrieu.com"
      origin_request = {
        access        = local.access_jwt["heimdall.albandrieu.com"]
        no_tls_verify = true
      }
      service = "https://172.17.0.24:30120"
    },
    # TrueNAS administration: Access-protected public 443 to HTTPS LAN 7000.
    # Keep origin certificate verification and the TrueNAS hostname for SNI.
    {
      hostname = "truenas.albandrieu.com"
      origin_request = {
        access             = local.access_jwt["truenas.albandrieu.com"]
        origin_server_name = "truenas.albandrieu.com"
      }
      service = "https://172.17.0.24:7000"
    },
    {
      hostname       = "prometheus.albandrieu.com"
      origin_request = { access = local.access_jwt["prometheus.albandrieu.com"] }
      service        = "http://172.17.0.24:9090"
    },
    {
      hostname       = "scrutiny.albandrieu.com"
      origin_request = { access = local.access_jwt["scrutiny.albandrieu.com"] }
      service        = "http://172.17.0.24:31054"
    },
    {
      hostname       = "ittools.albandrieu.com"
      origin_request = { access = local.access_jwt["ittools.albandrieu.com"] }
      service        = "http://172.17.0.24:30063"
    },
    {
      hostname       = "uptime-kuma.albandrieu.com"
      origin_request = { access = local.access_jwt["uptime-kuma.albandrieu.com"] }
      service        = "http://172.17.0.24:31050"
    },
    {
      hostname       = "2fauth.albandrieu.com"
      origin_request = { access = local.access_jwt["2fauth.albandrieu.com"] }
      service        = "http://172.17.0.24:30081"
    },
    {
      hostname       = "n8n.albandrieu.com"
      origin_request = {}
      service        = "http://172.17.0.24:30109"
    },
    {
      hostname       = "grafana.albandrieu.com"
      origin_request = { access = local.access_jwt["grafana.albandrieu.com"] }
      service        = "http://172.17.0.24:30037"
    },
    # Keycloak: publish only the production endpoints recommended by
    # https://www.keycloak.org/server/reverseproxy (OIDC realms, assets,
    # discovery). /admin/, /metrics, /health and the root stay internal.
    # The master realm is administration-only: it is refused first
    # (rules are evaluated top to bottom, the first match wins).
    {
      hostname       = "keycloak.albandrieu.com"
      path           = "^/realms/master(/|$)"
      origin_request = {}
      service        = "http_status:404"
    },
    # Keycloak runs on Talos (taloscp01, NodePort 30238, externalTrafficPolicy
    # Local). Only the application realm nabla and its assets are published,
    # matching the keycloak-oidc Access bypass (/realms/nabla, /resources):
    # OIDC endpoints, login page, device flow and the IdP broker callbacks.
    {
      hostname       = "keycloak.albandrieu.com"
      path           = "^/(realms/nabla|resources)/"
      origin_request = {}
      service        = "http://172.17.0.50:30238"
    },
    {
      hostname       = "keycloak.albandrieu.com"
      origin_request = {}
      service        = "http_status:404"
    },
    {
      hostname       = "homarr.albandrieu.com"
      origin_request = { access = local.access_jwt["homarr.albandrieu.com"] }
      service        = "http://172.17.0.24:30100"
    },
    {
      hostname       = "gatus.albandrieu.com"
      origin_request = { access = local.access_jwt["gatus.albandrieu.com"] }
      service        = "http://172.17.0.24:8085"
    },
    {
      hostname       = "affine.albandrieu.com"
      origin_request = { access = local.access_jwt["affine.albandrieu.com"] }
      service        = "http://172.17.0.24:30169"
    },
    {
      hostname       = "karakeep.albandrieu.com"
      origin_request = { access = local.access_jwt["karakeep.albandrieu.com"] }
      service        = "http://172.17.0.24:30147"
    },
    {
      hostname       = "immich.albandrieu.com"
      origin_request = { access = local.access_jwt["immich.albandrieu.com"] }
      service        = "http://172.17.0.24:30041"
    },
    {
      hostname       = "ha.albandrieu.com"
      origin_request = { access = local.access_jwt["ha.albandrieu.com"] }
      # HAOS VM since 2026-12-04 (H19, owner decision 2026-12-19); the stopped
      # Compose App on :30103 is kept for rollback only.
      service = "http://172.17.0.19:8123"
    },
    {
      hostname       = "searxng.albandrieu.com"
      origin_request = { access = local.access_jwt["searxng.albandrieu.com"] }
      service        = "http://172.17.0.24:30053"
    },
    {
      hostname       = "openwebui.albandrieu.com"
      origin_request = { access = local.access_jwt["openwebui.albandrieu.com"] }
      service        = "http://172.17.0.24:31028"
    },
    {
      hostname       = "freshrss.albandrieu.com"
      origin_request = { access = local.access_jwt["freshrss.albandrieu.com"] }
      service        = "http://172.17.0.24:30108"
    },
    {
      hostname       = "reactive.albandrieu.com"
      origin_request = { access = local.access_jwt["reactive.albandrieu.com"] }
      service        = "http://172.17.0.24:30393"
    },
    {
      hostname       = "plumber-api-albandrieu.albandrieu.com"
      origin_request = { access = local.access_jwt["plumber-api-albandrieu.albandrieu.com"] }
      service        = "http://172.17.0.24:31071"
    },
    {
      hostname       = "nginx.albandrieu.com"
      origin_request = { access = local.access_jwt["nginx.albandrieu.com"] }
      service        = "http://172.17.0.24:8099"
    },
    {
      hostname       = "code.albandrieu.com"
      origin_request = { access = local.access_jwt["code.albandrieu.com"] }
      service        = "http://172.17.0.24:8443"
    },
    {
      hostname       = "cadvisor.albandrieu.com"
      origin_request = { access = local.access_jwt["cadvisor.albandrieu.com"] }
      service        = "http://172.17.0.24:8089"
    },
    {
      hostname       = "npmplus.albandrieu.com"
      origin_request = { access = local.access_jwt["npmplus.albandrieu.com"] }
      service        = "https://172.17.0.24:30359"
    },
    {
      hostname = "nexus.albandrieu.com"
      # Same canary pattern as fastapi-sample: SNI verifies the nexus.int certificate,
      # Host selects the nexus-public router (CrowdSec bouncer) in Traefik.
      origin_request = {
        access             = local.access_jwt["nexus.albandrieu.com"]
        origin_server_name = var.nexus_tunnel_via_traefik ? "nexus.int.albandrieu.com" : null
        http_host_header   = var.nexus_tunnel_via_traefik ? "nexus.albandrieu.com" : null
      }
      service = var.nexus_tunnel_via_traefik ? "https://traefik:443" : "http://172.17.0.24:8081"
    },
    {
      hostname       = "npm.albandrieu.com"
      origin_request = { access = local.access_jwt["npm.albandrieu.com"] }
      service        = "http://172.17.0.24:30020"
    },
    {
      hostname       = "ddns-updater.albandrieu.com"
      origin_request = { access = local.access_jwt["ddns-updater.albandrieu.com"] }
      service        = "http://172.17.0.24:8000"
    },
    {
      hostname       = "minio.albandrieu.com"
      origin_request = { access = local.access_jwt["minio.albandrieu.com"] }
      service        = "http://172.17.0.24:9091"
    },
    {
      hostname       = "langfuse.albandrieu.com"
      origin_request = { access = local.access_jwt["langfuse.albandrieu.com"] }
      service        = "http://172.17.0.24:3000"
    },
    {
      hostname       = "clickhouse.albandrieu.com"
      origin_request = { access = local.access_jwt["clickhouse.albandrieu.com"] }
      service        = "http://172.17.0.24:8123"
    },
    {
      hostname       = "languagetool.albandrieu.com"
      origin_request = { access = local.access_jwt["languagetool.albandrieu.com"] }
      service        = "http://172.17.0.24:8010"
    },
    {
      hostname       = "vaultwarden.albandrieu.com"
      origin_request = {}
      service        = "http://172.17.0.24:30032"
    },
    {
      hostname       = "open-webui.albandrieu.com"
      origin_request = { access = local.access_jwt["open-webui.albandrieu.com"] }
      service        = "http://172.17.0.24:31028"
    },
    {
      hostname = "fastapi-sample.albandrieu.com"
      # Opt-in canary; unchanged direct origin by default. SNI verifies the
      # verified private Traefik wildcard certificate while Host selects public router.
      # "traefik" resolves on cloudflared's own network (Traefik joins
      # ix-cloudflared_default), so Traefik sees cloudflared as the socket peer.
      origin_request = {
        origin_server_name = var.fastapi_sample_tunnel_via_traefik ? "traefik.int.albandrieu.com" : null
        http_host_header   = var.fastapi_sample_tunnel_via_traefik ? "fastapi-sample.albandrieu.com" : null
      }
      service = var.fastapi_sample_tunnel_via_traefik ? "https://traefik:443" : "http://172.17.0.24:8091"
    },
    {
      hostname       = "openrag.albandrieu.com"
      origin_request = { access = local.access_jwt["openrag.albandrieu.com"] }
      service        = "http://172.17.0.24:31060"
    },
    # Garage WebUI, not the S3 API (:3900), which must stay on s3.int (LAN).
    {
      hostname       = "garage.albandrieu.com"
      origin_request = { access = local.access_jwt["garage.albandrieu.com"] }
      service        = "http://172.17.0.24:3909"
    },
    # Honeypot: direct :31090 remains the default, including the address
    # harvester on /. Switch to Traefik ONLY after peer-IP, TLS, AppSec, Docker
    # and access-log acceptance (honeypot runbook). Access stays Everyone bypass.
    # CNAME publishing is a separate import-first DNS plan, not a tunnel apply.
    {
      hostname = "login.albandrieu.com"
      origin_request = {
        origin_server_name = var.honeypot_tunnel_via_traefik ? "traefik.int.albandrieu.com" : null
        http_host_header   = var.honeypot_tunnel_via_traefik ? "login.albandrieu.com" : null
      }
      service = var.honeypot_tunnel_via_traefik ? "https://traefik:443" : "http://172.17.0.24:31090"
    },
    # Joplin Server (10/11): sync clients cannot complete an interactive
    # Access login, so this route relies on Joplin's own authentication, behind
    # an "Everyone bypass" Access app. No Joplin App runs yet (H08): until it
    # does, refuse at the edge so whatever binds :22300 is never published
    # unauthenticated. Restore http://172.17.0.24:22300 in the H08 deploy PR.
    {
      hostname       = "joplin.albandrieu.com"
      origin_request = {}
      service        = "http_status:404"
    },
    {
      service = "http_status:404"
    },
  ]
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "homelab" {
  account_id = var.account_id
  config = {
    ingress = local.tunnel_ingress
  }
  source    = "cloudflare"
  tunnel_id = var.tunnel_id

  # Access must protect a hostname before the tunnel routes it.
  depends_on = [
    cloudflare_zero_trust_access_application.fastapi_sample,
    cloudflare_zero_trust_access_application.fastapi_sample_api,
    cloudflare_zero_trust_access_application.honeypot_login,
    cloudflare_zero_trust_access_application.truenas_admin,
  ]

  lifecycle {
    prevent_destroy = true
  }
}
