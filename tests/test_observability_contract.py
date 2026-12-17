from __future__ import annotations

import json
import stat
import unittest

import yaml
from pathlib import Path


ROOT = Path(__file__).parents[1]
GRAFANA = ROOT / "apps" / "grafana"
PFSENSE_DASHBOARDS = GRAFANA / "config" / "dashboards" / "pfsense"
# pfSense is disabled in the catalog since 19/11/2026: its rules stay versioned but unloaded.
PFSENSE_DISABLED_RULES = ROOT / "apps" / "prometheus" / "rules" / "pfsense.rules.disabled.yml"


class ObservabilityContractTests(unittest.TestCase):
    def test_edge_gatus_probes_and_prometheus_alerts_are_distinct(self) -> None:
        config = yaml.safe_load(
            (ROOT / "config/monitoring/gatus-endpoints.yml").read_text(encoding="utf-8")
        )
        probes = {row["name"]: row for row in config["endpoints"]}
        self.assertEqual(probes["Traefik"]["url"], "tcp://172.17.0.24:443")
        self.assertEqual(
            probes["Hello Nginx via Traefik"]["url"],
            "https://hello.int.albandrieu.com/",
        )
        self.assertEqual(probes["Hello Nginx via Traefik"]["conditions"], ["[STATUS] == 200"])
        self.assertEqual(probes["CrowdSec"]["url"], "http://172.17.0.24:8084/health")
        self.assertEqual(probes["Honeypot LAN Health"]["url"], "http://172.17.0.24:31090/healthz")

        jobs = {
            job["job_name"]: job
            for job in yaml.safe_load(
                (ROOT / "apps/prometheus/prometheus.yml").read_text(encoding="utf-8")
            )["scrape_configs"]
        }
        self.assertEqual(jobs["traefik"]["static_configs"][0]["targets"], ["172.17.0.24:8082"])
        self.assertEqual(jobs["crowdsec"]["static_configs"][0]["targets"], ["172.17.0.24:6060"])

        for service in ("traefik", "crowdsec"):
            alert_rules = yaml.safe_load(
                (ROOT / f"apps/prometheus/rules/{service}.rules.yml").read_text(encoding="utf-8")
            )
            alerts = {row["alert"]: row for group in alert_rules["groups"] for row in group["rules"]}
            title = service.capitalize() if service != "crowdsec" else "CrowdSec"
            self.assertEqual(alerts[f"{title}MetricsTargetDown"]["expr"], f'up{{job="{service}"}} == 0')
            self.assertEqual(alerts[f"{title}MetricsTargetAbsent"]["expr"], f'absent(up{{job="{service}"}})')
            self.assertTrue(all(alert["for"] for alert in alerts.values()))
        traefik = yaml.safe_load(
            (ROOT / "apps/prometheus/rules/traefik.rules.yml").read_text(encoding="utf-8")
        )
        alerts = {row["alert"]: row for group in traefik["groups"] for row in group["rules"]}
        self.assertIn("sum by (service)", alerts["TraefikServiceDown"]["expr"])
        self.assertNotIn("count(", alerts["TraefikServiceDown"]["expr"])


    def test_alloy_receives_pfsense_rfc5424_on_lan_udp(self) -> None:
        compose = (GRAFANA / "compose.yml").read_text(encoding="utf-8")
        alloy = (GRAFANA / "config" / "alloy.alloy").read_text(encoding="utf-8")

        self.assertIn(
            '"${ALLOY_SYSLOG_BIND_ADDRESS:-172.17.0.24}:'
            '${ALLOY_SYSLOG_UDP_PORT:-1514}:1514/udp"',
            compose,
        )
        self.assertIn('loki.source.syslog "pfsense"', alloy)
        self.assertIn('protocol               = "udp"', alloy)
        self.assertIn('syslog_format          = "rfc5424"', alloy)
        self.assertIn('use_incoming_timestamp = true', alloy)
        # Other senders (the workstation) land as job="syslog"; only 172.17.0.1 is relabelled pfsense.
        self.assertIn('job         = "syslog"', alloy)
        rule = alloy.split('target_label  = "job"')[0].rsplit("rule {", 1)[1]
        self.assertIn('regex         = "172\\\\.17\\\\.0\\\\.1"', rule)

    def test_pfsense_file_fallback_is_dormant_by_default(self) -> None:
        compose = (GRAFANA / "compose.yml").read_text(encoding="utf-8")
        alloy = (GRAFANA / "config" / "alloy.alloy").read_text(encoding="utf-8")

        self.assertIn(
            "PFSENSE_FILE_GLOB: "
            "${PFSENSE_FILE_GLOB:-/var/log/pfsense-disabled/*.log}",
            compose,
        )
        self.assertIn('sys.env("PFSENSE_FILE_GLOB")', alloy)
        self.assertIn('job      = "pfsense-legacy"', alloy)

    def test_otlp_logs_are_forwarded_to_existing_loki(self) -> None:
        alloy = (GRAFANA / "config" / "alloy.alloy").read_text(encoding="utf-8")

        self.assertIn("logs    = [otelcol.exporter.loki.default.input]", alloy)
        self.assertIn('otelcol.exporter.loki "default"', alloy)
        self.assertIn("forward_to = [loki.write.default.receiver]", alloy)

    def test_loki_retention_is_bounded(self) -> None:
        loki = (GRAFANA / "config" / "loki.yml").read_text(encoding="utf-8")

        self.assertIn("retention_period: 720h", loki)
        self.assertIn("max_query_lookback: 720h", loki)
        self.assertIn("deletion_mode: filter-only", loki)
        self.assertIn("retention_enabled: true", loki)
        self.assertIn("delete_request_store: filesystem", loki)

    def test_alertmanager_routes_to_private_apprise_not_direct_slack(self) -> None:
        prometheus = ROOT / "apps" / "prometheus"
        config = yaml.safe_load(
            (prometheus / "alertmanager.yml").read_text(encoding="utf-8")
        )
        compose = yaml.safe_load(
            (prometheus / "compose.yml").read_text(encoding="utf-8")
        )
        self.assertEqual(config["route"]["receiver"], "apprise")
        self.assertEqual(len(config["receivers"]), 1)
        receiver = config["receivers"][0]
        self.assertEqual(receiver["name"], "apprise")
        webhook = receiver["webhook_configs"][0]
        self.assertEqual(webhook["url"], "http://apprise:8000/notify")
        self.assertTrue(webhook["send_resolved"])
        self.assertEqual(set(webhook["payload"]), {"title", "body", "type"})
        self.assertEqual(compose["services"]["alertmanager"]["networks"], ["intranet"])
        self.assertNotIn("slack_configs", receiver)
        self.assertNotIn("ALERTMANAGER_SLACK_WEBHOOK_URL", str(compose["services"]["alertmanager"]))
        self.assertNotIn("hooks.slack.com", str(config) + str(compose))

    def test_pfsense_dashboards_are_provisioned_for_existing_backends(self) -> None:
        provider = (GRAFANA / "config" / "grafana-dashboards.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("foldersFromFilesStructure: true", provider)

        metric_names = {
            "pfsense_system.json",
            "pfsense_interface.json",
            "pfsense_gateways.json",
            "pfsense_traffic.json",
            "pfsense_firewall.json",
            "pfsense_services.json",
            "pfsense_carp.json",
        }
        dashboards = {
            path.name: json.loads(path.read_text(encoding="utf-8"))
            for path in PFSENSE_DASHBOARDS.glob("*.json")
        }
        self.assertEqual(set(dashboards), metric_names | {"pfsense_logs.json"})

        for name in metric_names:
            variables = dashboards[name]["templating"]["list"]
            datasource = next(
                variable
                for variable in variables
                if variable.get("type") == "datasource"
                and variable.get("query") == "prometheus"
            )
            self.assertEqual(datasource["current"]["text"], "Mimir")
            self.assertEqual(datasource["current"]["value"], "Mimir")

        logs = dashboards["pfsense_logs.json"]
        self.assertEqual(logs["uid"], "pfsense_logs")
        self.assertTrue(
            any(
                panel.get("datasource", {}).get("uid") == "loki"
                for panel in logs["panels"]
            )
        )

    def test_pfsense_exporter_is_pinned_to_dashboard_release(self) -> None:
        compose = (
            ROOT / "apps" / "prometheus" / "compose.yml"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "ghcr.io/pfrest/pfsense_exporter:"
            "${PFSENSE_EXPORTER_IMG:-v0.0.10@sha256:",
            compose,
        )
        self.assertNotIn("ghcr.io/pfrest/pfsense_exporter:latest", compose)

    def test_pfsense_exporter_runtime_config_is_fail_closed(self) -> None:
        compose = (
            ROOT / "apps" / "prometheus" / "compose.yml"
        ).read_text(encoding="utf-8")
        example = (
            ROOT / "apps" / "prometheus" / "pfsense-exporter.example.yml"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "source: /mnt/cpool/prometheus/secrets/pfsense-exporter.yml",
            compose,
        )
        self.assertIn("target: /pfsense_exporter/config.yml", compose)
        self.assertIn("create_host_path: false", compose)
        self.assertNotIn(
            "./secrets/exporter.config.yml:/pfsense_exporter/config.yml",
            compose,
        )
        self.assertIn('host: "172.17.0.1"', example)
        self.assertIn("port: 10443", example)
        self.assertIn('auth_method: "key"', example)
        self.assertIn("REPLACE_WITH_DEDICATED_PFSENSE_EXPORTER_API_KEY", example)

    def test_pfsense_exporter_is_low_impact_on_firewall(self) -> None:
        prometheus = (
            ROOT / "apps" / "prometheus" / "prometheus.yml"
        ).read_text(encoding="utf-8")
        compose = (
            ROOT / "apps" / "prometheus" / "compose.yml"
        ).read_text(encoding="utf-8")
        example = (
            ROOT / "apps" / "prometheus" / "pfsense-exporter.example.yml"
        ).read_text(encoding="utf-8")
        gatus = (
            ROOT / "apps" / "gatus" / "config" / "config.yml"
        ).read_text(encoding="utf-8")
        autokuma = (
            ROOT / "apps" / "autokuma" / "static" / "generated-monitors.json"
        ).read_text(encoding="utf-8")

        # Disabled: no scrape, so the exporter never calls 172.17.0.1 (now the R7000).
        # Re-enabling restores the 300s interval and 30s timeout of the 1100 budget.
        self.assertNotIn("- job_name: pfsense_exporter", prometheus)
        # pfSense and its HAProxy left on 2026-11-18: nothing to scrape on :9101.
        self.assertNotIn("- job_name: haproxy", prometheus)

        exporter = compose.split("\n  pfsense-exporter:\n", 1)[1].split(
            "\nnetworks:",
            1,
        )[0]
        self.assertIn("type: port", exporter)
        self.assertIn("target: tcp://172.17.0.24:9945", exporter)
        self.assertNotIn("metrics?target=172.17.0.1", exporter)

        for collector in (
            "system",
            "gateways",
            "service",
        ):
            self.assertIn(f"      - {collector}", example)
        self.assertIn("max_collector_concurrency: 1", example)
        self.assertIn("timeout: 8", example)
        self.assertNotIn("      - interface", example)
        self.assertNotIn("      - firewall_states", example)
        self.assertNotIn("      - package", example)
        self.assertNotIn("      - login_protection", example)

        self.assertIn("url: tcp://172.17.0.24:9945", gatus)
        self.assertNotIn(
            "url: http://172.17.0.24:9945/metrics?target=172.17.0.1",
            gatus,
        )
        self.assertIn('"hostname": "172.17.0.24"', autokuma)
        self.assertIn('"port": 9945', autokuma)
        self.assertNotIn(
            '"url": "http://172.17.0.24:9945/metrics?target=172.17.0.1"',
            autokuma,
        )

    def test_declared_exporters_are_scraped_by_prometheus(self) -> None:
        prometheus = (
            ROOT / "apps" / "prometheus" / "prometheus.yml"
        ).read_text(encoding="utf-8")

        expected_exporters = {
            "pihole_exporter": "172.17.0.24:9617",
            "postgres_exporter": "172.17.0.24:9187",
            "redis_exporter": "redis_exporter:9121",
            "influxdb": "influxdb:8086",
            "opensearch": "172.17.0.24:9114",
            "opensearch-security": "172.17.0.24:9115",
        }

        for job, target in expected_exporters.items():
            self.assertIn(f"- job_name: {job}", prometheus)
            self.assertIn(target, prometheus)

        self.assertNotIn("- job_name: sybase", prometheus)
        self.assertNotIn("- job_name: pfsense_exporter", prometheus)
        self.assertNotIn("172.17.0.24:9113", prometheus)
        self.assertIn("- job_name: clickhouse", prometheus)
        self.assertIn("172.17.0.24:9363", prometheus)
        # keycloak's scrape moved to a catalogue-toggled include; it is stopped,
        # so the definition lives disabled under scrape/, not inline.
        self.assertNotIn("- job_name: keycloak", prometheus)
        keycloak_scrape = (
            ROOT / "apps" / "prometheus" / "scrape" / "keycloak.scrape.disabled.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("- job_name: keycloak", keycloak_scrape)
        self.assertIn("172.17.0.24:30239", keycloak_scrape)
        self.assertIn("- job_name: crowdsec", prometheus)
        self.assertIn("172.17.0.24:6060", prometheus)
        self.assertIn("- job_name: truenas_node", prometheus)
        self.assertIn("172.17.0.24:9100", prometheus)
        self.assertNotIn("- job_name: truenas_cadvisor", prometheus)
        self.assertNotIn("172.17.0.24:8089", prometheus)
        self.assertIn("- job_name: traefik", prometheus)
        self.assertIn("172.17.0.24:8082", prometheus)
        self.assertIn("- job_name: garage", prometheus)
        self.assertIn("172.17.0.24:3903", prometheus)

        prometheus_compose = (
            ROOT / "apps" / "prometheus" / "compose.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("networks:\n      - intranet", prometheus_compose)

        haproxy_compose = (
            ROOT / "apps" / "haproxy-exporter" / "compose.yml"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "--haproxy.scrape-uri=${PFSENSE_HAPROXY_SCRAPE_URI}",
            haproxy_compose,
        )
        self.assertIn("target: pfsense", haproxy_compose)

        rules = (
            ROOT / "apps" / "prometheus" / "rules" / "nabla-core.rules.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("NablaExporterTargetDown", rules)
        self.assertIn("impact: blind_spot", rules)

    def test_cadvisor_is_separate_and_always_disabled(self) -> None:
        compose = (
            ROOT / "apps" / "prometheus" / "compose.yml"
        ).read_text(encoding="utf-8")
        prometheus = (
            ROOT / "apps" / "prometheus" / "prometheus.yml"
        ).read_text(encoding="utf-8")
        core_rules = (
            ROOT / "apps" / "prometheus" / "rules" / "nabla-core.rules.yml"
        ).read_text(encoding="utf-8")
        disabled_compose = (
            ROOT / "apps" / "cadvisor" / "disabled.yml"
        ).read_text(encoding="utf-8")
        disabled_rules = (
            ROOT / "apps" / "cadvisor" / "cadvisor.rules.disabled.yml"
        ).read_text(encoding="utf-8")

        self.assertFalse((ROOT / "apps" / "cadvisor" / "compose.yml").exists())
        self.assertNotIn("\n  cadvisor:\n", compose)
        self.assertIn("apps/cadvisor/disabled.yml", compose)
        self.assertIn("profiles:\n      - cadvisor-manual", disabled_compose)
        self.assertIn('restart: "no"', disabled_compose)
        self.assertIn('"127.0.0.1:8089:8080"', disabled_compose)
        self.assertNotIn("- job_name: truenas_cadvisor", prometheus)
        self.assertNotIn("nabla:telemetry:truenas_cadvisor_up", core_rules)
        self.assertIn("TrueNASCAdvisorDown", disabled_rules)

    def test_pfsense_alerts_use_scrape_and_real_metric_health(self) -> None:
        rules = PFSENSE_DISABLED_RULES.read_text(encoding="utf-8")

        self.assertIn('up{job="pfsense_exporter"} == 0', rules)
        self.assertIn(
            'absent(pfsense_system_cpu_usage_ratio{job="pfsense_exporter"})',
            rules,
        )
        self.assertNotIn("pfsense_info", rules)

    def test_pfsense_memory_headroom_alerts_match_capacity_contract(self) -> None:
        rules = PFSENSE_DISABLED_RULES.read_text(encoding="utf-8")
        core = (
            ROOT / "apps" / "prometheus" / "rules" / "nabla-core.rules.yml"
        ).read_text(encoding="utf-8")

        self.assertIn("pfSenseMemoryHeadroomLow", rules)
        self.assertIn(
            'pfsense_system_memory_usage_ratio{job="pfsense_exporter"} > 0.87',
            rules,
        )
        self.assertIn("pfSenseMemoryHeadroomCritical", rules)
        self.assertIn(
            'pfsense_system_memory_usage_ratio{job="pfsense_exporter"} > 0.94',
            rules,
        )
        self.assertIn("nabla:core:pfsense_memory_available_ratio", rules)
        self.assertIn(
            '1 - max(pfsense_system_memory_usage_ratio{job="pfsense_exporter"})',
            rules,
        )
        self.assertNotIn("pfsense", core)

    def test_akvorado_netflow_pipeline_is_scraped_alerted_and_provisioned(self) -> None:
        compose = (
            ROOT / "apps" / "akvorado" / "compose.yml"
        ).read_text(encoding="utf-8")
        prometheus = (
            ROOT / "apps" / "prometheus" / "prometheus.yml"
        ).read_text(encoding="utf-8")
        rules = (
            # Disabled with the App (27/11/2026): kept out of the *.rules.yml glob.
            ROOT / "apps" / "prometheus" / "rules" / "akvorado.rules.disabled.yml"
        ).read_text(encoding="utf-8")
        dashboard = json.loads(
            (
                GRAFANA
                / "config"
                / "dashboards"
                / "observability"
                / "pfsense-netflow-akvorado.json"
            ).read_text(encoding="utf-8")
        )

        for binding in (
            '"172.17.0.24:31057:8080/tcp"',
            '"172.17.0.24:31058:8080/tcp"',
        ):
            self.assertIn(binding, compose)
        self.assertNotIn('"0.0.0.0:31057:8080/tcp"', compose)
        self.assertNotIn('"0.0.0.0:31058:8080/tcp"', compose)
        self.assertIn(
            "target: http://172.17.0.24:31057/api/v0/healthcheck",
            compose,
        )
        self.assertIn(
            "target: http://172.17.0.24:31058/api/v0/healthcheck",
            compose,
        )

        for job, target in (
            ("akvorado_inlet", "172.17.0.24:31057"),
            ("akvorado_outlet", "172.17.0.24:31058"),
        ):
            # Not scraped while Akvorado is disabled: re-add the job with the App.
            self.assertNotIn(f"- job_name: {job}", prometheus)
            self.assertNotIn(target, prometheus)

        for metric in (
            "nabla:telemetry:akvorado_inlet_up",
            "nabla:telemetry:akvorado_outlet_up",
            "nabla:network_flow:pfsense_packets_per_second",
            "nabla:network_flow:pfsense_bytes_per_second",
            "nabla:network_flow:pfsense_kafka_messages_per_second",
            "nabla:network_flow:outlet_kafka_messages_per_second",
            "nabla:network_flow:clickhouse_flows_per_second",
            "nabla:network_flow:clickhouse_batches_per_second",
        ):
            self.assertIn(metric, rules)

        self.assertIn('exporter="172.17.0.1"', rules)
        for alert in (
            "AkvoradoInletMetricsDown",
            "AkvoradoOutletMetricsDown",
            "AkvoradoInletUDPErrors",
            "AkvoradoInletUDPDrops",
            "AkvoradoInletKafkaErrors",
            "AkvoradoOutletKafkaConsumerStalled",
            "AkvoradoOutletClickHouseErrors",
            "AkvoradoFlowPipelineStalled",
        ):
            self.assertIn(alert, rules)
        disabled = PFSENSE_DISABLED_RULES.read_text(encoding="utf-8")
        for alert in ("AkvoradoPfSenseExporterMissing", "AkvoradoPfSenseFlowSilent"):
            self.assertNotIn(alert, rules)
            self.assertIn(alert, disabled)

        self.assertEqual(dashboard["uid"], "nabla_pfsense_netflow_akvorado")
        self.assertEqual(dashboard["title"], "pfSense NetFlow/IPFIX → Akvorado")
        expressions = [
            target.get("expr", "")
            for panel in dashboard["panels"]
            for target in panel.get("targets", [])
        ]
        joined = "\n".join(expressions)
        self.assertIn("nabla:network_flow:pfsense_packets_per_second", joined)
        self.assertIn("nabla:network_flow:outlet_kafka_messages_per_second", joined)
        self.assertIn("nabla:network_flow:clickhouse_flows_per_second", joined)
        self.assertIn("nabla:core:pfsense_memory_available_ratio", joined)
        for panel in dashboard["panels"]:
            for target in panel.get("targets", []):
                self.assertEqual(target["datasource"]["uid"], "mimir")

        gatus = (
            ROOT / "apps" / "gatus" / "config" / "config.yml"
        ).read_text(encoding="utf-8")
        # Akvorado is still lifecycle status=planned. Its future functional
        # probes remain declared in Compose, while generated runtime consumers must
        # not monitor it until activation.
        self.assertNotIn(
            "http://172.17.0.24:31057/api/v0/healthcheck",
            gatus,
        )
        self.assertNotIn(
            "http://172.17.0.24:31058/api/v0/healthcheck",
            gatus,
        )

        homarr = json.loads(
            (
                ROOT / "apps" / "homarr" / "generated" / "apps.json"
            ).read_text(encoding="utf-8")
        )
        by_id = {app["id"]: app for app in homarr["applications"]}
        for service_id in ("akvorado-inlet", "akvorado-outlet"):
            self.assertIsNone(by_id[service_id]["href"])
            self.assertFalse(by_id[service_id]["syncEligible"])

    def test_core_recording_rules_separate_platform_and_telemetry_signals(self) -> None:
        rules = (
            ROOT / "apps" / "prometheus" / "rules" / "nabla-core.rules.yml"
        ).read_text(encoding="utf-8")

        for metric in (
            "nabla:core:truenas_memory_available_ratio",
            "nabla:core:truenas_cpu_busy_ratio",
            "nabla:telemetry:truenas_node_up",
            "nabla:observability:prometheus_up",
        ):
            self.assertIn(metric, rules)
        self.assertNotIn("nabla:telemetry:truenas_cadvisor_up", rules)
        self.assertNotIn("nabla:telemetry:pfsense_metrics_up", rules)

    def test_gatus_metrics_separate_monitor_and_service_identity(self) -> None:
        prometheus = (
            ROOT / "apps" / "prometheus" / "prometheus.yml"
        ).read_text(encoding="utf-8")
        gatus = (
            ROOT / "apps" / "gatus" / "config" / "config.yml"
        ).read_text(encoding="utf-8")
        rules = (
            ROOT / "apps" / "prometheus" / "rules" / "nabla-service.rules.yml"
        ).read_text(encoding="utf-8")

        self.assertIn("job_name: gatus", prometheus)
        self.assertIn("172.17.0.24:8085", prometheus)
        self.assertIn("metrics_path: /metrics", prometheus)
        # Probes only: external-endpoints receive pushed results and Gatus gives them no labels.
        probes = yaml.safe_load(gatus)["endpoints"]
        self.assertEqual(len(probes), gatus.count("nabla_monitor_id:"))
        self.assertTrue(all("nabla_monitor_id" in (p.get("extra-labels") or {}) for p in probes))
        self.assertEqual(
            gatus.count("nabla_monitor_id:"),
            gatus.count("nabla_service_id:"),
            "all v2 Gatus probes must have canonical service identity",
        )
        crosswalk = json.loads(
            (ROOT / "catalog/generated/identity-map.json").read_text(encoding="utf-8")
        )
        gatus_mappings = {
            entry["sourceId"]: entry["entityRef"]
            for entry in crosswalk["mappings"]
            if entry["sourceType"] == "gatus"
        }
        declared = {
            line.split(":", 1)[1].strip()
            for line in gatus.splitlines()
            if line.strip().startswith("nabla_monitor_id:")
        }
        # The native Gatus source keeps probes of planned/disabled entities;
        # the generator renders only probes of operationally active entities.
        entities = json.loads(
            (ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8")
        )["entities"]
        operational_state = {
            entity["entityRef"]: ((entity.get("metadata") or {}).get("labels") or {}).get(
                "albandrieu.com/operational-state", "active"
            )
            for entity in entities
        }
        self.assertEqual(set(gatus_mappings.values()) - set(operational_state), set())
        active_mapped = {
            source_id
            for source_id, ref in gatus_mappings.items()
            if operational_state.get(ref, "active") == "active"
        }
        self.assertEqual(declared, active_mapped)
        self.assertEqual(crosswalk["unresolved"], [])

        for metric in (
            "nabla:telemetry:gatus_up",
            "nabla:service:synthetic_probe_success",
            "nabla:service:synthetic_probe_duration_seconds",
            "nabla:service:synthetic_availability_ratio_5m",
        ):
            self.assertIn(metric, rules)

        self.assertIn("max by (nabla_service_id, type)", rules)
        self.assertIn("sum by (nabla_service_id, type)", rules)

    def test_exporter_loss_is_a_telemetry_warning_not_platform_failure(self) -> None:
        rules_dir = ROOT / "apps" / "prometheus" / "rules"
        for relative in (
            PFSENSE_DISABLED_RULES.name,
            "node-exporter.rules.yml",
        ):
            rules = (rules_dir / relative).read_text(encoding="utf-8")
            self.assertIn("impact: blind_spot", rules)

        node_rules = (rules_dir / "node-exporter.rules.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("TrueNASHostMemoryCritical", node_rules)
        self.assertIn("severity: critical", node_rules)
        # MemAvailable alone fires on reclaimable ZFS ARC (false alert of 2026-11-15).
        self.assertEqual(node_rules.count("node_zfs_arc_c_min"), 2)
        self.assertIn("TrueNASHostIOPressureHigh", node_rules)
        self.assertIn("TrueNASZpoolNotOnline", node_rules)
        pihole_rules = (rules_dir / "pihole.rules.yml").read_text(encoding="utf-8")
        self.assertNotRegex(pihole_rules, r"rate\(pihole_\w+_today")

    def test_talos_cluster_validator_remains_executable(self) -> None:
        mode = (ROOT / "scripts" / "talos" / "validate-cluster.sh").stat().st_mode

        self.assertTrue(mode & stat.S_IXUSR)
        self.assertTrue(mode & stat.S_IXGRP)
        self.assertTrue(mode & stat.S_IXOTH)
        validator = (ROOT / "scripts" / "talos" / "validate-cluster.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn('ip route get "${node_ip}"', validator)
        self.assertIn('ip neigh show "${node_ip}"', validator)
        self.assertIn("socket.create_connection((host, 50000)", validator)
        self.assertIn("IaC autostart setting is enabled", validator)

    def test_syslog_classifies_known_pfsense_without_ip_label(self) -> None:
        alloy = (GRAFANA / "config" / "alloy.alloy").read_text(encoding="utf-8")

        self.assertIn('__syslog_connection_ip_address', alloy)
        self.assertIn('regex         = "172\\\\.17\\\\.0\\\\.1"', alloy)
        self.assertIn('target_label  = "device"', alloy)
        self.assertIn('replacement   = "pfsense"', alloy)
        self.assertNotIn('target_label  = "sender"', alloy)

    def test_observability_services_use_functional_monitoring(self) -> None:
        grafana_compose = (GRAFANA / "compose.yml").read_text(encoding="utf-8")
        prometheus_compose = (
            ROOT / "apps" / "prometheus" / "compose.yml"
        ).read_text(encoding="utf-8")

        for endpoint in (
            "http://172.17.0.24:30037/api/health",
            "http://172.17.0.24:12345/-/healthy",
            "http://172.17.0.24:3100/ready",
            "http://172.17.0.24:9009/ready",
            "http://172.17.0.24:3200/ready",
        ):
            self.assertIn(endpoint, grafana_compose)

        self.assertIn("http://172.17.0.24:9090/-/ready", prometheus_compose)
        self.assertIn("http://172.17.0.24:9093/-/ready", prometheus_compose)
        self.assertNotIn("target=172.17.0.1:10443", prometheus_compose)
        self.assertIn("target: tcp://172.17.0.24:9945", prometheus_compose)
        self.assertNotIn(
            "http://172.17.0.24:9945/metrics?target=172.17.0.1",
            prometheus_compose,
        )

        gatus = (
            ROOT / "apps" / "gatus" / "config" / "config.yml"
        ).read_text(encoding="utf-8")
        for endpoint in (
            "http://172.17.0.24:30037/api/health",
            "http://172.17.0.24:12345/-/healthy",
            "http://172.17.0.24:3100/ready",
            "http://172.17.0.24:9009/ready",
            "http://172.17.0.24:3200/ready",
            "http://172.17.0.24:9090/-/ready",
            "http://172.17.0.24:9093/-/ready",
            "tcp://172.17.0.24:9945",
        ):
            self.assertIn(endpoint, gatus)
        self.assertNotIn(
            "http://172.17.0.24:9945/metrics?target=172.17.0.1",
            gatus,
        )

    def test_observability_stack_is_self_scraped_and_alerted(self) -> None:
        prometheus = (
            ROOT / "apps" / "prometheus" / "prometheus.yml"
        ).read_text(encoding="utf-8")
        rules = (
            ROOT / "apps" / "prometheus" / "rules" / "nabla-core.rules.yml"
        ).read_text(encoding="utf-8")

        expected_targets = {
            "grafana": "172.17.0.24:30037",
            "alloy": "172.17.0.24:12345",
            "loki": "172.17.0.24:3100",
            "mimir": "172.17.0.24:9009",
            "tempo": "172.17.0.24:3200",
            "alertmanager": "172.17.0.24:9093",
        }
        for job, target in expected_targets.items():
            self.assertIn(f"- job_name: {job}", prometheus)
            self.assertIn(target, prometheus)

        self.assertIn("NablaObservabilityTargetDown", rules)
        self.assertIn(
            'up{job=~"prometheus|grafana|alloy|loki|mimir|tempo|alertmanager"} == 0',
            rules,
        )
        self.assertIn("severity: critical", rules)

    def test_observability_stack_dashboard_uses_existing_mimir(self) -> None:
        dashboard = json.loads(
            (
                GRAFANA
                / "config"
                / "dashboards"
                / "observability"
                / "stack-health.json"
            ).read_text(encoding="utf-8")
        )

        self.assertEqual(dashboard["uid"], "nabla_observability_stack")
        self.assertEqual(dashboard["title"], "Nabla Observability Stack Health")
        self.assertGreaterEqual(len(dashboard["panels"]), 8)

        expressions = []
        for panel in dashboard["panels"]:
            for target in panel.get("targets", []):
                self.assertEqual(target["datasource"]["uid"], "mimir")
                expressions.append(target.get("expr", ""))

        joined = "\n".join(expressions)
        self.assertIn("pfsense_exporter", joined)
        self.assertIn("scrape_duration_seconds", joined)
        self.assertIn("prometheus_remote_storage_samples_failed_total", joined)

    def test_operator_scripts_keep_pfsense_changes_guarded(self) -> None:
        scripts = ROOT / "scripts" / "observability"
        stack = (scripts / "verify-stack.sh").read_text(encoding="utf-8")
        syslog = (scripts / "verify-pfsense-syslog.sh").read_text(encoding="utf-8")
        configure = (
            scripts / "configure-pfsense-syslog.sh"
        ).read_text(encoding="utf-8")
        otlp = (scripts / "verify-otlp.sh").read_text(encoding="utf-8")

        self.assertIn('mode="check"', configure)
        self.assertIn("--check", configure)
        self.assertIn("--plan", configure)
        self.assertIn("--apply", configure)
        self.assertIn("/api/v2/status/logs/settings", configure)
        self.assertIn("/api/v2/system/restapi/version", configure)
        self.assertIn('PFSENSE_RESTAPI_MIN_VERSION="v2.9.0"', configure)
        self.assertIn(
            'secrets_curl_headers X-API-Key "${PFSENSE_OBSERVABILITY_API_KEY}" >"${api_header_file}"',
            configure,
        )
        self.assertIn('--header "@${api_header_file}"', configure)
        self.assertNotIn('"X-API-Key: ${PFSENSE_OBSERVABILITY_API_KEY}"', configure)
        self.assertIn("dry_run: true", configure)
        self.assertIn("no PATCH request was sent", configure)
        self.assertIn("all three pfSense remote syslog slots are already occupied", configure)
        self.assertIn('PFSENSE_SYSLOG_LEGACY_TARGET="${PFSENSE_SYSLOG_LEGACY_TARGET:-172.17.0.57:1514}"', configure)
        self.assertIn("plan will remove legacy workstation syslog target", configure)
        self.assertIn("canonicalize_legacy=true", configure)
        self.assertIn("legacy workstation syslog target removed", configure)
        self.assertIn(
            'PFSENSE_API_INSECURE_SKIP_VERIFY="${PFSENSE_API_INSECURE_SKIP_VERIFY:-false}"',
            configure,
        )
        self.assertIn('verify-stack.sh" --strict', configure)

        self.assertIn("RFC5424", syslog)
        self.assertIn('marker="nabla-observability-smoke-$(date +%s)-$"', syslog)
        self.assertIn('device="pfsense"', syslog)
        self.assertIn('app!="nabla-smoke"', syslog)
        self.assertIn("Observed non-smoke stream labels (max 5)", syslog)
        self.assertIn("Compact diagnostics:", syslog)
        self.assertNotIn('target_label  = "sender"', syslog)
        self.assertIn("socket.SOCK_DGRAM", syslog)

        for signal in ("logs", "metrics", "traces"):
            self.assertIn(f'("{signal}", {signal})', otlp)
        self.assertIn("/v1/${signal}", otlp)
        self.assertIn("/api/traces/${trace_id}", otlp)
        self.assertIn('"traceId": trace_bytes.hex()', otlp)
        self.assertIn('"spanId": span_bytes.hex()', otlp)
        self.assertNotIn("base64.b64encode", otlp)
        self.assertIn('"asInt": str(metric_value)', otlp)
        self.assertIn('{__name__=~"nabla_observability_smoke.*"}', otlp)
        self.assertIn('--arg expected "${metric_value}"', otlp)

        self.assertIn("verify-otlp.sh", stack)
        self.assertIn("verify-pfsense-syslog.sh", stack)
        self.assertIn("/api/v1/targets?state=active", stack)
        self.assertIn("/api/v1/alertmanagers", stack)
        self.assertIn("Alertmanager readiness", stack)
        self.assertIn("Prometheus target is up", stack)
        self.assertIn("Prometheus target is unhealthy", stack)
        self.assertIn("Prometheus target is absent from active configuration", stack)
        self.assertIn(".lastError", stack)
        for exporter_job in (
            "pihole_exporter",
            "postgres_exporter",
            "redis_exporter",
            "influxdb",
            "pfsense_exporter",
            "haproxy",
            "opensearch",
            "opensearch-security",
            "crowdsec",
            "truenas_node",
        ):
            self.assertIn(exporter_job, stack)
        self.assertNotIn("\n    sybase\n", stack)
        self.assertIn("cAdvisor Prometheus target is absent by policy", stack)
        self.assertIn("cAdvisor Prometheus target must remain disabled", stack)

    def test_grafana_mcp_is_ephemeral_stdio_and_pinned(self) -> None:
        # .mcp.json starts scripts/mcp/grafana.sh (tests/test_mcp_launchers_contract.py).
        for relative in (".cursor/mcp.json",):
            config = json.loads((ROOT / relative).read_text(encoding="utf-8"))
            grafana = config["mcpServers"]["grafana"]

            self.assertEqual(grafana["type"], "stdio")
            self.assertEqual(grafana["command"], "docker")
            self.assertIn("--rm", grafana["args"])
            self.assertIn("--read-only", grafana["args"])
            self.assertIn("--cap-drop=ALL", grafana["args"])
            self.assertIn("grafana/mcp-grafana:1.2.0-alpine", grafana["args"])
            self.assertIn("stdio", grafana["args"])
            self.assertIn("--disable-write", grafana["args"])
            self.assertNotIn("streamable-http", grafana["args"])
            self.assertNotIn("sse", grafana["args"])

    def test_fastapi_sample_mcp_prefers_truenas_runtime(self) -> None:
        root_config = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
        cursor_config = json.loads(
            (ROOT / ".cursor" / "mcp.json").read_text(encoding="utf-8")
        )

        # .mcp.json reaches Sample through the LiteLLM gateway, which targets TrueNAS.
        self.assertNotIn("fastapi-sample", root_config["mcpServers"])
        gateway = (ROOT / "scripts" / "litellm" / "mcp-gateway.sh").read_text(encoding="utf-8")
        self.assertIn('"fastapisample|http://172.17.0.24:8091/mcp|', gateway)
        self.assertEqual(
            cursor_config["mcpServers"]["fastapi-sample"]["url"],
            "http://172.17.0.24:8091/mcp",
        )

    def test_sentry_mcp_is_self_hosted_inspect_only(self) -> None:
        # .mcp.json reaches Sentry through the LiteLLM gateway: same flags in the App.
        sidecar = yaml.safe_load(
            (ROOT / "apps" / "mcp-sentry" / "compose.yml").read_text(encoding="utf-8")
        )["services"]["mcp-sentry"]
        server = sidecar["command"][sidecar["command"].index("--") + 1 :]
        self.assertEqual(server[0], "sentry-mcp")
        for flag in ("--host=172.17.0.24:9005", "--insecure-http", "--skills=inspect",
                     "--disable-skills=seer", "--sentry-dsn="):
            self.assertIn(flag, server)
        self.assertNotIn("SENTRY_ACCESS_TOKEN", " ".join(sidecar["command"]))
        self.assertNotIn("SENTRY_ACCESS_TOKEN", sidecar["environment"])
        self.assertEqual(sidecar["environment"].get("SENTRY_URL"), "")
        self.assertNotIn("sentry", json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"])
        for relative in (".cursor/mcp.json",):
            config = json.loads((ROOT / relative).read_text(encoding="utf-8"))
            sentry = config["mcpServers"]["sentry"]

            self.assertEqual(sentry["type"], "stdio")
            self.assertEqual(sentry["command"], "npx")
            self.assertIn("@sentry/mcp-server@0.39.0", sentry["args"])
            self.assertIn("--host=172.17.0.24:9005", sentry["args"])
            self.assertIn("--insecure-http", sentry["args"])
            self.assertIn("--skills=inspect", sentry["args"])
            self.assertIn("--disable-skills=seer", sentry["args"])
            self.assertIn("--sentry-dsn=", sentry["args"])
            self.assertIn("SENTRY_ACCESS_TOKEN", sentry["env"])
            self.assertNotIn("SENTRY_ACCESS_TOKEN=", " ".join(sentry["args"]))
            # An inherited SENTRY_URL makes the server refuse --insecure-http and exit.
            self.assertEqual(sentry["env"].get("SENTRY_URL"), "")

    def test_grafana_mcp_token_is_metadata_only_vaultwarden_secret(self) -> None:
        manifest = json.loads(
            (ROOT / "config" / "secrets" / "manifest.json").read_text(
                encoding="utf-8"
            )
        )
        item = next(
            item
            for item in manifest["items"]
            if item["app"] == "mcp-grafana"
        )
        self.assertEqual(item["item"], "nabla/prod/grafana-observability")
        secret = item["secrets"][0]
        self.assertEqual(secret["env"], "GRAFANA_SERVICE_ACCOUNT_TOKEN")
        self.assertEqual(secret["rotation"], "rotatable")
        self.assertNotIn("value", secret)

    def test_active_rules_only_name_scraped_jobs(self) -> None:
        import re

        import yaml

        prometheus = yaml.safe_load((ROOT / "apps/prometheus/prometheus.yml").read_text())
        jobs = {job["job_name"] for job in prometheus["scrape_configs"]}
        for path in sorted((ROOT / "apps/prometheus/rules").glob("*.rules.yml")):
            for job in re.findall(r'job="([^"]+)"', path.read_text()):
                self.assertIn(job, jobs, f"{path.name} alerts on unscraped job {job}")
        self.assertFalse((ROOT / "apps/prometheus/rules/cadvisor.rules.yml").exists())
        self.assertNotIn("expr: clickhouse_up", (ROOT / "apps/prometheus/rules/clickhouse.rules.yml").read_text())


if __name__ == "__main__":
    unittest.main()
