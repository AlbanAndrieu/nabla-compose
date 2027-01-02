---
name: docker-compose-orchestration
description: Apply Nabla-specific Docker Compose conventions for service definitions, networking, TrueNAS storage, runtime environment materialization, shared-service reuse, health, and safe validation.
---

# Nabla Docker Compose orchestration

## Precedence over external Docker Compose skills

Follow the hierarchy in `AGENTS.md` and
`docs/agent-skills-architecture.md` **before** applying any external skill
such as `docker-compose-patterns`. This Nabla skill owns the TrueNAS
architecture; external Docker examples supply optional techniques, not
deployment authority.

- **Persistent data:** use TrueNAS-managed ZFS datasets mounted through
  explicit `/mnt/cpool/<service>/...` bind paths; do not switch to the
  external recommendation to use Docker named volumes by default.
- **Secrets:** use `homelab-secrets`, Vaultwarden, and
  `/mnt/cpool/secrets/runtime/<service>/`; do not create tracked or live
  `apps/<service>/.env` files from a generic Compose template.
- **Networks and dependencies:** preserve reviewed shared networks and
  reuse compatible shared services instead of adding bundled copies of
  Postgres, Redis, Kafka or a proxy.
- **Operation:** never treat `docker compose up/down/restart`, `down -v`,
  `prune` or a TrueNAS middleware action as a configuration check.
  Start with a read-only `--check`, then request explicit runtime approval.

When advice conflicts, follow these Nabla rules and document the conflict.
Neither skill installation nor a generic deployment example can override
`AGENTS.md` or authorize a production change.

Use this skill whenever a task creates, migrates, removes, or materially modifies a Docker Compose service in this repository. A service edit includes changing its image, `environment`, `env_file`, volumes, ports, networks, runtime placement, dependencies, healthcheck, or `x-nabla` metadata.

Read `AGENTS.md` first. Inspect the target Compose file and directly referenced files before widening the search.

## Tolérance de coupure du homelab

L'opérateur a autorisé les coupures temporaires, redémarrages et migrations
réversibles pour expérimenter les versions les plus récentes. Lorsqu'une
mutation runtime est explicitement demandée, ne pas ajouter des étapes
blue/green ni une demande de confirmation par service uniquement pour
garantir la disponibilité. Faire le minimum de préflight utile à la
reproductibilité. Il est acceptable qu'un service prévu ou inutilisé ne
démarre plus tant que sa configuration TLS/certificat sécurisée n'est pas
prête.

La tolérance de downtime **ne couvre pas** la suppression irréversible de
données, la perte de sauvegardes, l'exfiltration de secrets ou l'ouverture de
surfaces d'attaque. Maintenir les contrôles de sécurité et les tests de
configuration. Distinguer systématiquement un fichier Compose modifié du
runtime effectivement déployé.

## Mandatory TrueNAS service architecture

Whenever a service is created or materially modified, preserve the three
planes: tracked Compose/config, application-owned durable ZFS data, and
root-only secret materializations. Vaultwarden bootstrap alone uses
`/mnt/cpool/secrets/bootstrap/vaultwarden/`. A stateless service needs no
dataset. New data/secret paths, presets, env collision handling or migration:
read [RUNTIME-LAYOUT.md](RUNTIME-LAYOUT.md) and `docs/truenas-runtime-layout.md`
before editing; snapshot/rollback for data moves. Never delete/recreate a
non-empty dataset to change its preset.

## Shared-service reuse gate

**Reuse a compatible existing shared service by default.** Check actual
version, protocol/API, extensions, global settings, isolation and persistence
before choosing PostgreSQL, Redis, ClickHouse, InfluxDB, OpenSearch, Kafka,
S3, proxy or identity providers. A duplicate requires a concrete, documented incompatibility
or reviewed isolation need (Sentry's dedicated ClickHouse is the historical
example, not a current deployment instruction). Use least-privileged
identities, canonical secret paths and topology links. For adding/changing
dependencies, read [SHARED-SERVICES.md](SHARED-SERVICES.md).

## Secrets are part of service design

If the service consumes passwords, database credentials, API keys, tokens, encryption/signing/session keys, or OAuth/OIDC material, also read `.agents/skills/homelab-secrets/SKILL.md` before implementing the service.

For a new secret-bearing service:

1. add metadata-only mappings to `config/secrets/manifest.json`;
2. choose preserve/rotate semantics;
3. render to `/mnt/cpool/secrets/runtime/<service>/...`;
4. reference that canonical path explicitly from Compose;
5. never commit or print live values.

Existing legacy `/mnt/cpool/<service>/.env*` and repository-local `.env*` files are migration inputs only. Do not copy their pattern into a new service.

When P0.3 changes one of those runtime-env contracts, do not stop after the
Compose path rewrite. Load the catalog skill and prepare the same service's
Backstage descriptor/entity-ref in the same bounded change, then run:

```bash
python scripts/check-service-migration-bundle.py --app <service>
```

Legacy `x-nabla` remains transitional until the coordinated v2 cutover.

## Repository rules

- Prefer the existing `apps/<service>/compose.yml` pattern and reuse neighboring conventions instead of inventing a parallel layout.
- Name every **new** service without a dash: `apps/<dir>`, Compose project `name`, service key, `container_name`, TrueNAS App, `x-nabla.id`, `entity-ref`, dataset and data path all use lowercase letters and digits only (`postgresbackup`, `fastapisample`, `uptimekuma`, not `uptime-kuma`). Keep the dash in product names, official images (`louislam/uptime-kuma`), provider environment keys, and in existing identifiers, hostnames or paths that already hold data or secrets: renaming those is a migration, not a cleanup ([rename runbook](../../../docs/runbooks/openwebui-homeassistant-canonical-rename.md)).
- Preserve TrueNAS host paths, UID/GID, external networks, ports, and deployment-specific variables unless the task explicitly changes them.
- Prefer pinned image versions/digests where practical and let Renovate handle routine updates. Do not add obsolete Compose `version:` keys.
- Add a real application healthcheck when the application exposes a documented health mechanism. Do not invent `/health` endpoints merely to obtain a green monitor.
- Avoid privileged mode, broad capabilities, host networking, writable host mounts, and direct `/var/run/docker.sock` access unless required and justified. Reuse the existing socket-proxy pattern when it satisfies the need.
- Use `depends_on` only for lifecycle/startup ordering. Model architectural dependencies separately through `x-nabla` catalog relations.

## Service catalog integration

When changing any tracked service (including an image-only upgrade), also read `.agents/skills/nabla-service-catalog/SKILL.md`.
During the v2 preparation period, keep all of these synchronized:

- native `apps/<service>/catalog-info.yaml` identity/standard relations;
- `com.albandrieu.nabla.entity-ref` runtime binding;
- service-local `x-nabla` compatibility metadata only while legacy generators
  still consume it;
- generated `catalog/generated/operator-inventory.json`;
- repository-managed Homarr/Gatus/AutoKuma consumers.

Do not hand-maintain generated consumer inventories as independent sources of
truth, and do not delete `x-nabla` per service before the coordinated v2
cutover.

## Validation

Validate changed Compose files without starting the stack:

```bash
docker compose --project-directory "$(dirname FILE)" \
  -f FILE config --quiet --no-interpolate --no-env-resolution
```

Run the closest focused tests/generators first, then the canonical publication gate before publishing:

```bash
bash scripts/quality-gate.sh
```

Do not use `docker compose up` as syntax/config validation and do not weaken a lint, security, catalog, storage, secret, or Compose check to make validation pass.

## Runtime changes

Starting/stopping services, migrating datasets, or changing production runtime is distinct from validating repository configuration. For runtime/cutover work, load `.agents/skills/homelab-runtime-status/SKILL.md`; for secret-bearing migrations, load `.agents/skills/homelab-secrets/SKILL.md`.

For advanced Docker Compose behavior not covered by repository patterns, retrieve only the relevant official Compose documentation or targeted example needed for that behavior rather than loading broad reference material.
