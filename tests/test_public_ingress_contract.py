from __future__ import annotations

import json
import unittest

import yaml
from pathlib import Path
from tests._catalog_state import route
from tests.compose_files import tracked_compose_files


ROOT = Path(__file__).parents[1]


class PublicIngressContractTests(unittest.TestCase):
    def test_keycloak_realm_has_no_retired_sample_int_redirect(self) -> None:
        # sample.int.albandrieu.com supprimé (21/12/2026, plus d'Unbound/pfSense) :
        # une redirection OIDC vers un nom non résolu ne doit pas rester autorisée.
        realm = (ROOT / "kubernetes" / "keycloak" / "config-cli" / "realms" / "nabla.yaml").read_text(encoding="utf-8")

        self.assertNotIn("sample.int.albandrieu.com", realm)
        self.assertIn("https://fastapi-sample.fastapicloud.dev/api/ui/session/keycloak/callback", realm)

    def test_sample_internal_traefik_host_is_retired(self) -> None:
        compose = (ROOT / "apps" / "sample" / "compose.yml").read_text(encoding="utf-8")

        self.assertIn("APP_DOMAIN: fastapi-sample.albandrieu.com", compose)
        self.assertIn('SENTRY_ENABLED: "true"', compose)
        self.assertIn("SENTRY_ENVIRONMENT: homelab", compose)
        self.assertIn('SENTRY_AI_INTEGRATIONS_ENABLED: "true"', compose)
        self.assertIn("FASTAPI_RUNTIME_MODE: homelab", compose)
        self.assertIn('PFSENSE_POSTURE_API_VERIFY_SSL: "true"', compose)
        self.assertIn('PFSENSE_SECURITY_API_VERIFY_SSL: "true"', compose)
        self.assertIn("name: sample-observer", compose)
        self.assertIn("external: true", compose)
        self.assertIn("gw_priority: 1", compose)
        self.assertNotIn("ipv4_address:", compose)
        self.assertNotIn("FASTAPI_SAMPLE_OBSERVER_SUBNET", compose)
        self.assertNotIn("Host(`sample.int.albandrieu.com`)", compose)
        self.assertNotIn("fastapi-sample.int.albandrieu.com", compose)
        self.assertEqual(compose.count("traefik.http.routers.fastapi-sample.rule="), 0)
        self.assertIn("traefik.http.routers.fastapi-sample-public.rule=", compose)
        self.assertIn(
            "traefik.http.services.fastapi-sample.loadbalancer.server.port=8080",
            compose,
        )

    def test_hello_uses_one_explicit_traefik_route(self) -> None:
        compose = yaml.safe_load(
            (ROOT / "apps" / "nginx" / "compose.yml").read_text(encoding="utf-8")
        )
        service = compose["services"]["nginx"]
        labels = dict(item.split("=", 1) for item in service["labels"])
        self.assertEqual(labels["traefik.enable"], "true")
        self.assertEqual(labels["traefik.docker.network"], "traefik_network")
        self.assertEqual(
            labels["traefik.http.routers.hello.rule"],
            "Host(`hello.int.albandrieu.com`)",
        )
        self.assertEqual(labels["traefik.http.routers.hello.entrypoints"], "websecure")
        self.assertEqual(labels["traefik.http.routers.hello.service"], "hello")
        self.assertEqual(
            labels["traefik.http.services.hello.loadbalancer.server.port"], "80"
        )
        self.assertTrue(compose["networks"]["traefik_network"]["external"])
        self.assertEqual(service["networks"], ["traefik_network"])
        self.assertNotIn("npmplus", str(service).lower())
        self.assertNotIn("nginx-proxy-manager", str(service).lower())

    def test_homelab_observer_keeps_appliance_probes_on_lan(self) -> None:
        compose = (ROOT / "apps" / "sample" / "compose.yml").read_text(encoding="utf-8")

        self.assertIn('"truenas.albandrieu.com:172.17.0.24"', compose)
        self.assertIn('"home.albandrieu.com:172.17.0.1"', compose)
        self.assertIn("FASTAPI_RUNTIME_MODE: homelab", compose)
        self.assertIn('SICKZ_INTERNAL_NETWORK: "true"', compose)
        self.assertIn('HOMELAB_INTERNAL_PROBES_ENABLED: "true"', compose)
        self.assertIn(
            "PYROSCOPE_SERVER_ADDRESS: http://172.17.0.24:4040",
            compose,
        )

    def test_sample_public_path_is_not_owned_by_autoxpose_or_traefik(self) -> None:
        compose = (ROOT / "apps" / "sample" / "compose.yml").read_text(encoding="utf-8")

        self.assertNotIn("autoxpose.", compose)
        self.assertNotIn("Host(`sample.albandrieu.com`)", compose)
        # The public Traefik router is the opt-in canary (H04/F17): AppSec must run first.
        self.assertIn("fastapi-sample-public.middlewares=crowdsec-appsec@file,", compose)

    def test_private_int_routes_do_not_enable_autoxpose(self) -> None:
        for compose_path in tracked_compose_files():
            compose = compose_path.read_text(encoding="utf-8")
            if ".int.albandrieu.com" not in compose:
                continue
            self.assertNotIn(
                "autoxpose.enable=",
                compose,
                f"{compose_path.relative_to(ROOT)} mixes private .int routing with AutoXpose",
            )

    def test_dococd_uses_shared_internal_docker_proxy(self) -> None:
        compose = (ROOT / "docker-compose-truenas.yml").read_text(encoding="utf-8")

        self.assertIn("DOCKER_HOST: tcp://docker-socket-proxy:2375", compose)
        self.assertNotIn("DOCKER_HOST: tcp://172.17.0.24:2375", compose)
        dococd = compose.split("  doco-cd:", 1)[1].split("\nnetworks:", 1)[0]
        self.assertIn("- intranet", dococd)

    def test_autoxpose_uses_shared_read_only_docker_proxy(self) -> None:
        compose = (ROOT / "apps" / "autoxpose" / "compose.yml").read_text(encoding="utf-8")

        self.assertIn("mostafawahied/autoxpose:0.6.0", compose)
        self.assertIn("DOCKER_HOST=tcp://docker-socket-proxy:2375", compose)
        self.assertIn("- intranet", compose)
        self.assertNotIn("/var/run/docker.sock:/var/run/docker.sock", compose)
        self.assertNotIn("172.17.0.24:2375", compose)

    def test_autoxpose_has_local_http_healthcheck(self) -> None:
        compose = (ROOT / "apps" / "autoxpose" / "compose.yml").read_text(
            encoding="utf-8"
        )

        self.assertIn("healthcheck:", compose)
        self.assertIn("http://127.0.0.1:3000/api/settings/status", compose)
        self.assertIn("response.ok ? 0 : 1", compose)

    def test_garage_exposure_contract_has_one_direct_and_two_tunnel_surfaces(self) -> None:
        s3 = route("garage", "s3.int.albandrieu.com")
        self.assertEqual(s3["visibility"], "lan")
        self.assertEqual(s3["gatewayRef"], "resource:default/truenas")
        webui = route("garage-webui", "garage.albandrieu.com")
        self.assertEqual(webui["visibility"], "public")
        self.assertEqual(webui["gatewayRef"], "resource:default/cloudflare-tunnel")
        self.assertTrue(webui["access"]["required"])
        # Aucune exposition WAN ni Cloudflare Tunnel n'est approuvée pour l'Admin API.
        admin = route("garage-admin", "garage-admin.albandrieu.com")
        self.assertEqual(admin["visibility"], "lan")
        self.assertNotEqual(admin["gatewayRef"], "resource:default/cloudflare-tunnel")

    def test_truenas_observer_preflight_is_read_only_and_allowlist_aware(self) -> None:
        security = ROOT / "scripts" / "security"
        shell = (security / "verify-truenas-observer-access.sh").read_text(encoding="utf-8")
        self.assertIn('<"${NABLA_SCRIPT_DIR}/truenas-observer-identity-probe.py"', shell)
        # The container-side identity probe lives in its own Python file.
        script = shell + (security / "truenas-observer-identity-probe.py").read_text(encoding="utf-8")

        self.assertIn("system.general.config", script)
        self.assertIn("system.general.get_ui_allowlist", script)
        self.assertIn("active TrueNAS ui_allowlist", script)
        self.assertIn("system.general.ui_restart", script)
        self.assertIn("ui_allowlist", script)
        self.assertIn("/32", script)
        self.assertIn(
            'EXPECTED_SOURCE_IP="${FASTAPI_SAMPLE_OBSERVER_IP:-}"',
            script,
        )
        self.assertIn("observer source IP drift", script)
        self.assertIn('NETWORK="${FASTAPI_SAMPLE_OBSERVER_NETWORK:-sample-observer}"', script)
        self.assertIn('LEGACY_SOURCE_IP="${FASTAPI_SAMPLE_LEGACY_OBSERVER_IP:-172.16.55.9}"', script)
        self.assertIn('FAILED_CANDIDATE_IP="${FASTAPI_SAMPLE_FAILED_OBSERVER_IP:-172.16.56.9}"', script)
        self.assertIn("com.nabla.observer-ip", script)
        self.assertIn("obsolete observer source", script)
        self.assertIn("TRUENAS_API_VERIFY_SSL must be true", script)
        self.assertIn("/code/.venv/bin/python", script)
        self.assertIn("TRUENAS_API_USERNAME", script)
        self.assertIn("TRUENAS_API_KEY", script)
        self.assertIn("adapter.system_version()", script)
        self.assertIn("adapter.list_apps()", script)
        self.assertIn('adapter._call("auth.me")', script)
        self.assertIn("TRUENAS_OBSERVER_EXPECTED_USERNAME", script)
        self.assertIn("fastapi_observer", script)
        self.assertIn("FULL_ADMIN", script)
        self.assertIn('"_WRITE" in role', script)
        self.assertIn("(list, tuple, set, frozenset)", script)
        self.assertIn('if isinstance(raw_roles, dict)', script)
        self.assertIn('{"APPS_READ", "VM_READ"} - roles', script)
        self.assertIn('adapter._call("vm.query")', script)
        self.assertIn('"taloscp01"', script)
        self.assertIn('"taloswk01"', script)
        self.assertIn('"taloswk02"', script)
        self.assertIn('scope = "broad_readonly" if "READONLY_ADMIN" in roles else "apps_vm_read"', script)
        self.assertIn("--compare-cloud", script)
        self.assertIn("https://fastapi-sample.fastapicloud.dev", script)
        self.assertIn("/api/homelab/status", script)
        self.assertIn('"${credential_mode}" != "dedicated_observer"', script)
        self.assertIn("catalogRevision", script)
        self.assertIn("/v2/version", script)
        self.assertIn("local FastAPI version", script)
        self.assertIn("cloud FastAPI version", script)
        self.assertIn("local catalogRevision", script)
        self.assertIn("cloud catalogRevision", script)
        self.assertIn("catalog-schema compatibility/cache state", script)
        self.assertIn("TrueNAS app inventory differs", script)
        self.assertIn('validate_status "TrueNAS-local FastAPI"', script)
        self.assertIn('validate_status "FastAPI Cloud"', script)
        self.assertIn("observer unhealthy: configured=", script)
        self.assertNotIn("system.general.update", script)
        self.assertNotIn("system.general.checkin", script)

    def test_sample_observer_network_preflight_avoids_overlaps(self) -> None:
        script = (
            ROOT / "scripts" / "truenas" / "prepare-sample-observer-network.sh"
        ).read_text(encoding="utf-8")

        self.assertIn("ipaddress.ip_network", script)
        self.assertIn(".overlaps(", script)
        self.assertIn("docker network inspect", script)
        self.assertIn("ip -j -4 route show table all", script)
        self.assertIn("--ip-range", script)
        self.assertIn("--aux-address", script)
        self.assertIn('--aux-address "reserve8=${RESERVE_8}"', script)
        self.assertIn("com.nabla.observer-contract", script)
        self.assertIn("--recreate", script)
        self.assertIn("com.nabla.observer-ip", script)
        self.assertNotIn("172.16.56.0/28", script)

    def test_sample_observer_allowlist_reconcile_is_explicit(self) -> None:
        script = (
            ROOT
            / "scripts"
            / "security"
            / "reconcile-truenas-observer-allowlist.sh"
        ).read_text(encoding="utf-8")

        self.assertIn("--check", script)
        self.assertIn("--apply", script)
        self.assertIn("com.nabla.observer-ip", script)
        self.assertIn('172.16.55.9/32', script)
        self.assertIn('172.16.56.9/32', script)
        self.assertIn("system.general.update", script)
        self.assertIn("system.general.get_ui_allowlist", script)
        self.assertIn("ui_restart_delay", script)
        self.assertIn("rollback_timeout", script)
        self.assertIn("system.general.ui_restart", script)
        self.assertIn("rollback remains armed", script)
        self.assertIn("system.general.checkin", script)

    def test_sample_acceptance_targets_truenas_and_cloudflare_access(self) -> None:
        script = (ROOT / "scripts" / "ingress" / "verify-sample-exposure.sh").read_text(
            encoding="utf-8"
        )

        self.assertIn('TRUENAS_HOST="${TRUENAS_HOST:-172.17.0.24}"', script)
        self.assertIn('INTERNAL_HOST="${INTERNAL_HOST:-traefik.int.albandrieu.com}"', script)
        self.assertIn(
            'LOCAL_HEALTH_URL="${LOCAL_HEALTH_URL:-http://${TRUENAS_HOST}:8091/health}"',
            script,
        )
        self.assertIn("non-blocking warning", script)
        # #436: no sample.int DNS, the retired pfSense is never queried; TLS check is opt-in.
        self.assertIn('CHECK_TRAEFIK_CANARY_TLS:-false', script)
        self.assertNotIn("PFSENSE_DNS", script)
        self.assertIn("CF-Access-Client-Id", script)
        self.assertIn("CF-Access-Client-Secret", script)
        self.assertIn("Cloudflare Access is enforcing authentication", script)
        self.assertIn("Cloudflare token response: HTTP", script)
        self.assertIn("verify a Service Auth policy includes this token", script)
        self.assertNotIn("AUTOXPOSE_URL", script)
        self.assertNotIn("EXPECTED_PUBLIC_IP", script)
        self.assertNotIn("pfSense/HAProxy", script)

    def test_legacy_cloudflare_companion_cannot_own_sample_dns(self) -> None:
        compose = (ROOT / "apps" / "traefik" / "compose.yml").read_text(encoding="utf-8")

        self.assertIn(
            "ghcr.io/tiredofit/docker-traefik-cloudflare-companion:7.4.0",
            compose,
        )
        self.assertIn(
            "DOMAIN1_EXCLUDED_SUB_DOMAINS=int,fastapi-sample,static,test,nexus,login,vaultwarden",
            compose,
        )
        self.assertNotIn("EXCLUDED_DOMAINS=", compose)

    def test_public_int_dns_audit_is_fail_closed(self) -> None:
        script = (ROOT / "scripts" / "security" / "audit-public-int-dns.sh").read_text(
            encoding="utf-8"
        )
        allowlist = (
            ROOT / "config" / "public-int-dns-exceptions.txt"
        ).read_text(encoding="utf-8")

        self.assertIn('endswith(".int.albandrieu.com")', script)
        self.assertIn("TEMPORARY-EXCEPTION", script)
        self.assertIn("UNEXPECTED", script)
        self.assertIn("exit 3", script)
        exceptions = {
            line.strip()
            for line in allowlist.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        # No public *.int exception remains (hello.int removed 17/12/2026, #254).
        self.assertEqual(exceptions, set())
        self.assertNotIn("*.s3.int.albandrieu.com", allowlist)
        self.assertNotIn("garage.int.albandrieu.com", allowlist)
        self.assertNotIn("garage-admin.int.albandrieu.com", allowlist)
        self.assertNotIn("ollama.int.albandrieu.com", allowlist)

    def test_garage_host_ports_are_lan_bound(self) -> None:
        compose_path = ROOT / "apps" / "garage" / "compose.yml"
        compose_text = compose_path.read_text(encoding="utf-8")
        compose = yaml.safe_load(compose_text)
        services = compose["services"]

        observed: dict[int, dict] = {}
        for service_name in ("garage", "webui"):
            for binding in services[service_name].get("ports", []):
                self.assertIsInstance(binding, dict)
                observed[int(binding["target"])] = binding

        for port in (3900, 3901, 3903, 3909):
            with self.subTest(port=port):
                binding = observed[port]
                self.assertEqual(binding["host_ip"], "172.17.0.24")
                self.assertEqual(str(binding["published"]), str(port))
                self.assertEqual(binding["protocol"], "tcp")

        self.assertEqual(
            services["webui"]["environment"]["API_BASE_URL"],
            "http://garage:3903",
        )
        self.assertEqual(
            services["webui"]["environment"]["S3_ENDPOINT_URL"],
            "http://garage:3900",
        )
        self.assertNotIn("garage-admin.int.albandrieu.com", compose_text)
        self.assertNotIn("traefik.http.routers.garage-admin", compose_text)
        self.assertNotIn("traefik.http.routers.garage-webui", compose_text)

    def test_garage_presentation_catalog_models_three_exposure_surfaces(self) -> None:
        self.assertEqual(route("garage", "s3.int.albandrieu.com")["backend"]["port"], 3900)
        self.assertEqual(route("garage-webui", "garage.albandrieu.com")["backend"]["port"], 3909)
        self.assertEqual(route("garage-admin", "garage-admin.albandrieu.com")["backend"]["port"], 3903)

    def test_openwebui_tunnel_origin_is_declared_without_traefik(self) -> None:
        compose = (ROOT / "apps" / "openwebui" / "compose.yml").read_text(
            encoding="utf-8"
        )

        self.assertIn("openwebui.albandrieu.com", compose)
        self.assertIn(
            "CORS_ALLOW_ORIGIN=https://openwebui.albandrieu.com,",
            compose,
        )
        self.assertIn(
            "gatewayRef: resource:default/cloudflare-tunnel",
            compose,
        )
        self.assertIn("backendPort: web", compose)
        self.assertIn("required: true", compose)
        self.assertNotIn("target: traefik", compose)
        self.assertNotIn("traefik.http.routers", compose)

    def test_pyroscope_v2_metastore_is_pinned_and_persistent(self) -> None:
        compose = (ROOT / "apps" / "pyroscope" / "compose.yml").read_text(
            encoding="utf-8"
        )

        self.assertIn("grafana/pyroscope:2.5.1", compose)
        self.assertNotIn("grafana/pyroscope:latest", compose)
        self.assertIn(
            "-metastore.raft.dir=/var/lib/pyroscope/v2/metastore/raft",
            compose,
        )
        self.assertIn(
            "-metastore.data-dir=/var/lib/pyroscope/v2/metastore/data",
            compose,
        )
        self.assertIn(
            "-storage.filesystem.dir=/var/lib/pyroscope/v2/shared",
            compose,
        )
        self.assertIn(
            "/mnt/cpool/pyroscope/data:/var/lib/pyroscope",
            compose,
        )

    def test_traefik_acme_contract_has_identity_dns01_and_persistent_store(self) -> None:
        compose = (ROOT / "apps" / "traefik" / "compose.yml").read_text(encoding="utf-8")

        self.assertIn("certificatesresolvers.letsencrypt.acme.email=", compose)
        self.assertIn(
            "certificatesresolvers.letsencrypt.acme.storage=/etc/traefik/certs/acme.json",
            compose,
        )
        self.assertIn(
            "certificatesresolvers.letsencrypt.acme.dnschallenge.provider=cloudflare",
            compose,
        )


    def test_pihole_dns_sync_uses_shared_read_only_docker_proxy(self) -> None:
        pihole = (ROOT / "apps" / "pihole" / "compose.yml").read_text(encoding="utf-8")
        traefik = (ROOT / "apps" / "traefik" / "compose.yml").read_text(encoding="utf-8")

        self.assertIn("pihole-dns-sync:", pihole)
        self.assertIn("DOCKER_HOST: tcp://docker-socket-proxy:2375", pihole)
        self.assertIn("- intranet", pihole)
        self.assertNotIn("pihole-dns-sync:", traefik)


if __name__ == "__main__":
    unittest.main()
