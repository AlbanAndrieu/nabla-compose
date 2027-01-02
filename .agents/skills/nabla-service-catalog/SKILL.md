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
service (including image updates) in an `apps/**/compose.yml` file, or migrating its runtime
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

## Conditional authoring references

- New/renamed services, metadata, runtime bindings: [METADATA.md](METADATA.md).
- Added/changed dependencies or topology: [RELATIONS.md](RELATIONS.md).
- Dashboards, monitors, API/UI integrations: [CONSUMERS.md](CONSUMERS.md).

For an image/digest-only upgrade, no need to read these unless the upgrade
changes the service contract. Retain the existing stable entityRef and
metadata; regenerate the projections below. The architecture is reuse-first:
point every shared dependency to the canonical shared node. Use
`spec.dependsOn` for resolved required Backstage dependencies, no duplicate
legacy edges; use `strength: required|optional` and evidence for topology.
Do not confuse placement (`hostedBy`), lifecycle ordering (`depends_on`),
criticality, declared status or observed health.

## Generated contracts

Regenerate, never hand-edit, the four canonical Backstage v2 projections
after **each** Compose image/metadata, catalog source or OpenClaw release
change, and after synchronizing/rebasing conflicting generated files:

```bash
python scripts/generate-catalog-v2-artifacts.py
python scripts/generate-catalog-v2-artifacts.py --check
```

All four files in `catalog/generated/` share the same catalogRevision:
`entities.json`, `homelab.cdx.json`, `identity-map.json`,
`operator-inventory.json`. GitHub Update branch alone does not run generators.
Resolve source conflicts first, preserve the source changes, regenerate from
the final tree. Review the diff and never select a revision by hand.

For legacy topology or repository-managed consumers affected by the change,
run their generators and check modes as required by the local gate
(`generate-service-topology.py`, consumer contracts); see CONSUMERS.md.
Every relation source and target must resolve.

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
