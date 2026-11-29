# Replaces the whole live realm list: the list below must stay a copy of
# GET /service/rest/v1/security/realms/active plus the realms deliberately added.
# Live on 27/11/2026: NexusAuthenticatingRealm only. DockerToken added for N4 (29/11):
# lets anonymous docker clients get the bearer token the Docker v2 API requires.
resource "sonatyperepo_security_realms" "realms" {
  count = var.manage_realms ? 1 : 0

  active = [
    "NexusAuthenticatingRealm",
    "DockerToken",
  ]
}
