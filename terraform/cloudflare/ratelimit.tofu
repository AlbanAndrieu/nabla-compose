# Entrée http_ratelimit de la zone albandrieu.com, importée telle quelle (imports.tofu)
# (créée dans le tableau de bord avec la règle « Leaked credential check »).
# Le plan Free n'accepte qu'une seule règle de limitation de débit : le
# honeypot login partage donc cette règle (décision propriétaire du 19/12/2026)
# plutôt que d'en créer une seconde. Traefik garde sa propre limite par IP
# (apps/honeypot/compose.yml) derrière le tunnel ; celle-ci coupe plus tôt, au bord.
resource "cloudflare_ruleset" "zone_ratelimit" {
  zone_id = var.zone_id
  name    = "default"
  kind    = "zone"
  phase   = "http_ratelimit"
  rules = [
    {
      ref         = "e3eaa52d3cbd4a46ac4f27edf0df9696"
      description = "Leaked credential check"
      expression  = "(cf.waf.credential_check.password_leaked) or (http.host eq \"login.albandrieu.com\")"
      action      = "block"
      enabled     = true
      ratelimit = {
        characteristics     = ["ip.src", "cf.colo.id"]
        period              = 10
        requests_per_period = 5
        mitigation_timeout  = 10
      }
    },
  ]

  lifecycle {
    prevent_destroy = true
  }
}
