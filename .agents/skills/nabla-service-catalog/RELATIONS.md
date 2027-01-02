# Catalog relations and canonical dependency identity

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
