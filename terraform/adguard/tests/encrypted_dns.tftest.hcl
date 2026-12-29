# Offline contract (mocked provider, no API call):
#   tofu -chdir=terraform/adguard init -backend=false
#   tofu -chdir=terraform/adguard test
mock_provider "adguard" {}

run "only_encrypts" {
  command = plan

  assert {
    condition     = adguard_config.dns.dns.fallback_dns == null
    error_message = "a fallback resolver would leak queries in clear"
  }
  assert {
    condition     = !adguard_config.dns.filtering.enabled && !adguard_config.dns.dns.protection_enabled
    error_message = "filtering belongs to Pi-hole"
  }
}

run "refuses_a_plain_upstream" {
  command = plan
  variables {
    upstream_dns = ["https://cloudflare-dns.com/dns-query", "1.1.1.1"]
  }
  expect_failures = [var.upstream_dns]
}
