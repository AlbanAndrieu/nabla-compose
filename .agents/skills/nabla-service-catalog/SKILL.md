---
name: nabla-service-catalog
description: Keep Docker Compose applications synchronized with the Nabla service inventory and dependency topology.
---

# Nabla service catalog

## Backstage catalog authority with external skills

Read `AGENTS.md` and `docs/agent-skills-architecture.md` before
applying generic `docker-compose-patterns` or `kubernetes-specialist`
examples. The **Nabla catalog remains authoritative** for stable
`entityRef`, `catalogRevision`, declared relationships, desired
exposure and service icon filenames. Do not create a second inventory,
guess DNS/ports from names, or copy unrelated dependencies into Compose.

The future Talos/Kubernetes target consumes these identities and
relationships. An external Kubernetes manifest may propose RBAC, security
contexts, probes or PVCs, but it must not silently replace existing
democratic-csi/TrueNAS NFS storage, ingress or policies. TrueNAS runtime,
FastAPI observed health and the website's presentation are different
domains. An ambiguous or absent observation remains `unknown` in the
SERVICE DTO. A declared `RUNNING` App is not proof of a successful probe.

For a conflict, preserve the existing decision and record the proposed
change for explicit review. Keep `x-nabla` only for the documented
transitional compatibility contract; do not promote it into an extra
Backstage catalog.

Use this skill whenever adding, renaming, removing, materially reconnecting a
service in an `apps/**/compose.yml` file, or migrating its runtime
`.env/.env.secrets` contract.

## Backstage v2 transition contract

Native Backstage `apps/<service>/catalog-info.yaml` is the target authoring
source for identity, ownership, lifecycle and standard relations. During the
pre-cutover period, existing `x-nabla` metadata remains a compatibility input
for current generators/consumers; **do not delete it service-by-service**.

Whenever P0.3 changes a service's runtime env path, prepare the Backstage
descriptor and Compose entity-ref label in the same migration bundle:

```bash
python scripts/check-service-migration-bundle.py --app <service>
```

Keep standard Backstage relations in `catalog-info.yaml` when their target
entity already resolves. A required dependency is declared once, in
`spec.dependsOn`: the generator derives the topology `dependsOn` relation
(`strength: required`) from it, so never copy it into `x-nabla.relations`.
Keep an `x-nabla` relation only for a nuance `spec.dependsOn` cannot carry
(`strength: optional`, `observedBy`, `exposedBy`, `providesApi`, `partOf`). If a legacy logical target is not materialized yet,
keep the proven legacy relation until that target can be represented without an
unresolved Backstage or runtime binding. Avoid inventing placeholder entities
only to make the graph green.

## Required compatibility metadata

Until the coordinated v2 cutover removes the legacy generator contract, every
newly tracked runtime service must normally define the minimum service-local
`x-nabla` compatibility block with:

- `id`: stable lowercase identifier; a **new** `id` has no dash (`uptimekuma`), existing kebab-case ids stay until a planned migration (see the naming rule in `docker-compose-orchestration`);
- `name`: human-readable service name;
- `kind`: architectural role;
- `category`: catalog grouping;
- `presentationRole`: optional UI intent, one of `service`, `core`, or `support`; prefer `service` for user-facing/lab capabilities, `core` for shared platform foundations, and `support` for auxiliary tooling;
- `criticality`: optional operator-urgency tier aligned with OpenTelemetry `service.criticality`: `critical`, `high`, `medium`, or `low`; this does **not** replace dependency `strength` and must not be used to invent outage propagation. Explicit `presentationRole: core` is intentionally narrow and is normalized to `critical`; use topology/kind or another role for shared components that are important but not foundational;
- `status`: optional declared operational intent: `active`, `planned`, or `disabled`. Missing metadata falls back to `active`. `planned` retains code/topology for future activation without making absence a runtime incident. `disabled` keeps code while excluding the service from normal initialization/reboot expectations unless an operator explicitly overrides it for a bounded test;
- `securityFunctions`: optional non-empty list of NIST CSF 2.0 functions: `govern`, `identify`, `protect`, `detect`, `respond`, `recover`. Use it only when repository/runtime evidence shows that the component is intentionally used to experiment with that cybersecurity function; component presence does not prove control effectiveness, maturity, health, or dependency impact;
- `runtime.provider`: normally `truenas-app` for services deployed from this repository;
- `runtime.containerService`: exact Compose service key.

Use document-level `x-nabla.nodes` only for logical or external dependencies that do not have their own tracked Compose service, such as an external firewall or database. Use document-level `x-nabla.relations` when a relationship is between logical/infrastructure nodes rather than owned by one Compose service, for example `Docker hostedBy TrueNAS`.

The generator derives a required `service hostedBy docker` relation automatically when a service declares `runtime.provider: truenas-app` together with `runtime.containerService`. Do not duplicate that placement edge on every service; keep `Docker hostedBy TrueNAS` as an explicit document-level infrastructure relation.

## Shared-service identity and reuse

Load `.agents/skills/docker-compose-orchestration/SKILL.md` when a service introduces or changes a supporting dependency. The repository follows a **reuse-first** architecture: a compatible shared platform service is preferred over an application-local duplicate.

When a workload reuses shared infrastructure, point its relation to the **canonical shared node** already present in the topology, for example:

- `postgresql` for the shared PostgreSQL service;
- `redis` for shared Redis;
- `clickhouse` for shared ClickHouse;
- `influxdb` for shared InfluxDB;
- `opensearch` for compatible search/index consumers.

Do not invent `myapp-postgres`, `myapp-redis`, `myapp-clickhouse`, `myapp-elasticsearch`, or equivalent catalog nodes merely because an upstream sample Compose bundles them. First prove whether the canonical shared service satisfies the consumer's version, protocol/API, extension/plugin, global-setting, persistence and isolation requirements.

If a dedicated instance is genuinely required, document the incompatibility in the service README/PR and make the dedicated topology node explicit. Sentry's dedicated ClickHouse is the reference exception because runtime compatibility testing established a conflicting Snuba/global-setting requirement. A duplicated node without equivalent evidence is architectural debt.

Relations should also show the actual semantic dependency: use `storesIn` for durable databases/index stores, `dependsOn` for a required generic dependency, and another relation type when it more accurately describes the contract.

## Dependency model

Model architecture independently from Compose lifecycle ordering. Do not use `depends_on` as a substitute for catalog relations.

Use the existing relation vocabulary:

- `dependsOn`: functional runtime/data dependency;
- `consumesApi`: calls an API exposed by the target;
- `providesApi`: exposes an API used by the target;
- `partOf`: workload belongs to a larger logical system;
- `hostedBy`: workload/runtime is structurally placed on the target runtime or host; this describes placement, not an application protocol dependency or a health-propagation rule;
- `routesTo`: selects or forwards work to the target;
- `observedBy`: exports telemetry/metrics/logs observed by the target;
- `storesIn`: writes durable data or telemetry to the target;
- `authenticatesVia`: delegates authentication to the target;
- `exposedBy`: target proxies or exposes the source;
- `automates`: source orchestrates work in the target.

Every relation must include `strength: required|optional` and should include concrete `evidence` pointing to the configuration that proves the relationship. Do not invent dependencies merely to make the graph look complete. Keep `hostedBy` separate from `dependsOn`/`partOf`: hosting should contribute to infrastructure impact analysis without pretending the host is a functional service dependency.

Presentation role, criticality, security function and dependency strength answer different questions:

- `presentationRole` decides where an entity belongs in operator-facing views;
- `criticality` expresses how urgently operators should care about its own failure;
- `status` expresses declared operational intent and is independent from observed runtime health; consumers must use `active` as the fallback when the field is absent;
- `securityFunctions` describes which NIST CSF 2.0 functions the component is deliberately used to experiment with; it is navigation/coverage metadata, not an effectiveness or maturity score;
- relation `strength` expresses whether a dependent actually requires the target to function.

A high observability component such as Prometheus can therefore be operationally important without making every monitored service functionally unavailable when Prometheus itself is down. Reserve explicit `core` for foundations whose loss represents a broad platform failure domain (for example TrueNAS, pfSense, Docker, Talos, Kubernetes, etcd and critical ingress/networking components).

## Generated contracts

Never hand-edit `catalog/generated/operator-inventory.json` as the source of truth. After Compose metadata or static logical nodes/relations change, run:

```bash
python scripts/generate-service-topology.py
python scripts/generate-service-topology.py --check
```

Review both generated files and ensure all relation sources and targets resolve to known nodes.

## Dashboard and monitoring consumers

Homarr, Heimdall, Gatus, Uptime Kuma/AutoKuma and future portals or status pages are consumers of the Nabla catalog, not independent service inventories.

When implementing or updating one of these integrations:

- derive identity, name, category, URL, description, icon and declared `status` from `x-nabla` / `catalog/generated/operator-inventory.json`; treat missing status as `active`;
- use stable `x-nabla.id` values as reconciliation identifiers;
- do not make a Homarr board, Heimdall database/export, Gatus YAML file, Uptime Kuma database, AutoKuma file or Docker label the authoritative service definition;
- do not infer a health endpoint merely from a dashboard `url`;
- add validated `x-nabla` monitoring metadata before generating health-monitor definitions;
- keep credentials and API tokens in runtime secret/environment providers, never in catalog metadata or generated consumer files;
- make generated consumer artifacts deterministic and include them in the quality gate when they become repository-managed outputs;
- avoid destructive synchronization by default; deletion from a consumer requires an explicit reconciliation policy.

See `docs/service-catalog-consumers.md` for the current Homarr, Heimdall, Gatus and Uptime Kuma integration strategy and MCP choices.

## Validation

Validate each changed Compose file with:

```bash
docker compose --project-directory "$(dirname FILE)" -f FILE config --quiet --no-interpolate --no-env-resolution
```

Before publishing, run the repository quality gate:

```bash
bash scripts/quality-gate.sh
```

A new or migrated application is not complete until its Compose configuration,
Backstage descriptor/entity-ref binding, transitional `x-nabla` compatibility
metadata, generated contracts, dependency graph and repository-managed consumer
artifacts are synchronized.
