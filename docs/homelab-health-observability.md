# Homelab health observability

## Objective

The homelab exists to provide a controlled platform for experimenting with,
measuring and improving security. The observable end result is therefore the
**services and experiments delivered by the platform**, while the underlying
TrueNAS, Talos, Kubernetes, networking, storage, security and observability
components explain availability, blast radius and security posture.

Use two independent evidence paths:

1. direct control-plane/API checks for current state and incident diagnosis;
2. Prometheus -> Mimir -> Grafana for trends, capacity, alerting and history.

A Prometheus outage must not prevent direct verification of TrueNAS, Talos,
etcd or Kubernetes health.

## Réception ciblée H04/H05 — Traefik, CrowdSec et honeypot (21/11/2026)

**Code versionné, réception runtime NON VÉRIFIÉE.** Gatus et Prometheus
mesurent des frontières différentes : un port ouvert, un backend HTTP
répondant et une cible `/metrics` scrappée ne signifient pas qu'une
règle CrowdSec bloque réellement une requête.

| Contrôle | Source d'autorité | Problème détecté |
| --- | --- | --- |
| Gatus `Traefik` | `config/monitoring/gatus-endpoints.yml` | TCP :443 fermé |
| Gatus `Hello Nginx` | Même source | backend Nginx port :8099 |
| Gatus `Hello Nginx via Traefik` | Même source | HTTPS Host/SNI privé et HTTP 200 |
| Gatus `CrowdSec` | Même source | LAPI /health :8084 HTTP 200 |
| Gatus `Honeypot LAN Health` | Même source | /healthz :31090 HTTP 200 ; n'active pas le script Project Honey Pot |
| Prometheus `traefik` | `prometheus.yml` | scrape :8082 ; règles de cible DOWN/ABSENT et backends KO |
| Prometheus `crowdsec` | `prometheus.yml` | scrape :6060 ; règles DOWN/ABSENT sans doublon de `NablaExporterTargetDown` |

Les règles `apps/prometheus/rules/traefik.rules.yml` contiennent
`TraefikMetricsTargetDown`, `TraefikMetricsTargetAbsent` et
`TraefikServiceDown`. La dernière alerte ne s'émet que si
`traefik_service_server_up` possède effectivement une série à zéro ;
les deux premières détectent la perte/absence de télémétrie, sans
prétendre établir la cause.

`apps/prometheus/rules/crowdsec.rules.yml` ajoute
`CrowdSecMetricsTargetDown` et `CrowdSecMetricsTargetAbsent`.
Le job CrowdSec est retiré de la règle générique d'exporter
pour éviter **deux alertes simultanées sur le même scrape**.
Une panne Prometheus n'est pas une preuve d'absence de bannissement
et un `cscli decisions list` vide n'est pas une preuve de WAF AppSec sain.

Contrôles read-only après déploiement :

```bash
# TrueNAS, sans bannir ni soumettre de requête de leurre
curl -fsS http://172.17.0.24:6060/metrics >/dev/null
curl -fsS http://172.17.0.24:8082/metrics >/dev/null
curl -fsS http://172.17.0.24:8084/health >/dev/null
curl -fsS http://172.17.0.24:31090/healthz
curl --fail-with-body --max-time 10 \
  --resolve hello.int.albandrieu.com:443:172.17.0.24 \
  https://hello.int.albandrieu.com/ -o /dev/null

# Vérifier la syntaxe des règles montées dans Prometheus
sudo docker exec prometheus sh -c \
  'promtool check rules /etc/prometheus/rules/*.rules.yml'
```

Aucun de ces contrôles n'a été lancé par cette PR sur TrueNAS :
l'ajout des règles ne prouve pas que le conteneur Prometheus
les a chargées ni qu'Alertmanager transmet les notifications.
Recevoir aussi la cible Gatus `Hello Nginx via Traefik` :
une erreur DNS/SSL n'implique pas un backend Nginx arrêté.

Sources officielles :
[Traefik metrics](https://doc.traefik.io/traefik/v3.8/reference/install-configuration/observability/metrics/),
[CrowdSec Prometheus](https://docs.crowdsec.net/docs/observability/prometheus/).

## Current baseline — 2026-09-06

The base cluster is no longer only planned. The current repository/runtime
baseline is:

- TrueNAS hosts the platform and the existing observability stack;
- Talos Linux is pinned to v1.13.9;
- control-plane: `172.17.0.50`;
- workers: `172.17.0.51`, `172.17.0.52`;
- all three Kubernetes nodes were validated `Ready`;
- flannel reported `NetworkUnavailable=False`;
- worker kubelets were validated healthy;
- the current single-control-plane topology has one expected healthy etcd member;
- `scripts/talos/validate-cluster.sh` is the read-only direct health gate;
- Prometheus remote-writes to the existing Mimir stack;
- Grafana remains the operator dashboard surface.

Do not deploy a second Grafana, Mimir, Alertmanager or long-term Prometheus
stack for Kubernetes.

## Health semantics

Keep these concepts separate:

- **service outcome**: can the actual service/experiment do its job?
- **platform health**: are shared foundations operating correctly?
- **criticality**: how urgently does the component's own failure matter?
- **dependency impact**: which services are actually blocked by it?
- **security posture**: is the system configured and behaving according to the
  intended security policy?
- **telemetry health**: are monitoring/metrics sources fresh and trustworthy?

A telemetry backend outage should produce `telemetry_unavailable`; it must not
silently transform a healthy service into a failed service.

## Service-first observability model

### Services and experiments

These are the finality of the homelab. Prefer user/service-facing signals:

- functional availability;
- successful/failed request or job rate;
- latency percentiles where traffic is sufficient;
- traffic/throughput;
- service-specific saturation;
- later, SLO compliance and error-budget burn.

CPU/RAM alone are not service health.

### Critical core platform

Core components explain shared failure domains. Important examples include:

- TrueNAS;
- pfSense/network edge;
- Docker/container runtime;
- Talos;
- Kubernetes API/control-plane;
- etcd;
- CNI/DNS/ingress;
- CSI/storage once deployed.

For these components, capacity and pressure are valid first-class signals.

### pfSense edge capacity

The Netgate 1100 is a constrained critical edge component. Its memory budget,
pfBlockerNG feed hardening, Snort memcap tuning and pflow/IPFIX offload to
TrueNAS/Akvorado are documented in
[`docs/pfsense/pfsense-flow-observability-memory.md`](pfsense/pfsense-flow-observability-memory.md).

Treat kernel memory-reclaim kills as a critical platform-pressure symptom even
when an individual firewall daemon later restarts successfully.

### Security controls

Security tooling needs two independent states:

1. **control health** — is the IDS/IPS/WAF/SIEM/agent running and fresh?
2. **security posture** — policy drift, exposure violations, stale feeds,
   detections, blocks, configuration exceptions.

A high detection count is not service downtime.

#### NIST CSF 2.0 security-function coverage

Optional `x-nabla.securityFunctions` metadata classifies the cybersecurity
functions that a component is deliberately used to exercise in the homelab.
The allowed values map directly to the NIST Cybersecurity Framework 2.0 Core:

- `govern` — cybersecurity risk strategy, policy, roles, oversight and supply-chain governance;
- `identify` — assets, dependencies, suppliers, risks and improvement opportunities;
- `protect` — safeguards such as identity/access control, data/platform security and resilience;
- `detect` — discovery and analysis of possible cybersecurity attacks or compromises;
- `respond` — incident management, containment, analysis, mitigation and communication;
- `recover` — restoration of affected assets and operations.

These functions are concurrent risk-management outcomes, not lifecycle phases.
`govern` informs and prioritizes the other five functions.

This field is **coverage/navigation metadata only**. It must never be interpreted
as proof of control effectiveness, compliance, maturity, availability or
dependency impact. Do not infer a function from a product name or category
alone. For example, an IDS may justify `detect` when detection is actually
configured; it only justifies `protect` or `respond` when prevention,
blocking or active-response behavior is explicitly configured and evidenced.

Keep the concerns separate:

- `category` describes what the component is;
- `securityFunctions` describes which NIST CSF outcomes it intentionally exercises;
- `criticality` describes operational urgency if the component itself fails;
- topology relations describe dependency/blast-radius semantics;
- Gatus/Prometheus evidence describes runtime health and telemetry.

Reference: NIST CSWP 29, *The NIST Cybersecurity Framework (CSF) 2.0*,
<https://doi.org/10.6028/NIST.CSWP.29>.

Current evidence-backed service mappings are deliberately sparse:

| Component | Declared NIST CSF 2.0 functions | Repository evidence |
| --- | --- | --- |
| 2FAuth | Protect | MFA/TOTP security application |
| Suricata | Detect | IDS runtime and EVE/event pipeline |
| CrowdSec | Detect, Respond | security-engine decisions plus pfSense remediation LAPI |
| pfSense | Protect, Respond | firewall plus CrowdSec remediation component |
| Wazuh Manager | Detect | security-event manager and alert pipeline |

`Govern`, `Identify` and `Recover` remain visible framework functions but are
not assigned to a service merely to make coverage appear complete. Add them
only when the homelab has an explicit, evidenced control or experiment for
those outcomes.

### Observability and support

Prometheus, Mimir, Grafana, exporters and collectors can be operationally
important without being functional dependencies of every monitored service.

## Operator presentation model

The health board is intentionally service-first and uses five top-level
summaries:

1. **Services** — user-facing and experiment outcomes;
2. **Critical core** — narrow foundational failure domains;
3. **Security controls** — control health and security posture;
4. **Shared platform** — shared data/state/capabilities;
5. **Observability** — telemetry coverage and tooling health.

The status vocabulary separates the direct outcome from dependency risk:

- **Operational** — the local/direct service outcome is healthy;
- **At risk** — the service still works, but a required functional dependency
  is degraded, failed or unknown;
- **Degraded** — the service itself has a warning or partial functional issue;
- **Down** — the direct/local service outcome failed;
- **Unknown** — evidence is insufficient or stale.

A service that is **At risk** remains counted as operational because the user
outcome still succeeds. It stays visually attention-worthy and carries
dependency evidence so operators can act before the degradation becomes an
outage.

Structural `hostedBy` relationships contribute to blast-radius/downstream
presentation, but do not propagate functional failure. For example, TrueNAS
hosting Docker explains why a TrueNAS outage can affect many workloads without
claiming every service is already down while its direct probe still succeeds.

Within an equal health/criticality tier, components with a larger downstream
blast radius should be presented first.

### Criticality contract

Use the OpenTelemetry-compatible vocabulary:

```text
critical | high | medium | low
```

Explicit `presentationRole: core` is deliberately narrow and always implies
`criticality: critical`.

Current critical-core foundations include:

- TrueNAS;
- Docker/container runtime;
- pfSense;
- pfSense HAProxy / required edge ingress;
- Traefik;
- Talos;
- Kubernetes;
- etcd.

Do not promote a component to core merely because it has many consumers.
Databases, caches, Mimir/Loki and other shared capabilities can be high-impact
shared-platform components without becoming foundational core.

### Metrics shown by role

Keep metric density low in the fleet view. Prefer two to four useful signals
per critical component and put detailed time-series in Grafana drill-downs.

For **services**, prefer user-visible golden signals:

- availability / successful functional probes;
- latency;
- errors;
- traffic/throughput;
- service-specific saturation and later SLO/error-budget evidence.

For **critical core**, prefer component health plus capacity/pressure:

- TrueNAS: memory, CPU, filesystem/ZFS capacity and storage health;
- pfSense: gateway/interface/firewall health plus direct reachability;
- Talos: node/API health and EPHEMERAL storage;
- Kubernetes: API readiness, Ready nodes, node pressure and kube-system health;
- etcd: leader/quorum, alarms, database/quota pressure and fsync latency.

For **security controls**, keep two independent dimensions:

- control availability/freshness;
- security posture/detections/policy drift.

For **observability**, report telemetry coverage separately. A collector or
Prometheus failure is a blind spot, not proof that the monitored service or
platform failed.

## TrueNAS host metrics

The existing TrueNAS-hosted Prometheus now scrapes:

- itself: `job="prometheus"`;
- TrueNAS node-exporter: `job="truenas_node"`, target `172.17.0.24:9100`;
- TrueNAS cAdvisor: `job="truenas_cadvisor"`, target `172.17.0.24:8089`.

Initial TrueNAS alerts cover:

- node-exporter unavailable for 2 minutes — **warning / telemetry blind spot**;
- cAdvisor unavailable for 2 minutes — **warning / telemetry blind spot**;
- less than 10% host memory available for 5 minutes — warning platform pressure;
- less than 5% host memory available for 2 minutes — **critical platform pressure**;
- less than 15% writable filesystem capacity available for 15 minutes — warning;
- less than 5% writable filesystem capacity available for 5 minutes — **critical**.

Exporter/collector loss is deliberately not a critical TrueNAS outage signal.
Direct platform/service checks remain authoritative for current availability.
Critical alerts are reserved for actual platform pressure/capacity symptoms.

Stable recording rules provide a bounded backend contract for future UI/API
consumers:

```promql
nabla:core:truenas_memory_available_ratio
nabla:core:truenas_cpu_busy_ratio
nabla:telemetry:truenas_node_up
nabla:telemetry:truenas_cadvisor_up
nabla:telemetry:pfsense_metrics_up
nabla:core:pfsense_memory_available_ratio
nabla:telemetry:akvorado_inlet_up
nabla:telemetry:akvorado_outlet_up
nabla:observability:prometheus_up
```

The `nabla:telemetry:*` series describe evidence coverage, not the health of
the observed platform. A missing exporter must render as **telemetry
unavailable / blind spot**, not as TrueNAS or pfSense down.

Filesystem/ZFS capacity is intentionally not collapsed into one stable
recording rule yet. First inspect the actual TrueNAS filesystem/ZFS label set
so an irrelevant mount cannot become the fleet-wide minimum by accident.

### NetFlow/IPFIX pipeline metrics

The TrueNAS Prometheus instance also scrapes Akvorado's native Inlet and Outlet
Prometheus endpoints. This keeps flow monitoring off the memory-constrained
Netgate while still giving historical visibility into the complete path:

```text
pfSense pflow/IPFIX
  -> Akvorado Inlet
  -> Kafka
  -> Akvorado Outlet
  -> ClickHouse
```

The primary jobs are:

```promql
up{job="akvorado_inlet"}
up{job="akvorado_outlet"}
```

The stable recording rules are:

```promql
nabla:telemetry:akvorado_inlet_up
nabla:telemetry:akvorado_outlet_up
nabla:network_flow:pfsense_packets_per_second
nabla:network_flow:pfsense_bytes_per_second
nabla:network_flow:pfsense_kafka_messages_per_second
nabla:network_flow:outlet_kafka_messages_per_second
nabla:network_flow:clickhouse_flows_per_second
nabla:network_flow:clickhouse_batches_per_second
```

Treat these layers separately:

- missing Akvorado metrics is a telemetry blind spot;
- a missing/silent exporter is a flow-export degradation;
- UDP drops/errors are collector pressure;
- Kafka errors indicate transport failure inside the pipeline;
- ClickHouse errors/stalled batches indicate persistence failure;
- none of these signals by itself means PF/routing is down.

The provisioned Grafana dashboard `pfSense NetFlow/IPFIX → Akvorado` is the
operator drill-down. Cloudflare Network Flow remains an independent external
consumer of the second pflow exporter and should be used as corroborating
evidence, not as the local Akvorado health source.

### Gatus synthetic service metrics

Gatus exposes the generated black-box checks as Prometheus metrics on
`/metrics`. Prometheus scrapes that endpoint as `job="gatus"`.

Every generated endpoint carries a stable `nabla_monitor_id`. Only endpoints
backed by declared service-local `x-nabla` metadata — the same contract used
to generate `catalog/generated/operator-inventory.json` — additionally carry `nabla_service_id`.
Fallback Compose monitors and static logical/core probes therefore remain
visible without being mislabeled as services. Stable service recording rules
expose:

```promql
nabla:telemetry:gatus_up
nabla:service:synthetic_probe_success
nabla:service:synthetic_probe_duration_seconds
nabla:service:synthetic_availability_ratio_5m
```

The `nabla:service:*` rules select only series with `nabla_service_id` and
preserve the Gatus `type` label. In particular, `type="TCP"`
means transport reachability only; it must not be promoted to application
health. HTTP health/readiness probes provide stronger synthetic evidence but
remain black-box observations from Gatus, not real request traffic.

Loss of Gatus or its Prometheus scrape is a telemetry blind spot. It must not
overwrite a still-successful direct service check.

### Runtime acceptance

After deployment, validate:

```promql
up{job="prometheus"}
up{job="truenas_node"}
up{job="truenas_cadvisor"}
```

Then inspect the actual ZFS/filesystem label set before relying on capacity
alerts for notification routing.

Do not assume every node-exporter filesystem series maps one-to-one to a ZFS
dataset until verified on the deployed TrueNAS host.

## Functional exporters

Exporters exist to detect broken data paths even when containers, ports and
basic healthchecks remain green.

### Design rule

Prefer the service's native metrics surface first, then a thin exporter. Do
not add an exporter only to reproduce a TCP/HTTP healthcheck that already
exists. The useful evidence hierarchy is:

1. process/container state;
2. protocol readiness;
3. queue/backlog/consumer membership;
4. successful end-to-end work;
5. durable downstream result.

An incident is not closed at level 1 or 2 when the service is a pipeline
component. Functional recovery always comes before new telemetry. Before
deploying a new receiver/exporter on TrueNAS, run:

```bash
sudo bash scripts/truenas/check-observability-exporter-conflicts.sh --check
```

TrueNAS 26 uses Netdata internally for system reporting; its Reporting
Exporter path is Graphite (`172.17.0.57:2003`) and disabled. It is not an
application StatsD receiver. The 2026-09-11 preflight found ports `8125`,
`9125` and `9102` free for a future StatsD exporter.

### Sentry / Taskbroker / Taskworker

`recover-sentry-taskbroker.sh` validates the bind-mounted
`/etc/taskbroker/config.yml` before restarting: an explicit non-loopback
`statsd_addr` must resolve from the Sentry network or the restart is refused.
After restart, `restarting`/`exited`/`dead` is a fast failure and Taskworker
must reach `taskbroker:50051`. The repository configuration intentionally
declares no `statsd_addr` (effective default `127.0.0.1:8126`): an
unresolvable StatsD hostname makes Taskbroker panic in `src/metrics.rs`
(`exit=101` restart loop).

A repository-managed `statsd-exporter` remains a candidate design if an
observability gap remains:

```text
Sentry / Taskbroker -> statsd-exporter:9125 (Docker intranet only)
                              |
                              v
                     Prometheus :9102
```

Requirements: no LAN publication of unauthenticated StatsD ingestion, only the
Prometheus exposition host-published, pinned exporter version, metric names
validated against the running Sentry/Taskbroker version before alerting, and no
Sentry startup dependency on a DNS name absent from the Docker network.
StatsD accelerates diagnosis; it never replaces the end-to-end Sentry smoke.

### Kafka

`kafka-exporter` belongs to the Kafka service boundary: it lives in
`apps/kafka/compose.yml` beside the broker (`danielqsj/kafka-exporter`,
`:9308`), waits for Kafka health and is bound to TrueNAS App ID `kafka`.
Prometheus scrapes it as job `kafka_exporter`;
`apps/prometheus/rules/sentry-kafka.rules.yml` holds the Taskbroker
membership/lag alerts. Changing it is a Kafka App lifecycle mutation: use a
controlled Kafka App update window, never during a Sentry recovery.

Primary metrics: `kafka_consumergroup_members`, `kafka_consumergroup_lag`,
`kafka_consumergroup_current_offset`, topic/partition offsets and broker
count. Add a JMX exporter only if broker-internal metrics are needed once
consumer membership/lag is observable.

### Suricata

No dedicated exporter. Suricata 8 already emits periodic statistics and EVE
`stats` records:

```text
Suricata eve.json -> Alloy -> Loki -> Grafana
                  -> CrowdSec acquisition
```

Prove recent `event_type=stats` records, then build Loki panels and alerts for
capture drops, decoder errors and EVE freshness, and prove that CrowdSec and
Alloy both advance while Suricata writes EVE. Introduce a Prometheus exporter
only if Loki-derived statistics are insufficient.

Coded on 29/11/2026:

- **Rotation**: the image's logrotate file was never run (`/etc/cron.daily` is
  empty) and `eve.json` had reached 75 GB, `stats.log` 7 GB. The entrypoint now
  writes its own config (daily or past 1 GB, 7 kept, no compression since ZFS
  lz4 already compresses) and an hourly `/etc/cron.d/nabla-logrotate`;
  `suricatasc -c reopen-log-files` makes Suricata reopen. `eve.json.1` does not
  match the Alloy glob, and CrowdSec's file tail reopens the renamed file.
  `logrotate -d` against the live container: OK.
- **Dashboard** `Suricata IDS` (`config/dashboards/security/suricata.json`):
  alerts by severity, event types, top signatures and hosts, DNS names and TLS
  SNI per client, last severity 1-2 alerts; `host` variable (172.17.0.57 =
  the workstation, mirrored in VXLAN by ansible-workstation W04). Loki
  `max_query_series` is raised to 5000 for the DNS panel.
- **Alerts** (`config/loki-rules/suricata.yml`, Loki ruler -> Alertmanager ->
  Slack): severity 1 anywhere, severity 2 involving the workstation, and no
  EVE event for 20 minutes.

### ntopng

ntopng Community has no Prometheus endpoint and keeps its history in RAM and
RRD. `apps/ntopng-exporter` (aauren/ntopng-exporter, unprivileged ntopng user
`nabla-exporter` limited to the LAN networks) serves hosts, `br0` and L7
protocol metrics on `172.17.0.24:9475`, scraped by the Prometheus job `ntopng`
into Mimir.

### Wazuh

`scripts/truenas/diagnose-wazuh.sh` reads the official manager state files
`/var/ossec/var/run/wazuh-remoted.state` and `wazuh-analysisd.state` without
API credentials: queue usage, discarded messages, received/processed/dropped
events and EPS. A community Prometheus exporter stays deferred until a
least-privilege API identity, credential handling and metric cardinality are
reviewed.

### Existing surfaces worth using first

TrueNAS node exporter, PostgreSQL exporter, pfSense exporter (intentionally
slow 300 s cadence to avoid pfREST fan-out on the Netgate), CrowdSec metrics,
ClickHouse `/metrics`, OpenSearch exporters, Akvorado inlet/outlet metrics and
Grafana/Alloy/Loki/Mimir/Tempo/Alertmanager self-metrics. Reconcile
connection-refused targets before adding broad exporter coverage; Mimir
`:9009` comes first because Prometheus remote-write depends on it.

## Direct Talos/Kubernetes gate

`scripts/talos/validate-cluster.sh` is the independent direct path. It is
read-only and now checks:

- Talos API/version on the control-plane and workers;
- kubelet `Running` / `OK` on the control-plane and both workers;
- etcd service `Running` / `OK`;
- `talosctl etcd status` succeeds;
- Talos `/var` usage telemetry is readable on every node;
- Kubernetes `/readyz` succeeds;
- expected Kubernetes node count is 3;
- all expected nodes are `Ready`;
- no node reports `DiskPressure=True`;
- no node reports `MemoryPressure=True`;
- no node reports `PIDPressure=True`;
- no node reports `NetworkUnavailable=True`;
- the current topology contains exactly one etcd member.

The gate deliberately performs no apply, reboot, drain, defrag, repair,
bootstrap or machine-config mutation.

## Disk and EPHEMERAL capacity

Talos `/var` lives on EPHEMERAL storage and is particularly relevant because it
contains runtime state such as logs/images/containers and etcd data on the
control-plane.

The direct gate currently verifies that `talosctl usage /var -H` is readable
and relies on Kubernetes `DiskPressure` for a coarse failure signal.

That is not sufficient for capacity planning. Add historical free-space metrics
before considering this item complete.

Target outcomes:

- bytes/percent available for each Talos node EPHEMERAL volume;
- warning and critical thresholds;
- growth trend;
- time-to-exhaustion when meaningful;
- explicit control-plane/etcd disk pressure attribution.

## etcd

Direct evidence remains authoritative:

```bash
talosctl --nodes 172.17.0.50 etcd members
talosctl --nodes 172.17.0.50 etcd status
talosctl --nodes 172.17.0.50 etcd alarm list
```

For the current single-control-plane cluster, loss of the sole etcd member is a
critical control-plane failure.

Future metrics should cover:

- `etcd_server_has_leader`;
- unexpected leader changes;
- failed proposals;
- database total/in-use size;
- backend quota pressure;
- WAL/fsync latency;
- peer RTT if the control-plane becomes multi-node.

Talos can expose etcd metrics on TCP/2381. Do not broadly expose this endpoint.
Only enable it together with a reviewed Talos ingress rule restricted to the
monitoring source.

Keep direct `talosctl` checks even after Prometheus scraping exists.

## Kubernetes metrics

Preferred staged implementation:

1. keep the direct `validate-cluster.sh` gate;
2. deploy metrics-server for Kubernetes Resource Metrics / `kubectl top`;
3. deploy kube-state-metrics for object/state metrics;
4. collect authenticated kubelet/resource metrics;
5. expose etcd metrics only to the monitoring source;
6. send historical metrics into the existing Prometheus/Mimir/Grafana path.

The preferred architecture is for the existing TrueNAS Prometheus to scrape the
cluster using a dedicated least-privilege service account and trusted CA.

If external discovery/routing proves unnecessarily fragile, use an in-cluster
**collector-only** Prometheus or Alloy with short/no local retention and
remote-write to the existing Mimir. Do not create another long-term monitoring
stack.

Useful Kubernetes alerts include:

- API readiness failure;
- expected node count mismatch;
- node not `Ready`;
- `DiskPressure`, `MemoryPressure`, `PIDPressure`;
- kube-system workload unavailable;
- excessive restart/crash-loop rate;
- PVC stuck `Pending`;
- storage/CNI/DNS failures.

## FastAPI Sample aggregation

The TrueNAS-local FastAPI Sample instance is the intended LAN-side aggregator.

It can combine:

- sanitized TrueNAS JSON-RPC evidence;
- direct Talos health;
- Kubernetes API state;
- selected Prometheus instant queries.

Do not give FastAPI Cloud public access to Prometheus, the Kubernetes API,
Talos API or the TrueNAS management API merely to populate the health board.

Target flow:

```text
TrueNAS / Talos / Kubernetes APIs
             |
             +---- direct evidence
             |
Prometheus --+
             v
local FastAPI Sample
             |
             +---- sanitized bounded health model
             v
service-first health board / protected relay
```

Prometheus queries used by FastAPI Sample must be:

- fixed server-side queries;
- low-cardinality;
- bounded;
- protected by short timeouts;
- cached for a short TTL;
- attributed to a freshness/source timestamp.

Never expose an arbitrary PromQL proxy in the public API.

The service-first presentation is now implemented by
`AlbanAndrieu/fastapi-sample#196`. A later application-side metrics
aggregation change should consume only fixed `nabla:*` recording rules from
the trusted LAN; no separate follow-up PR number is reserved yet.

### Prometheus -> FastAPI Sample contract

The repository declares the scrape jobs `gatus` (`172.17.0.24:8085/metrics`),
`fastapi_sample` (`:8091/metrics`), `postgres_exporter` (`:9187`),
`redis_exporter` (`redis_exporter:9121`), `pfsense_exporter` (`:9945` proxy,
300 s), `crowdsec` (`:6060`) and `truenas_node` (`:9100`). This is declared
state, not proof of successful scrapes. No `cloudflare_exporter` job exists:
never invent Cloudflare data or expose an API token in `/metrics`.

FastAPI Sample (`nabla/api/platform_metrics.py`,
`nabla/api/topology_telemetry.py`) reads the `nabla:core:*` rules,
`nabla:telemetry:gatus_up`, Gatus synthetic probe metrics,
`pfsense_metrics_up` and Akvorado/cAdvisor flows. It does not yet consume
Postgres/Redis functional state or a normalized CrowdSec/Cloudflare collection
state; that consumption gap differs from a missing or broken exporter.

`apps/prometheus/rules/nabla-core.rules.yml` exports for the consumer:

- `nabla:telemetry:service_exporter_up{job=...}`: scrape state for Gatus,
  FastAPI, PostgreSQL, Redis, pfSense, CrowdSec, Cloudflare (when a job
  exists) and node-exporter;
- `nabla:telemetry:postgres_functional_up` from `pg_up`;
- `nabla:telemetry:redis_functional_up` from `redis_up`.

These rules produce no series for an undeployed exporter. `up=1` only proves
the metrics endpoint answers; functional series and end-to-end checks remain
required. Consumer changes belong to the `fastapi-sample` repository and must
treat `not_declared`/`no_up_series`/`scrape_down`/`metric_present` as
observability evidence, never as a service DOWN.

Known gaps: confirm `gatus_results_total` carries `nabla_service_id` and
`type` for every real monitor; deploy the PostgreSQL exporter with a dedicated
read-only SQL identity and no startup dependency on PostgreSQL; prove
`redis_exporter:9121` resolves from the Prometheus network; confirm cAdvisor
collection before showing container CPU/RAM.

### Coverage audit and scrape interpretation

```bash
python3 scripts/prometheus/audit-telemetry-coverage.py
# Optional live mode from the trusted LAN:
python3 scripts/prometheus/audit-telemetry-coverage.py \
  --prometheus-url http://172.17.0.24:9090
```

The audit treats each job as a **set of targets** and reports `targets_up` and
`targets_total` from valid `up` samples. Mixed reachable and unreachable
targets give `scrape_partial`, not `scrape_up`; malformed or nonfinite samples
give `query_unavailable`; an empty vector is `no_up_series`, not evidence of
health. `metric_present=true` does not override `scrape_partial`. No service is
declared DOWN solely because of a scrape failure.

Query boundary: the audit is an opt-in, read-only diagnostic, not a general
PromQL client. Its only origin is an explicit loopback/TrueNAS LAN HTTP
endpoint; it disables ambient proxies and **does not follow redirects**, so an
internal query cannot be forwarded to an untrusted endpoint. Responses are
capped at 1 MiB, must be a Prometheus instant vector and are aggregated
without printing labels or series. A redirect, non-vector payload or
connection failure means `query_unavailable`. It reads no secrets, user labels,
HTTP bodies or logs, never modifies Prometheus and never calls pfSense
directly.

## Hardening follow-ups

### P0 — validate TrueNAS metrics

- [ ] deploy the Prometheus changes;
- [ ] verify `up{job="truenas_node"} == 1`;
- [ ] if cAdvisor is intentionally enabled, verify `up{job="truenas_cadvisor"} == 1`; keep it optional during TrueNAS I/O-pressure recovery;
- [ ] inspect ZFS/filesystem labels;
- [ ] validate warning/critical filesystem expressions against real series;
- [ ] configure a real Alertmanager receiver before relying on notification delivery.

### P1 — harden metric endpoints

No other repository consumer currently requires host ports 9100 or 8089.

After runtime acceptance:

- [ ] confirm no external operational consumer depends on them;
- [ ] move node-exporter/cAdvisor behind a private monitoring network where practical;
- [ ] scrape by service DNS instead of publishing metric endpoints broadly on the host;
- [ ] evaluate migration of cAdvisor from the legacy GCR image location separately.

### P2 — extend direct Talos health

- [x] validate control-plane/worker kubelets;
- [x] validate Kubernetes API readiness;
- [x] validate node Ready count;
- [x] reject Kubernetes node pressure;
- [x] validate current etcd membership/status;
- [ ] validate etcd alarms without brittle human-table parsing;
- [ ] add explicit quantitative EPHEMERAL free-space thresholds;
- [ ] validate Kubernetes DNS and pod-to-pod / pod-to-service networking;
- [ ] validate storage once democratic-csi is introduced.

### P3 — Kubernetes/etcd metrics

- [ ] deploy metrics-server;
- [ ] deploy kube-state-metrics;
- [ ] define least-privilege Prometheus RBAC;
- [ ] collect kubelet/resource metrics;
- [ ] securely expose etcd 2381 metrics;
- [ ] add Grafana views backed by Mimir.

### P4 — service-first health board metrics

- [x] establish stable initial TrueNAS/pfSense/telemetry recording names under
      `nabla:core:*`, `nabla:telemetry:*` and
      `nabla:observability:*`;
- [ ] service outcome metrics: availability/errors/latency/traffic;
- [ ] core metrics: capacity/pressure/component state, adding Kubernetes/etcd
      after their authenticated scrape paths exist;
- [ ] security-control health separate from security posture;
- [ ] retain evidence provenance and freshness in the UI;
- [ ] ensure telemetry failures never overwrite direct service health;
- [ ] expose only fixed/bounded server-side metric queries to the health UI,
      never an arbitrary PromQL proxy.

## References

- Talos v1.13 CLI: https://docs.siderolabs.com/talos/v1.13/reference/cli
- Talos etcd maintenance: https://docs.siderolabs.com/talos/v1.13/build-and-extend-talos/cluster-operations-and-maintenance/etcd-maintenance
- Talos etcd metrics: https://docs.siderolabs.com/kubernetes-guides/monitoring-and-observability/etcd-metrics
- Talos storage resources: https://docs.siderolabs.com/talos/v1.13/configure-your-talos-cluster/storage-and-disk-management/disk-management/resources
- Kubernetes node metrics: https://kubernetes.io/docs/reference/instrumentation/node-metrics/
- TrueNAS 26 API: https://api.truenas.com/v26.0/
