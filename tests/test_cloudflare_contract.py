"""Offline contracts for the import-first Cloudflare OpenTofu unit."""

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
TF = ROOT / "terraform/cloudflare"
CAPTURE = ROOT / "scripts/cloudflare/capture-homelab-tofu.sh"


def module_source() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(TF.glob("*.tofu")))


class CloudflareContract(unittest.TestCase):
    def test_provider_is_pinned_and_token_stays_in_environment(self):
        source = module_source()
        self.assertRegex(source, r'version\s*=\s*"= 5\.\d+\.\d+"')
        self.assertIn('provider "cloudflare" {}', source)
        self.assertNotRegex(source, r"(?i)\b(api_token|api_key)\s*=")

    def test_access_application_names_are_the_kebab_case_resource_names(self):
        # One naming rule for every Access application shown in the dashboard.
        source = module_source()
        blocks = re.findall(
            r'^resource "cloudflare_zero_trust_access_application" "(\w+)" \{\n(.*?)^\}',
            source,
            flags=re.S | re.M,
        )
        self.assertGreaterEqual(len(blocks), 14)
        for resource, body in blocks:
            with self.subTest(resource=resource):
                if "for_each" in body:
                    # A for_each app takes its name from the map key, checked below.
                    self.assertRegex(body, r"\n  name\s+= each\.key\n")
                    continue
                self.assertEqual(re.search(r'\n  name\s+= "([^"]+)"', body)[1], resource.replace("_", "-"))
        route_keys = re.findall(r'^    "([^"]+)" = \{$', source, flags=re.M)
        self.assertTrue(route_keys)
        for key in route_keys:
            self.assertRegex(key, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_every_resource_is_imported_first(self):
        imports = (TF / "imports.tofu").read_text(encoding="utf-8")
        expected = {
            "cloudflare_zero_trust_tunnel_cloudflared_config.homelab":
                '"${var.account_id}/${var.tunnel_id}"',
            "cloudflare_dns_record.fastapi_sample":
                '"${var.zone_id}/${var.fastapi_sample_dns_record_id}"',
            "cloudflare_zero_trust_access_application.fastapi_sample":
                '"accounts/${var.account_id}/${var.fastapi_sample_access_application_id}"',
            "cloudflare_zero_trust_access_application.fastapi_sample_api":
                '"accounts/${var.account_id}/${var.fastapi_sample_api_access_application_id}"',
        }
        for address, import_id in expected.items():
            self.assertRegex(
                imports,
                rf"to = {re.escape(address)}\n\s*id = {re.escape(import_id)}",
            )
        # Resources that never existed in the dashboard: created by the module, never imported.
        created = {
            f"cloudflare_zero_trust_access_application.{name}"
            for name in (
                "keycloak_oidc", "joplin", "vaultwarden_admin",
                "affine", "freshrss", "plumber_api", "immich", "ha", "famp_albandrieu",
                "fastapi_github_webhook", "honeypot_login", "truenas_admin", "mta_sts",
            )
        } | {"cloudflare_zero_trust_access_policy.freshrss_site",
             "cloudflare_zero_trust_access_policy.zap_dast",
             "cloudflare_zero_trust_access_policy.site_support",
             "cloudflare_zero_trust_access_policy.guest",
             "cloudflare_dns_record.mail_tls_rpt", "cloudflare_dns_record.mail_mta_sts",
             "cloudflare_workers_script.mta_sts", "cloudflare_workers_custom_domain.mta_sts",
             "cloudflare_ruleset.mta_sts_config",
             "cloudflare_dns_record.dmarc_report_authorization",
             "cloudflare_dns_record.no_mail_mx", "cloudflare_dns_record.no_mail_spf"}
        resources = re.findall(r'resource "(\w+)" "(\w+)"', module_source())
        for kind, name in resources:
            if f"{kind}.{name}" in {"cloudflare_dns_record.home", "cloudflare_dns_record.mail_spf",
                                    "cloudflare_dns_record.mail_dmarc", "cloudflare_dns_record.mail_dkim",
                                    "cloudflare_zero_trust_access_application.route"}:
                self.assertIn(f"to       = {kind}.{name}[each.key]", imports)
                continue
            if f"{kind}.{name}" == "cloudflare_zone_setting.crypto_edge":
                # Import for_each colocalisé dans crypto-edge.tofu (#617), pas dans imports.tofu.
                self.assertIn(f"to       = {kind}.{name}[each.key]", module_source())
                self.assertNotIn(f"to = {kind}.{name}\n", imports)
                continue
            if f"{kind}.{name}" in created:
                self.assertNotIn(f"to = {kind}.{name}\n", imports)
                continue
            self.assertIn(f"to = {kind}.{name}\n", imports)

    def test_visitor_ip_reaches_the_origins(self):
        # "remove_visitor_ip_headers" made the honeypot report the Docker gateway
        # for every visitor and blinds CrowdSec, which decides on Cf-Connecting-Ip.
        source = (TF / "managed-transforms.tofu").read_text(encoding="utf-8")
        self.assertIn('resource "cloudflare_managed_transforms" "albandrieu"', source)
        self.assertNotIn("remove_visitor_ip_headers", source.split("resource ", 1)[1])
        self.assertIn('{ id = "add_security_headers", enabled = true }', source)
        imports = (TF / "imports.tofu").read_text(encoding="utf-8")
        self.assertRegex(imports, r"to = cloudflare_managed_transforms\.albandrieu\n\s*id = var\.zone_id")

    def test_zap_token_is_shared_by_scanned_apps_only(self):
        # ZAP has its own revocable identity, separate from the monitor token,
        # and its secret never enters the state (owner-created token, id only).
        # famp_albandrieu: Nuclei door scan behind Access (owner decision 11/12/2026).
        source = (TF / "access.tofu").read_text(encoding="utf-8")
        self.assertNotIn("cloudflare_zero_trust_access_service_token", module_source())
        self.assertIn('name = "zap-dast-service-auth"', source)
        self.assertIn('count      = var.zap_dast_service_token_id == "" ? 0 : 1', source)
        attached = re.findall(
            r'resource "cloudflare_zero_trust_access_application" "(\w+)"(?:(?!\nresource ).)*?'
            r"local\.zap_dast_policies",
            source,
            re.S,
        )
        self.assertEqual(attached, ["fastapi_sample", "fastapi_sample_api", "famp_albandrieu"])

    def test_bot_fight_mode_stays_off(self):
        # Owner decision (27/11/2026): on the Free plan Bot Fight Mode cannot be skipped and it
        # challenged the site support chat calling Open WebUI from Vercel (AWS) with a 403.
        source = (TF / "bot-management.tofu").read_text(encoding="utf-8")
        self.assertIn("fight_mode = false", source)
        imports = (TF / "imports.tofu").read_text(encoding="utf-8")
        self.assertRegex(imports, r"to = cloudflare_bot_management\.albandrieu\n\s*id = var\.zone_id")

    def test_mta_sts_is_testing_and_served_by_a_static_worker(self):
        # Owner decision (20/11/2026): testing first, enforce after clean TLS-RPT reports.
        mail = (TF / "mail.tofu").read_text(encoding="utf-8")
        self.assertIn('["version: STSv1", "mode: testing"]', mail)
        self.assertIn('["max_age: 86400", ""]', mail)
        self.assertIn('"albandrieu.com"   = ["aspmx.l.google.com", "*.aspmx.l.google.com", '
                      '"smtp.google.com"]', mail)
        self.assertIn('"heoko.com"        = ["smtp.google.com"]', mail)
        self.assertIn("depends_on = [cloudflare_workers_custom_domain.mta_sts]", mail)
        worker = (TF / "mta-sts-worker.js.tftpl").read_text(encoding="utf-8")
        self.assertEqual(worker.count("fetch("), 1)  # the handler only: no outbound call

    def test_the_twenty_zones_follow_the_mail_scan_scope(self):
        # Owner decision (20/11/2026): harden every zone of the account through OpenTofu.
        mail = (TF / "mail.tofu").read_text(encoding="utf-8")
        ids = (TF / "mail-record-ids.auto.tfvars").read_text(encoding="utf-8")
        rows = json.loads((ROOT / "config/security/public-mail-domains.json").read_text())["domains"]
        names = {row["name"] for row in rows}
        no_mail = {row["name"] for row in rows if row["mail_use"] == "no-mail"}

        def keys(text, block):
            return set(re.findall(r'"([a-z0-9.-]+)"\s*=', text.split(block, 1)[1].split("}", 1)[0]))
        self.assertEqual(keys(ids, "mail_zone_ids = {") | {"albandrieu.com", "albanandrieu.com"},
                         names)
        listed = mail.split("no_mail_domains = toset([", 1)[1].split("])", 1)[0]
        self.assertEqual(set(re.findall(r'"([a-z0-9.-]+)"', listed)), no_mail)
        # Every zone with mail gets MTA-STS and an explicit DMARC; the others a
        # generated DMARC reject, a null MX and SPF -all.
        self.assertEqual(keys(mail, "mta_sts_mx = {"), names - no_mail)
        explicit = set(re.findall(r'^\s*"([a-z0-9.-]+)"\s*=\s*"v=DMARC1', mail, re.M))
        self.assertEqual(explicit, names - no_mail)
        self.assertEqual(keys(ids, "mail_dmarc_record_ids = {"),
                         set(re.findall(r'"([a-z0-9.-]+)"', mail.split("dmarc_existing = [", 1)[1]
                                                                .split("]", 1)[0])))
        dmarc = re.findall(r'"v=DMARC1;\s*p=[^"\n]*"', mail)  # policies, not authorizations
        self.assertEqual(len(dmarc), 1 + len(names - no_mail))  # generated + explicit
        for record in dmarc:
            self.assertIn("rua=mailto:", record)
            self.assertIn("mailto:${local.report_mailbox}", record)
        self.assertIn('report_mailbox = "openclaw@albandrieu.com"', mail)
        self.assertIn('content = "\\"v=TLSRPTv1; rua=mailto:${local.report_mailbox}\\""', mail)
        self.assertIn('content  = "."\n  priority = 0', mail)  # RFC 7505 null MX
        self.assertIn('content = "\\"v=spf1 -all\\""', mail)
        # Owner decision (23/11/2026): quarantine at least, every Google zone hard-fails SPF.
        self.assertFalse([record for record in dmarc if "p=none" in record])
        # Google DKIM: selector google, no line feed inside the tag list.
        self.assertIn('name    = "google._domainkey.${each.key}"', mail)
        self.assertEqual(len(re.findall(r'"\\"v=DKIM1; k=rsa; p=[A-Za-z0-9+/]+\\" \\"[A-Za-z0-9+/=]+\\""', mail)), 2)
        self.assertEqual(set(re.findall(r'^\s*"([a-z0-9.-]+)"\s*= { spf_ttl', mail, re.M)), names - no_mail)

    def test_bypassed_joplin_route_is_refused_until_its_app_runs(self):
        # The joplin Access app is "Everyone bypass"; with no Joplin App behind
        # :22300 (H08), any listener there would be public without auth.
        tunnel = (TF / "tunnel.tofu").read_text(encoding="utf-8")
        route = re.search(
            r'hostname\s*=\s*"joplin\.albandrieu\.com".*?service\s*=\s*"([^"]*)"',
            tunnel, re.S,
        )
        self.assertIsNotNone(route)
        self.assertEqual(route.group(1), "http_status:404")

    def test_bypassed_honeypot_route_reaches_only_the_honeypot_app(self):
        # Owner decision, 20/11/2026: the trap is public behind "Everyone bypass".
        # The route targets the published port of the honeypot App (running on
        # TrueNAS since 21/11/2026), nothing else.
        tunnel = (TF / "tunnel.tofu").read_text(encoding="utf-8")
        route = tunnel.split('hostname = "login.albandrieu.com"', 1)[1].split("},", 1)[0]
        self.assertIn(
            'service = var.honeypot_tunnel_via_traefik ? "https://traefik:443" : "http://172.17.0.24:31090"',
            route,
        )
        self.assertNotIn("no_tls_verify", route)
        opts = (TF / "variables.tofu").read_text(encoding="utf-8")
        self.assertIn('variable "honeypot_tunnel_via_traefik"', opts)
        # Décision propriétaire 19/12/2026 : le trafic passe par Traefik (AppSec + rate limit).
        self.assertIn("default     = true", opts.split('variable "honeypot_tunnel_via_traefik"', 1)[1].split("}", 1)[0])
        self.assertIn('origin_server_name = var.honeypot_tunnel_via_traefik ? "traefik.int.albandrieu.com" : null', route)
        self.assertNotIn('"honeypot-albandrieu.albandrieu.com"', tunnel)
        access = (TF / "access.tofu").read_text(encoding="utf-8")
        block = access.split('"honeypot_login"', 1)[1].split("\nresource ", 1)[0]
        self.assertIn("access_policy_everyone_bypass_id", block)
        self.assertIn("app_launcher_visible = false", block)
        self.assertIn("cloudflare_zero_trust_access_application.honeypot_login", tunnel)

    def test_free_ptr_forward_a_requires_safe_import_or_verified_creation(self):
        dns = (TF / "dns.tofu").read_text(encoding="utf-8")
        variables = (TF / "variables.tofu").read_text(encoding="utf-8")
        imports = (TF / "imports.tofu").read_text(encoding="utf-8")
        self.assertIn('resource "cloudflare_dns_record" "home"', dns)
        self.assertIn('"home.albandrieu.com" = "82.66.4.247"', dns)
        self.assertIn('type                    = "A"', dns)
        self.assertIn("proxied                 = false", dns)
        self.assertIn("for_each = local.home_dns_a_enabled", dns)
        self.assertIn('home_dns_a_record_id != "" || var.home_dns_a_create_approved', dns)
        self.assertIn('default     = ""', variables)
        self.assertIn("default     = false", variables)
        self.assertIn('for_each = var.home_dns_a_record_id != ""', imports)
        self.assertIn("prevent_destroy = true", dns)
        self.assertIn("local.tunnel_hostnames", dns)
        self.assertIn("local.workstation_tunnel_hostnames", dns)

    def test_postgres_is_not_published(self):
        # Internal-only since 2026-11-10; its CNAME was destroyed on 2026-11-11.
        source = module_source()
        self.assertNotIn('hostname       = "postgres.albandrieu.com"', source)
        self.assertNotIn("tcp://172.17.0.24:5432", source)
        ids = (ROOT / "terraform/cloudflare/dns-record-ids.auto.tfvars").read_text()
        self.assertNotIn("postgres.albandrieu.com", ids)

    def test_declared_resources_cannot_be_destroyed(self):
        source = module_source()
        self.assertEqual(
            len(re.findall(r'^resource "', source, re.MULTILINE)),
            source.count("prevent_destroy = true"),
        )

    def test_mta_sts_bypass_covers_only_the_policy_path_of_every_worker_domain(self):
        # Default-Deny answered 1050 instead of the MTA-STS Worker (CI 30/11-07/12).
        access = (TF / "access.tofu").read_text(encoding="utf-8")
        block = access.split('"cloudflare_zero_trust_access_application" "mta_sts"', 1)[1].split("\nresource ", 1)[0]
        self.assertIn("access_policy_everyone_bypass_id", block)
        self.assertIn("for domain in sort(keys(local.mta_sts_mx))", block)
        self.assertIn('uri  = "mta-sts.${domain}/.well-known/mta-sts.txt"', block)
        self.assertNotRegex(block, r'uri\s+= "mta-sts\.\$\{domain\}"\n')
        self.assertNotIn("local.access_policy_nabla_id", block)
        mail = (TF / "mail.tofu").read_text(encoding="utf-8")
        self.assertIn("for_each = local.mta_sts_mx", mail.split('"cloudflare_workers_custom_domain" "mta_sts"', 1)[1])

    def test_mta_sts_config_rule_relaxes_only_the_policy_path(self):
        # Browser Integrity Check answered 1010 to Python MTA-STS fetchers (07/12).
        mail = (TF / "mail.tofu").read_text(encoding="utf-8")
        block = mail.split('"cloudflare_ruleset" "mta_sts_config"', 1)[1].split("\nresource ", 1)[0]
        self.assertIn("for_each = local.mta_sts_mx", block)
        self.assertIn('phase       = "http_config_settings"', block)
        self.assertIn('http.request.uri.path eq \\"/.well-known/mta-sts.txt\\"', block)
        self.assertIn('http.host eq \\"mta-sts.${each.key}\\"', block)
        self.assertEqual(block.count("expression"), 1)
        self.assertIn("bic            = false", block)

    def test_keycloak_bypass_never_covers_the_master_realm(self):
        source = (TF / "access.tofu").read_text(encoding="utf-8")
        block = source.split('"keycloak_oidc"', 1)[1].split("\nresource ", 1)[0]
        self.assertIn("access_policy_everyone_bypass_id", block)
        self.assertNotRegex(block, r'uri\s*=\s*"keycloak\.albandrieu\.com(/realms/master)?/?"')

    def test_terragrunt_inherits_private_garage_state(self):
        source = (ROOT / "infrastructure/cloudflare/terragrunt.hcl").read_text()
        self.assertIn('include "root"', source)
        self.assertIn('find_in_parent_folders("terraform/cloudflare")', source)
        self.assertFalse(re.search(r"(?i)(token|password|secret)\s*=", source))

    def test_capture_is_read_only_and_hides_the_token(self):
        script = CAPTURE.read_text(encoding="utf-8")
        self.assertNotRegex(script, r"(?i)-X\b|--request|\b(POST|PUT|PATCH|DELETE)\b")
        self.assertNotRegex(script, r"(?m)^\s*tofu\b.*\b(apply|import|state)\b")
        self.assertIn("-H @-", script)
        self.assertIn("-generate-config-out=generated.tofu", script)
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/terraform/cloudflare/generated.tofu", gitignore)


    def test_fastapi_api_access_app_keeps_zap_but_not_the_monitor_token(self) -> None:
        # /api est une application Access distincte : elle garde la politique ZAP DAST
        # (sinon 302 sur /api), mais plus le jeton monitor partagé (décision du 13/12/2026).
        text = (ROOT / "terraform/cloudflare/access.tofu").read_text(encoding="utf-8")
        def block(resource):
            return text.split(f'resource "cloudflare_zero_trust_access_application" "{resource}"', 1)[1].split("\nresource ", 1)[0]
        api = block("fastapi_sample_api")
        self.assertEqual(re.findall(r"id\s*=\s*local\.(access_policy_\w+)", api), ["access_policy_nabla_id"])
        self.assertIn("local.zap_dast_policies", api)
        self.assertIn("local.access_policy_fastapi_sample_monitor_id", block("fastapi_sample"))

def test_zone_ratelimit_covers_honeypot_login_without_second_rule():
    # Plan Free : une seule règle de débit, partagée avec la vérification des identifiants fuités.
    text = (TF / "ratelimit.tofu").read_text(encoding="utf-8")
    assert 'phase   = "http_ratelimit"' in text
    assert text.count("description =") == 1
    assert 'or (http.host eq \\"login.albandrieu.com\\")' in text
    assert 'action      = "block"' in text
    assert "prevent_destroy = true" in text


if __name__ == "__main__":
    unittest.main()
