# Catalog metadata and legacy compatibility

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
