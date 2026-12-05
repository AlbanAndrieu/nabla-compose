# Préparation à la production des Apps TrueNAS

> Fichier généré par `scripts/truenas/audit-master-readiness.py --write` à partir
> du dépôt seul (aucun appel réseau). Ne pas éditer à la main. Opérations par App :
> [`scripts/truenas/app-ops.sh`](../scripts/truenas/app-ops.sh) ; procédure :
> [runbook](runbooks/production-app-operations.md).

Apps : 97 ; actives : 59 ; planifiées : 25.

## Écarts par type

| Écart | Apps |
| --- | --- |
| `DB_NOT_IN_LOGICAL_BACKUP` | 1 |
| `NO_AVAILABILITY_PROBE` | 25 |
| `NO_DEPLOY_PATH` | 16 |
| `SECRETS_LEGACY_PATH` | 8 |
| `SERVICE_WITHOUT_HEALTHCHECK` | 50 |
| `SNAPSHOT_UNCLASSIFIED` | 1 |

## Matrice

| App | État | Déploiement | Datasets (snapshot) | Secrets | Sonde | Métriques | Sauvegarde BD | Diagnostic | Config as code | Écarts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `2fauth` | active | ❌ | — | n/a | ❌ | — | — | générique | — | `NO_AVAILABILITY_PROBE`, `NO_DEPLOY_PATH` |
| `akvorado` | disabled | custom-apps.yml | `cpool/akvorado` (none (noSnapshot)) | legacy | ✅ | — | — | diagnose-akvorado-config.sh<br>diagnose-akvorado-flow.py | apps/akvorado/config/ | `SECRETS_LEGACY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `apisix` | planned | ❌ | — | n/a | — | — | — | générique | apps/apisix/config/ | `NO_DEPLOY_PATH` |
| `apprise` | active | custom-apps.yml | — | manifest | ❌ | — | — | générique | reconcile-fastapi-apprise-alert-cron.py | `NO_AVAILABILITY_PROBE` |
| `autokuma` | planned | custom-apps.yml | `cpool/autokuma` (app-state) | manifest | — | — | — | générique | bootstrap-autokuma-token.sh<br>render-autokuma-monitors.py | `SERVICE_WITHOUT_HEALTHCHECK` |
| `autoxpose` | active | custom-apps.yml | `cpool/autoxpose` (app-state) | n/a | ✅ | — | — | générique | — | ✅ |
| `bazarr` | planned | deploy-media-stack.sh | `cpool/bazarr` (app-state)<br>`cpool/media` (none (noSnapshot)) | manifest | ✅ | bazarr-exporter | — | générique | — | ✅ |
| `bichon` | active | custom-apps.yml | `cpool/bichon` (app-state) | manifest | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `bitcoind` | active | custom-apps.yml | `cpool/bitcoind` (resync-shortcut) | n/a | ❌ | — | — | générique | — | `NO_AVAILABILITY_PROBE` |
| `cartography` | planned | ❌ | — | manifest | — | — | — | générique | — | `NO_DEPLOY_PATH` |
| `clamav` | active | custom-apps.yml | `cpool/clamav` (❌)<br>`cpool/logs` (none (noSnapshot)) | n/a | ✅ | — | — | générique | — | `SNAPSHOT_UNCLASSIFIED`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `clickhouse` | active | custom-apps.yml | `cpool/clickhouse` (databases)<br>`cpool/logs` (none (noSnapshot)) | manifest | ❌ | clickhouse | — | diagnose-sentry-runtime-clickhouse-credential.sh | apps/clickhouse/config/<br>reconcile-sentry-runtime-clickhouse-credential.sh | `NO_AVAILABILITY_PROBE` |
| `code` | disabled | custom-apps.yml | `cpool/code` (app-state) | manifest | ✅ | — | — | générique | — | ✅ |
| `crowdsec` | active | custom-apps.yml | `cpool/traefik` (app-state) | manifest | ❌ | crowdsec | — | diagnose-crowdsec-appsec.sh<br>diagnose-crowdsec-cutover.sh | provision-crowdsec-pfsense-bouncer.sh | `NO_AVAILABILITY_PROBE` |
| `cyberbro` | active | custom-apps.yml | `cpool/cyberbro` (app-state) | manifest | ✅ | — | — | diagnose-cyberbro.sh | bootstrap-cyberbro-env.sh | `SERVICE_WITHOUT_HEALTHCHECK` |
| `ddns-updater` | disabled | custom-apps.yml | `cpool/ddns-updater` (app-state) | n/a | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `defectdojo` | active | custom-apps.yml | `cpool/defectdojo` (app-state) | manifest | ✅ | — | ✅ defectdojo | diagnose-defectdojo-deploying.py<br>diagnose-defectdojo-https-route.py<br>diagnose-defectdojo-memory-pressure.py<br>diagnose-defectdojo-postgres-waits.py<br>diagnose-defectdojo.sh | reconcile-defectdojo-admin-password.py<br>reconcile-defectdojo-artifact-cron.py | `SERVICE_WITHOUT_HEALTHCHECK` |
| `dependency-track` | active | custom-apps.yml | `cpool/dependency-track` (app-state)<br>`cpool/secrets` (critical) | manifest | ✅ | dependency-track-api | ✅ dependencytrack | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `docker-socket-proxy` | active | custom-apps.yml | — | n/a | ❌ | — | — | générique | — | `NO_AVAILABILITY_PROBE` |
| `dockhand` | disabled | custom-apps.yml | `cpool/dockhand` (app-state) | n/a | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `docling` | active | custom-apps.yml | — | n/a | ✅ | docling | — | diagnose-docling-readiness.py | — | ✅ |
| `dozzle` | active | custom-apps.yml | `cpool/dozzle` (app-state) | legacy | ✅ | — | — | générique | — | `SECRETS_LEGACY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `drawio` | disabled | custom-apps.yml | — | n/a | ✅ | — | — | générique | — | ✅ |
| `dsomm` | active | custom-apps.yml | `cpool/dsomm` (app-state) | manifest | ✅ | — | — | diagnose-dsomm-assessment.sh | apps/dsomm/config/ | ✅ |
| `garage` | active | custom-apps.yml | `cpool/garage` (backup-targets) | legacy | ❌ | garage | — | générique | terraform/garage | `SECRETS_LEGACY_PATH`, `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `gatus` | active | custom-apps.yml | `cpool/gatus` (app-state) | manifest | ❌ | gatus | — | diagnose-gatus-monitors.py<br>diagnose-gatus.sh | apps/gatus/config/<br>reconcile-gatus-catalog.py | `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `grafana` | active | custom-apps.yml | `cpool/alloy` (none (noSnapshot))<br>`cpool/grafana` (app-state)<br>`cpool/loki` (none (noSnapshot))<br>`cpool/mimir` (none (noSnapshot))<br>`cpool/tempo` (none (noSnapshot)) | manifest | ✅ | alloy, grafana, loki, mimir, tempo | — | générique | apps/grafana/config/<br>terraform/grafana | `SERVICE_WITHOUT_HEALTHCHECK` |
| `graylog` | disabled | custom-apps.yml | `cpool/graylog` (databases) | manifest | — | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `haproxy-exporter` | disabled | ❌ | — | n/a | — | haproxy-exporter | — | générique | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `hermes` | planned | ❌ | `cpool/compose` (none (noSnapshot))<br>`cpool/hermes` (app-state) | manifest | — | — | — | diagnose-hermes-agent.sh | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `homarr` | active | custom-apps.yml | `cpool/homarr` (app-state) | manifest | ❌ | — | — | générique | apps/homarr/config/ | `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `homeassistant` | disabled | ❌ | `cpool/ha` (app-state) | n/a | ✅ | — | — | diagnose-homeassistant-overkiz.sh<br>diagnose-homeassistant-usb.sh<br>diagnose-homeassistant.sh | bootstrap-homeassistant-postgres.sh | `NO_DEPLOY_PATH` |
| `honeypot` | active | custom-apps.yml | — | n/a | ✅ | — | — | générique | — | ✅ |
| `influxdb` | active | custom-apps.yml | `cpool/influxdb` (none (noSnapshot)) | n/a | ❌ | influxdb | — | diagnose-influxdb.sh | bootstrap-ntopng-influxdb.sh<br>bootstrap-scrutiny-influxdb.sh | `NO_AVAILABILITY_PROBE` |
| `jellyfin` | planned | deploy-media-stack.sh | `cpool/jellyfin` (app-state)<br>`cpool/jellyfin-cache` (none (noSnapshot))<br>`cpool/media` (none (noSnapshot)) | n/a | ✅ | jellyfin | — | générique | config/media/settings.yml | ✅ |
| `joplin` | planned | deploy-joplin.sh | — | manifest | ✅ | — | ✅ joplin | générique | bootstrap-joplin-postgres.sh | ✅ |
| `kafka` | active | custom-apps.yml | `cpool/kafka` (none (noSnapshot)) | n/a | ✅ | kafka-exporter | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `keycloak` | planned | custom-apps.yml | `cpool/secrets` (critical) | manifest | ✅ | keycloak | ✅ keycloak | générique | apply-keycloak-config.sh | `SERVICE_WITHOUT_HEALTHCHECK` |
| `langflow` | active | custom-apps.yml | — | manifest | ❌ | — | — | générique | bootstrap-openrag-langflow-key.sh | `NO_AVAILABILITY_PROBE` |
| `langfuse` | active | custom-apps.yml | — | manifest | ❌ | — | ✅ langfuse | générique | — | `NO_AVAILABILITY_PROBE` |
| `languagetool` | active | custom-apps.yml | `cpool/languagetool` (none (noSnapshot)) | n/a | ✅ | — | — | générique | — | ✅ |
| `lidarr` | planned | deploy-media-stack.sh | `cpool/lidarr` (app-state)<br>`cpool/media` (none (noSnapshot)) | manifest | ✅ | lidarr-exporter | — | générique | config/media/settings.yml | ✅ |
| `litellm` | active | custom-apps.yml | — | manifest | ❌ | litellm | — | diagnose-litellm-dashboard-auth.py<br>diagnose-workstation-litellm-upstream-auth.py | provision-openclaw-litellm-keys.py | `NO_AVAILABILITY_PROBE` |
| `mcp-defectdojo` | active | custom-apps.yml | — | manifest | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `mcp-gatus` | active | custom-apps.yml | — | manifest | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `mcp-grafana` | active | custom-apps.yml | — | manifest | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `mcp-sentry` | active | custom-apps.yml | — | manifest | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `mcpentra` | planned | custom-apps.yml | — | manifest | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `media-acquisition` | planned | deploy-media-stack.sh | `cpool/media` (none (noSnapshot))<br>`cpool/qbittorrent` (app-state) | manifest | ✅ | qbittorrent | — | générique | config/media/settings.yml<br>terraform/media | ✅ |
| `minio` | active | custom-apps.yml | `cpool/minio` (app-state) | n/a | ❌ | — | — | générique | — | `NO_AVAILABILITY_PROBE` |
| `mongo` | disabled | custom-apps.yml | `cpool/mongo` (databases) | manifest | — | — | — | générique | — | ✅ |
| `n8n` | active | native App | — | n/a | ❌ | n8n | ✅ n8n | générique | — | `NO_AVAILABILITY_PROBE` |
| `neo4j` | planned | ❌ | `cpool/neo4j` (databases) | manifest | ✅ | — | — | générique | — | `NO_DEPLOY_PATH` |
| `netbox` | active | custom-apps.yml | `cpool/netbox` (app-state) | manifest | ✅ | netbox | ✅ netbox | générique | — | ✅ |
| `nexus` | active | custom-apps.yml | `cpool/nexus3` (recreatable) | manifest | ✅ | — | — | générique | terraform/nexus | `SERVICE_WITHOUT_HEALTHCHECK` |
| `nginx` | active | custom-apps.yml | `cpool/nginx` (app-state) | n/a | ✅ | — | — | diagnose-nginx-proxy-manager.sh | — | ✅ |
| `nginx-proxy-manager` | disabled | ❌ | `cpool/npm` (app-state) | n/a | ✅ | — | — | diagnose-nginx-proxy-manager.sh | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `npmplus` | planned | ❌ | `cpool/npmplus` (app-state) | n/a | ✅ | — | — | générique | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `ntopng` | active | custom-apps.yml | `cpool/compose` (none (noSnapshot))<br>`cpool/ntopng` (none (noSnapshot)) | n/a | ✅ | ntopng | — | générique | bootstrap-ntopng-influxdb.sh<br>terraform/ntopng | ✅ |
| `ntopng-exporter` | active | custom-apps.yml | `cpool/compose` (none (noSnapshot)) | manifest | ✅ | ntopng-exporter | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `obsidian` | active | custom-apps.yml | `cpool/obsidian` (app-state) | n/a | ❌ | — | — | générique | — | `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `ollama` | disabled | custom-apps.yml | `cpool/model` (none (noSnapshot))<br>`cpool/ollama` (none (noSnapshot)) | manifest | — | ollama | — | générique | — | ✅ |
| `opconnect` | disabled | ❌ | `cpool/opconnect` (app-state) | n/a | ✅ | — | — | générique | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `opencre` | planned | deploy-opencre.sh | `cpool/opencre` (app-state) | n/a | ✅ | — | — | générique | — | ✅ |
| `openhands` | disabled | custom-apps.yml | `cpool/openhands` (app-state) | n/a | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `openrag` | active | custom-apps.yml | — | manifest | ❌ | — | — | diagnose-openrag-dependencies.sh<br>diagnose-openrag-startup.sh | apps/openrag/config/<br>bootstrap-openrag-langflow-key.sh<br>reconcile-openrag-opensearch-secret.sh | `NO_AVAILABILITY_PROBE` |
| `opensearch` | active | custom-apps.yml | `cpool/opensearch` (databases)<br>`cpool/opensearch-security` (databases) | legacy | ❌ | opensearch, opensearch-security | — | générique | reconcile-openrag-opensearch-secret.sh | `SECRETS_LEGACY_PATH`, `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `opensearch-exporter` | planned | ❌ | — | n/a | — | opensearch-exporter, opensearch-security-exporter | — | générique | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `openwebui` | active | custom-apps.yml | `cpool/openwebui` (app-state) | manifest | ❌ | — | — | diagnose-openwebui-backup-pra.sh | — | `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `pihole` | active | custom-apps.yml | `cpool/pihole` (app-state)<br>`cpool/traefik` (app-state) | legacy | ✅ | — | — | générique | — | `SECRETS_LEGACY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `plumber` | active | custom-apps.yml | `cpool/secrets` (critical) | manifest | ✅ | — | ✅ jobs | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `portracker` | active | native App | `cpool/portracker` (app-state) | n/a | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `postgres-exporter` | active | custom-apps.yml | — | manifest | ✅ | postgres_exporter | ❌ | diagnose-postgres-exporter.sh | — | `DB_NOT_IN_LOGICAL_BACKUP`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `postgresbackup` | active | ❌ | `cpool/backup` (backup-targets)<br>`cpool/secrets` (critical) | manifest | ❌ | — | — | générique | bootstrap-postgresbackup-role.sh<br>reconcile-postgresbackup-cron.py | `NO_AVAILABILITY_PROBE`, `NO_DEPLOY_PATH` |
| `prometheus` | active | custom-apps.yml | `cpool/prometheus` (none (noSnapshot)) | manifest | ✅ | alertmanager, pfsense-exporter, prometheus | — | diagnose-prometheus-targets.sh | reconcile-prometheus-relevance.py | `SERVICE_WITHOUT_HEALTHCHECK` |
| `prowlarr` | planned | deploy-media-stack.sh | `cpool/prowlarr` (app-state) | manifest | ✅ | prowlarr-exporter | — | générique | config/media/settings.yml<br>terraform/media | ✅ |
| `pyroscope` | active | custom-apps.yml | `cpool/pyroscope` (none (noSnapshot)) | n/a | ✅ | pyroscope | — | diagnose-pyroscope.sh | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `qbittorrent-exporter` | planned | deploy-media-stack.sh | — | manifest | — | qbittorrent-exporter | — | générique | — | ✅ |
| `radarr` | planned | deploy-media-stack.sh | `cpool/media` (none (noSnapshot))<br>`cpool/radarr` (app-state) | manifest | ✅ | radarr-exporter | — | générique | terraform/media | ✅ |
| `recyclarr` | planned | deploy-media-stack.sh | `cpool/recyclarr` (app-state) | manifest | — | — | — | générique | apps/recyclarr/config/ | ✅ |
| `redis` | active | custom-apps.yml | `cpool/redis` (none (noSnapshot)) | manifest | ❌ | redis_exporter | — | diagnose-redis.py | — | `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `sample` | active | custom-apps.yml | `cpool/secrets` (critical) | legacy | ✅ | — | ✅ fastapisample | diagnose-fastapi-sample.sh | — | `SECRETS_LEGACY_PATH` |
| `scanopy` | active | custom-apps.yml | `cpool/scanopy` (app-state) | manifest | ✅ | — | ✅ scanopy | générique | bootstrap-scanopy-postgres.sh | `SERVICE_WITHOUT_HEALTHCHECK` |
| `scorecard` | planned | ❌ | — | manifest | — | — | — | générique | — | `NO_DEPLOY_PATH` |
| `scrutiny` | active | custom-apps.yml | `cpool/scrutiny` (app-state) | manifest | ✅ | — | — | diagnose-scrutiny.sh | bootstrap-scrutiny-influxdb.sh | `SERVICE_WITHOUT_HEALTHCHECK` |
| `seerr` | planned | deploy-media-stack.sh | `cpool/seerr` (app-state) | n/a | ✅ | — | — | générique | — | ✅ |
| `sentry` | active | custom-apps.yml | `cpool/sentry` (app-state) | manifest | ✅ | — | ✅ sentry | diagnose-sentry-consumers.sh<br>diagnose-sentry-migrator-credential.sh<br>diagnose-sentry-runtime-clickhouse-credential.sh<br>diagnose-sentry-taskbroker.sh<br>diagnose-sentry.sh | apps/sentry/config/<br>reconcile-sentry-migrator-credential.sh<br>reconcile-sentry-runtime-clickhouse-credential.sh<br>reconcile-sentry-system-secret.sh | `SERVICE_WITHOUT_HEALTHCHECK` |
| `sentry-clickhouse` | active | custom-apps.yml | `cpool/sentry-clickhouse` (databases) | manifest | ✅ | — | — | générique | — | ✅ |
| `sonarqube` | planned | ❌ | — | n/a | — | — | ✅ sonarqube | générique | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `sonarr` | planned | deploy-media-stack.sh | `cpool/media` (none (noSnapshot))<br>`cpool/sonarr` (app-state) | manifest | ✅ | sonarr-exporter | — | générique | terraform/media | ✅ |
| `squid` | active | custom-apps.yml | — | n/a | ✅ | — | — | générique | — | `SERVICE_WITHOUT_HEALTHCHECK` |
| `suricata` | active | custom-apps.yml | `cpool/suricata` (none (noSnapshot)) | n/a | ❌ | — | — | générique | — | `NO_AVAILABILITY_PROBE` |
| `sybase-exporter` | planned | ❌ | — | n/a | — | sybase-exporter | — | générique | — | `NO_DEPLOY_PATH`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `traefik` | active | custom-apps.yml | `cpool/traefik` (app-state) | legacy | ❌ | traefik | — | générique | — | `SECRETS_LEGACY_PATH`, `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `uptimekuma` | planned | ❌ | `cpool/uptimekuma` (app-state) | n/a | — | — | — | générique | — | `NO_DEPLOY_PATH` |
| `vaultwarden` | active | custom-apps.yml | `cpool/vaultwarden` (critical) | n/a | ❌ | — | — | diagnose-vaultwarden-cli.sh | — | `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
| `wazuh` | active | custom-apps.yml | `cpool/secrets` (critical)<br>`cpool/wazuh` (databases) | legacy | ❌ | — | — | diagnose-wazuh.sh | apps/wazuh/config/<br>bootstrap-wazuh.sh | `SECRETS_LEGACY_PATH`, `NO_AVAILABILITY_PROBE`, `SERVICE_WITHOUT_HEALTHCHECK` |
