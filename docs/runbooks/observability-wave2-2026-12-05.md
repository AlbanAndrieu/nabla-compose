# H05 — Observability wave 2, version bumps staged (5 December 2026)

> **CODED only, L2/L3 Workstation and TrueNAS runtime `NOT_RUN`.** This is a preparatory Draft PR: no deployment, no restart, no dataset access, no changes to Cloudflare Access, secrets, TLS or NAS profiles. Owner's execution order remains **H17 → H05 → H13 → H10 → H04 → H19 → H18**; H17 must be independently received before declaring H05 accepted.

## Stable upstream releases checked on 5 December

| Service | Previously declared | Proposed | Release evidence / reason |
| --- | --- | --- | --- |
| **Gatus** | `ghcr.io/twin/gatus:v5.36.0` | `v5.38.0` | [Gatus v5.38.0 (28 Oct)](https://github.com/TwiN/gatus/releases/tag/v5.38.0): maintenance-window validation, Telegram token redaction, OIDC diagnostics, WebSocket read/write timeouts, SSH authentication; no new alert provider is enabled by this PR |
| **Prometheus** | `prom/prometheus:v3.13.2` | `v3.16.0` | [Prometheus v3.16.0 (5 Nov)](https://github.com/prometheus/prometheus/releases/tag/v3.16.0): TSDB/WAL and native histogram fixes, scrape/remote-write performance, PromQL query-cost feature **opt-in** |
| **Loki** | `grafana/loki:3.7.6` | `3.7.11` | [Loki v3.7.11 (27 Nov)](https://github.com/grafana/loki/releases/tag/v3.7.11): compactor FD leak, query worker recovery, HTTP time range validation, security-related containerd update; **stay on 3.7.x**, do not pull 4.0 |

All three releases are over 7 days old as of 5 December. Registry presence, platform images and digest equivalence have **not** been verified; GitHub releases alone do not prove availability on TrueNAS.

## Why CI must change in the same commit

- `apps/prometheus/compose.yml` and `scripts/prometheus/check-config.sh` must select the same default `PROMETHEUS_IMG`.
- `.github/workflows/observability-ci.yml` uses real container images for `promtool` and `loki -verify-config=true`; testing the old versions would give false confidence.
- The observability workflow now reacts to changes in `apps/gatus/**`, the shared Prometheus validator and the new offline version contract.
- Release 3.16 removes deprecated Remote Write 2.0 metadata counters and changes experimental search/PromQL sample accounting; validate dashboards and PromQL alerts before accepting. A repository search did **not** find the retired counter names, but live dashboards are not inspected.

## Planned operator waves (never automatic)

1. **Preflight, read-only**: obtain `git rev-parse HEAD`, image IDs/digests and versions from `app.query`, healthy target baselines, Gatus DNS answers via Pi-hole, Loki ingestion/query and Prometheus rule evaluations; collect private screenshots/JSON with UTC dates. Validate tags and TrueNAS architecture on the actual registry.
2. **Loki (3.7.11)**: take a recoverable ZFS snapshot of `/mnt/cpool/loki` and preserve previous image digest; follow the existing TrueNAS App update `--check` flow. After explicit approval, check `/ready`, query logs, retention and CrowdSec ingestion from Loki. Roll back using **verified previous** image/dataset if necessary; never use `docker compose down -v`.
3. **Gatus (5.38.0)**: snapshot `/mnt/cpool/gatus`, preserve `/mnt/cpool/secrets/runtime/gatus` access rules and generated config. Verify DNS via `172.17.0.24`, maintenance windows, monitoring freshness, alert delivery and Cloudflare Access refusals. Roll back to the old known digest on regression.
4. **Prometheus (3.16.0)**: snapshot `/mnt/cpool/prometheus/data`, export current rules/config and prior image/digest. Run `promtool check config`, `promtool check rules`, verify scrapes, API, alerts, remote_write and query parity. Check for removed `prometheus_remote_storage_metadata_*` series in Grafana dashboards. Back out on WAL/TSDB incompatibility only after a **tested** restore plan (do not assume an old binary can read newly written state).
5. **H05 receipt**: compare Gatus/Prometheus with TrueNAS `app.query`, FastAPI Sample and Cloud/TrueNAS service IDs on the same UTC window. `DENIED`, `STALE`, `NOT_RUN`, schedule-stopped and profile-inactive are **not** `DOWN`. Never elevate `H05` to `ACCEPTED` solely from a green CI job.

## Local validation from a **real** workstation checkout

```bash
cd /chemin/absolu/nabla-compose
python3 -m unittest -q tests.test_observability_wave2_versions
python3 -m pytest -q tests/test_prometheus_quality_gate_contract.py
python3 -m unittest -q tests.test_observability_contract
bash scripts/prometheus/check-config.sh
mise run agent-pre-push
```

The `promtool` command requires Docker and the workstation's real checkout; `docker compose config` with TrueNAS-only env files may require a separate authorized host-side preflight. This document introduces no runtime permission to mutate a TrueNAS App. **CODED != TESTED != DEPLOYED != ACCEPTED.**

## Other upgrade candidates — distinct PRs, no blind bulk update

- **Security-sensitive app migrations**: Sentry `26.8.0 → 26.11.0` (Sentry/Snuba/Relay/Taskbroker versions, migrations and ClickHouse); Langfuse `4.30.0 → 4.94.0` (PostgreSQL/ClickHouse/Redis and worker parity), Open WebUI `0.11.0 → 0.13.5` (database, permissions, model proxy). Require backups and compatibility checks.
- **Too recent for seven-day policy**: Scanopy `0.19.5 → 0.20.2`, Uptime Kuma `2.5.10-rootless → 2.5.13`, and LiteLLM `v1.112.2` (release 4 Dec); ensure rootless/platform image variants before deciding.
- **Floating tags**: n8n `latest`, LiteLLM `main-stable`, workstation Ollama `latest`, Pi-hole/Redis exporters. Record running digests first and pin reproducible versions; never infer installed versions from floating declarations.
- **DNS/sécurité** : Pi-hole `2026.07.2 → 2026.11.0` ([release Docker 11 Nov](https://github.com/pi-hole/docker-pi-hole/releases/tag/2026.11.0)) ; Wazuh `4.14.7 → 4.14.11` ([release 25 Nov](https://github.com/wazuh/wazuh/releases/tag/v4.14.11)) pour manager/indexer/dashboard **ensemble**. À préparer en PR séparées : Pi-hole est la dépendance DNS de Gatus et Wazuh contient un indexer persistant ; préserver sauvegardes, règles, clients et rollback.
- **Inventaire/disques** : Scrutiny `0.9.3 → 0.10.0` ([release 1 Nov](https://github.com/AnalogJ/scrutiny/releases/tag/v0.10.0)), vérifier les deux variantes d'images web/collector et le schéma SQLite/Influx avant remplacement ; NetBox Docker `v4.7-5.1.1` et version applicative [4.7.6](https://github.com/netbox-community/netbox/releases/tag/v4.7.6) utilisent deux nomenclatures, comparer le tag de conteneur disponible plutôt que copier le numéro applicatif.
- **À différer, releases de moins de 7 jours ou majors** : Redis `8.8.0 → 8.12.1` (4 Dec, urgence upstream [8.12.1](https://github.com/redis/redis/releases/tag/8.12.1) à analyser si un bug s'applique), Homarr `2.6.0 → 2.16.0` (5 Dec), Dozzle `10.6.3 → 11.6.1` (5 Dec, changement majeur). Ne pas confondre une release avec une image rootless ou des migrations acceptées.
- **Convergences à vérifier** : OpenSearch `2.19.5` (profil security) et Dashboards `3.6.0` sont déclarés dans le même Compose, mais la route normale utilise une image OpenRAG distincte. L'amont annonce [3.10.1](https://github.com/opensearch-project/OpenSearch/releases/tag/3.10.1) ; contrôler le serveur effectivement ciblé par chaque Dashboard et sa compatibilité **avant** migration 2.x → 3.x.
- **Déjà à jour selon le dépôt/release officielle** : Vaultwarden `1.37.5` et Keycloak `26.8.2` ; pas de mise à jour automatique nécessaire sur cette observation source, sans présumer du digest déployé.
- **Developer tools**: `mise.toml` contains `just=1.58.0` vs 1.59.0 and `dagger=0.21.10` vs 0.21.12, plus floating `latest` entries. Changes to `mise.lock` require checksum-verified `mise lock` on Workstation; do not hand-edit generated checksums or mutate a lock without verification. Prettier 3.4.2 → 3.10.2 and Biome 2.4.12 → 2.6.10 require formatting and `package-lock.json` regeneration. MegaLinter v9.6.0 → v10.2.0 is a **major** CI migration.
- Renovate already scans every `apps/*/compose.yml` by its standard Docker Compose file pattern, but `prConcurrentLimit=2` and weekly grouping can delay individual corrections. Validate real Renovate `RENOVATE_TOKEN` and dependency dashboard; `latest` does not provide a reliable reproducible release target.

`NOT_RUN`: the content of this plan and static source checks may be reviewed without runtime access, but none of these new tags has been deployed or accepted in this session.
