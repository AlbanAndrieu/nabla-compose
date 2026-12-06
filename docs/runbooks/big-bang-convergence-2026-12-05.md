# Audit de convergence et compatibilité — Big Bang Homelab (5 décembre 2026)

> **Statut : audit source, sans accès au runtime.** Référence : PR [nabla-compose #527](https://github.com/AlbanAndrieu/nabla-compose/pull/527), état de départ `495dc42b1cd3b12e97923e52bd8ae3757a720e03`. Ce document complète le [runbook Big Bang](big-bang-upgrades-2026-12-05.md), les [synergies du 7/11](../integration-synergies-20261107.md) et le [catalogue physique V2](catalog-v2-physical-inventory.md). Les constats sont **CODE REVIEW**, jamais `DEPLOYED` ni `ACCEPTED`. Une version Compose ne démontre ni une version en cours d'exécution ni un état de santé.

## Décision de convergence

- **Garder les services polyvalents réellement mutualisés :** PostgreSQL TrueNAS (instance partagée, **une base et une identité à privilèges minimaux par application**), Redis 8 (ACL/namespace par application), Kafka (bus partagé), Grafana/Alloy/Loki/Tempo/Prometheus/Mimir (une seule stack d'observabilité), LiteLLM (proxy des modèles et budgets) et Garage S3 lorsque le client est compatible. Mutualisation du **serveur**, pas des tables/credentials, et pas de deuxième base simplement pour héberger une application.
- **Mutualisation actualisée 05/12 :** Sentry conserve son ClickHouse dédié ; Langfuse conserve son ClickHouse sans upgrade. Open WebUI et n8n sont préparés sur PostgreSQL partagé, Alertmanager passe par Apprise. La voie pour retirer Scrutiny/InfluxDB est SMART → node_exporter/Prometheus déjà présent, historique abandonné explicitement (activation/retrait NOT_RUN). **Pour Wazuh :** migration potentielle vers Manager-only + Alloy/Loki/Grafana et retrait conditionnel de l'indexer/dashboard ; ne pas remplacer directement sa distribution OpenSearch/Wazuh Dashboard par OpenSearch générique sans test des plugins et de Filebeat.
- **Ne pas transformer les bases SQLite embarquées en nouveaux serveurs :** Uptime Kuma, Gatus, Homarr et Open WebUI peuvent conserver un stockage local persistant tant que leurs besoins de mono-instance le permettent. Passer Open WebUI à PostgreSQL/pgvector uniquement avec migration de données **démontrée**, extension `vector`, sauvegarde et vérification de l'historique ; l'amont ne migre pas automatiquement SQLite vers PostgreSQL. [Documentation Open WebUI](https://docs.openwebui.com/getting-started/advanced-topics/scaling/).
- **Backstage V2 reste l'unique catalogue transversal des services** (`entityRef`), NetBox l'autorité DCIM/IPAM (Device, VM, IP, relations), Scanopy/ntopng les observateurs d'inventaire ; ni Homarr, ni Gatus, ni FastAPI Sample ne créent une nouvelle CMDB. Chaque objet est rapproché par une clé stable approuvée, pas par le nom affiché ou le MAC aléatoire.
- **Autorisation Big Bang ≠ permission de migration aveugle.** Économiser RAM/containers ne justifie pas une perte de secrets, de journaux de sécurité, de queues, de données personnelles ou de preuve CTEM.

## Incompatibilités et barrières par source

| Gate | Preuve du dépôt | Risque | Décision et preuve manquante |
| --- | --- | --- | --- |
| **P0 n8n : persistance** | `apps/n8n/compose.yml` ne définit pas `DB_TYPE=postgresdb`, `DB_POSTGRESDB_HOST`, `DB_POSTGRESDB_DATABASE` ni `volumes:` pour `/home/node/.n8n`, mais déclare un lien `dependsOn postgresql` et deux identifiants PostgreSQL | Par défaut, n8n utilise **SQLite** et conserve aussi la clé d'encryption dans `~/.n8n` ; redéploiement dangereux si le runtime correspond au Compose. Le champ `N8N_REDIS_PASSWORD` seul ne prouve pas l'activation d'une queue : la documentation exige `EXECUTIONS_MODE=queue` et `QUEUE_BULL_REDIS_*` avec un worker | **Bloquer l'upgrade n8n tant que la source de données effective, une sauvegarde/restauration des workflows et `N8N_ENCRYPTION_KEY` ne sont pas prouvées.** Corriger ensuite le Compose vers le PostgreSQL partagé avec rôle `n8n`, `DB_TYPE`, host/SSL, montage ZFS persistant. [n8n DB](https://docs.n8n.io/hosting/configuration/environment-variables/database/) et [installation Docker](https://docs.n8n.io/hosting/installation/docker/) |
| **P0 n8n : HTTPS origin** | Traefik label `traefik.http.services.n8n.loadbalancer.server.scheme=https`, mais port Compose `5678` annoncé `app_protocol: http` ; aucune configuration de certificat TLS n8n dans le service | Routage Traefik susceptible de retourner 502/TLS handshake ; un `N8N_PROTOCOL=https` externe ne démontre pas TLS origin | Vérifier le trafic proxy→backend et le TLS réellement servi sur 5678 ; utiliser `scheme=http` seulement lorsque le routage privé et l'Access externe sont vérifiés. Ne pas assouplir les protections WAN/webhooks |
| **P0 Sentry 26.11 + ClickHouse** | `apps/sentry/compose.yml` et `apps/sentry-clickhouse/compose.yml` préparent images 26.11 et ClickHouse dédié 26.8.36.3 ; `apps/sentry/config/sentry.conf.py` utilise désormais `SnubaTSDB` | L'amont exige AVX2, migrations Snuba/DB, nouvelle image ClickHouse ; une simple restauration de tag après migration peut échouer | Garder **ClickHouse dédié**, ne pas modifier la base ClickHouse commune à Langfuse. Preuves host AVX2, capacité disque/mémoire, version PostgreSQL, snapshot/restauration isolée, `smoke-sentry-event.sh` Relay→Kafka→Snuba→ClickHouse. [Sentry 26.11](https://github.com/getsentry/self-hosted/releases/tag/26.11.0) |
| **P1 Redis partagé / Langfuse** | `apps/redis` propose 8.12.1, consommé par Sentry, NetBox, Langfuse 4.30, LiteLLM et autres services ; `LANGFUSE_BULLMQ_SKIP_REDIS_VERSION_CHECK=false` | Une évolution du Redis partagé **affecte Langfuse même si ses images ne changent pas** ; les numéros de DB Redis ne sont pas des limites de sécurité | Tester BullMQ/queues, préfixes, ACL, mémoire/éviction, cache et persistence avant Redis 8.12.1 ; en cas d'incompatibilité, différer le Redis partagé (Langfuse **reste exclu du lot**). [Compatibilité Langfuse Redis/Valkey](https://langfuse.com/self-hosting/deployment/infrastructure/cache) |
| **P1 Open WebUI : base** | `apps/openwebui/compose.yml` monte `/mnt/cpool/openwebui/data` mais n'a ni `DATABASE_URL` ni `VECTOR_DB=pgvector` | DB et Chroma local mono-instance ; migration opportuniste à PostgreSQL risquerait une instance vide/perte d'historique | **Ne pas changer le backend dans le Big Bang.** Tester 0.13.5 avec les données actuelles et LiteLLM ; prévoir étude PostgreSQL/pgvector séparée avec export/import attesté. [Open WebUI](https://docs.openwebui.com/getting-started/advanced-topics/scaling/) |
| **P1 OpenSearch/Dashboards** | `apps/opensearch/compose.yml` : OpenRAG utilise `OPENRAG_VERSION:-latest`, Dashboards est en 3.6.0 et **cible OpenRAG** `opensearch:9200`. L'autre cluster `opensearch-security:2.19.5` est `profiles: [security]`, normalement désactivé | Version effective OpenRAG inconnue ; ne **pas** attribuer automatiquement le décalage 3.6/2.19 au cluster réellement ciblé | Relever `GET /` et digests OpenRAG, vérifier version/plugin compatibility, remplacer `latest` par tag+digest compatibles puis seulement réutiliser ce moteur pour d'autres consommateurs. [OpenSearch Dashboards](https://docs.opensearch.org/latest/install-and-configure/install-dashboards/debian/) |
| **P1 Wazuh indexer** | `apps/wazuh/compose.yml` manager+indexer+dashboard 4.14.11, indexer privé avec ACL/certs, forwarder optionnel | Wazuh 4.14.11 impose des composants compatibles (et sa chaîne Filebeat), pas un simple OpenSearch mutualisable | Garder l'indexer dédié ; exporter **seulement les alertes utiles** vers Loki/SIEM avec redaction et IDs d'événement ; garder l'historique local sécurisé. [Wazuh compatibilité](https://documentation.wazuh.com/current/upgrade-guide/) |
| **P1 Alloy/Loki/Mimir ingress** | `apps/grafana/config/alloy.alloy` écoute OTLP 4319/4320 ; Compose publie Loki 3100, Mimir 9009, Tempo 3200 et les OTLP ; `loki.yml auth_enabled: false`, `mimir.yml multitenancy_enabled: false` | Ingestion de métriques/logs/traces non authentifiée depuis des clients atteignant ces ports, risque de bruit, coût mémoire/disk, injection et déni de service | **Interne Docker ou CIDR/ACL vérifiés**, quotas OTLP, limites de cardinalité et filtrage PII ; ne pas exposer les collecteurs publiquement ; maintenir des chemins de collecte internes et les sondes d'acceptation LAN |
| **P1 labels réseau périmés** | `apps/grafana/config/alloy.alloy` étiquette encore `172.17.0.1` comme `device=pfsense`, `job=pfsense` ; `apps/crowdsec/acquis.d/security.yaml` lit ces labels | 172.17.0.1 est déclaré R7000 depuis retrait pfSense ; toute nouvelle source pourrait devenir un **faux signal pfSense**, alors que le parsing CrowdSec s'attend à l'ancien équipement | Vérifier les vrais expéditeurs/format syslog et migrer source+parser CrowdSec **ensemble**. Ne pas modifier un seul label isolément ni forger de décisions WAF |
| **P1 alerting et duplication** | `apps/prometheus/prometheus.yml` scrape Gatus/Alertmanager ; `apps/grafana/config/loki.yml` transmet ses règles à Alertmanager ; Homarr, Uptime Kuma et FastAPI consomment les mêmes identités V2 | Duplications de sondes, alarmes répétées ou verdict `DOWN` lorsque `DENIED/STALE` | **Gatus** conserve les checks synthétiques natifs, **Prometheus** les signaux métriques, **FastAPI** le rapprochement runtime et **Alertmanager** l'agrégation et la déduplication d'incidents. Uptime Kuma/AutoKuma est une UI secondaire ; le retirer seulement après preuve qu'il n'apporte aucun check indépendant |
| **P2 versioning outils** | `mise.toml`, `mise.lock`, `package-lock.json` et Dagger/Biome ont un contrat synchronisé ; script `stage-bigbang-tooling.py` présent | Changer seulement les manifestes désynchronise la CLI, la CI, les checksums et les modules Dagger | Lancer `AGENT_EXECUTION_MODE=workstation ... --apply`, vérifier les vrais digests et quality gate locale sur le SHA. Terragrunt 1.x et MegaLinter 10 demandent recette de migration spécifique |

**Aucune des barrières ci-dessus n'a fait l'objet d'une recette TrueNAS pendant cet audit.** Les scripts de préflight ne doivent ni afficher les variables d'environnement secrètes ni effectuer des migrations de bases.

## Convergence fonctionnelle recommandée

```mermaid
flowchart LR
  S[Services Docker / Talos / Workstation] --> A[Alloy OTLP + journaux Docker opt-in]
  S --> G[Gatus : synthétique]
  S --> P[Prometheus : cibles, règles et scrapes]
  A --> L[Loki : logs 30 jours]
  A --> T[Tempo : traces]
  A --> M[Mimir : métriques OTLP]
  P -->|remote_write| M
  G -->|metrics| P
  L --> F[Grafana : visualisation]
  T --> F
  M --> F
  P --> AM[Alertmanager : alertes]
  L -->|ruler| AM
  AM --> N[Slack / Apprise : notifications dédupliquées]
  C[Backstage V2 : entityRef] --> O[FastAPI Sample : réconciliation]
  G --> O
  P --> O
  TB[TrueNAS app.query] --> O
  NB[NetBox : DCIM/IPAM] --> C
  SC[Scanopy / ntopng] -->|découverte à qualifier| NB
  LL[LiteLLM : budgets et traces IA] -->|callback unique| LF[Langfuse : inchangé]
  LL -->|metrics sans PII| P
  SW[SAST / Trivy / CycloneDX] --> DT[Dependency-Track]
  DT --> DD[DefectDojo : findings et triage]
  W[Wazuh / CrowdSec] -->|alertes utiles| DD
```

**Ce schéma est la cible logique**, pas la preuve que tous les liens sont déjà implémentés. Les flèches d'intégration NetBox/Scanopy et CTEM nécessitent des reçus H17/H13 ; ne pas réimplémenter des producteurs au nom d'une unification.

### Intégrations avec valeur mesurable

1. **Identité / corrélation :** garder `entityRef` Backstage natif pour la jointure catalogue, et émettre les conventions OpenTelemetry `service.name`, `service.namespace`, `service.instance.id`, `deployment.environment.name`, `host.name`, `container.id`, `k8s.namespace.name` lorsque disponibles. Ne pas placer adresse IP client, email, clé API ou prompt dans les labels de métriques. `apps/grafana/config/alloy.alloy` connaît déjà `entity_ref` via les labels Docker.
2. **Observabilité unifiée sans deuxième collector :** Prometheus collecte puis `remote_write` dans **Mimir (90 j)** ; Alloy reçoit OTLP et écrit vers Loki (30 j), Tempo et Mimir. Grafana est le point d'entrée ; **ne pas ajouter de deuxième Grafana, Prometheus long terme ni moteur de logs**. S'il faut économiser de la RAM, mesurer le ratio séries utiles/retention/disques **avant** d'envisager de retirer Mimir ; cela supprimerait la réception OTLP metrics actuellement configurée. [Grafana Alloy](https://grafana.com/docs/alloy/latest/collect/opentelemetry-to-lgtm-stack/).
3. **Golden signals H05 :** disponibilité indépendante Gatus, taux d'erreurs HTTP, latence p95, saturation RAM/CPU/IO, fraîcheur `last_success_timestamp`, collecte effective et budgets de tokens LiteLLM. Différencier `observed DOWN` de `DENIED/STALE/NOT_RUN/scheduled/profile_inactive`. Définir les alertes `NoData` séparément de `ServiceDown`.
4. **Alerting :** règles Prometheus + LogQL → Alertmanager → une notification Slack/Apprise, corrélée par `entityRef` + défaillance + vantage + fenêtre UTC. Éviter qu'un même HTTP 500 déclenche trois incidents via Gatus, Kuma et l'observateur. Apprise reste le transport facultatif, non un moteur d'incidents.
5. **CTEM :** BOM CycloneDX → Dependency-Track (versions et dépendances) ; Trivy/ZAP/Nuclei/Wazuh/CrowdSec → DefectDojo (findings normalisés, réimports dédupliqués). Corréler aux assets Backstage/NetBox, distinguer la vulnérabilité applicative de l'alerte IDS. Aucun accès non nécessaire aux secrets.
6. **IA :** LiteLLM garde le routage et les limites de budget ; Langfuse garde l'évaluation/tracing **sans upgrade** ; Prometheus les compteurs d'utilisation filtrés, Grafana les budgets. Le callback `langfuse_otel` figure déjà une seule fois dans `apps/litellm/config.yaml`; ne pas le dupliquer dans les callbacks par événement.
7. **Inventaire :** NetBox décrit le matériel et l'IPAM, Scanopy observe les actifs et ntopng les flux, Backstage décrit les services. Réconcilier `hostedBy` et `consumesApi` avec des preuves réelles, jamais à partir d'une simple réponse HTTP.

### Candidats à l'arrêt *après* preuves

| Candidat | Réduction attendue | Décision conditionnelle |
| --- | --- | --- |
| Uptime Kuma / AutoKuma | Une UI de statut, et éventuellement le synchroniseur | Arrêt seulement après un mois d'équivalence Gatus et validation de la route d'alerte/observateur ; garder si son point de vue externe diffère |
| OpenSearch Security optionnel | JVM + heap ~1 GiB déclarée dans Compose | Déjà derrière `profiles: [security]` ; **ne pas démarrer** tant qu'aucun Wazuh-forwarder/Graylog valide ne l'exige |
| Wazuh → OpenSearch générique | Économie théorique d'un indexer, **non justifiée** | **Ne pas faire** sans validation officielle des plugins, modèles, index et de l'upgrade couplé ; garder autonome |
| Mimir → Prometheus seul | Retire le service Mimir | **Non retenu** tant que les 90 j de rétention, l'entrée OTLP et la récupération après panne sont requises |
| Open WebUI SQLite → PostgreSQL partagé | Uniformise backups/RBAC, mais ne réduit pas le nombre de containers | Projet séparé après export/import prouvé ; ne pas basculer pendant le Big Bang |
| Diagnostics shell redondants | Économie CPU/polling, sans perte de capacité | Retirer seulement les sondes cycliques redondantes ; préserver les diagnostics break-glass lorsque FastAPI et Prometheus sont indisponibles |

## GO / NO GO de l'opération massive

- **GO en un créneau** pour les images avec compatibilité prouvée, snapshots restaurables, registres/digests vérifiés, tests par dépendance, rollback réel et aucun changement de profil/surface WAN.
- **NO GO partiel n8n** tant que les workflows, la base réelle, la clé de chiffrement, la persistance et le schéma Traefik→origin ne sont pas documentés.
- **NO GO partiel Sentry** sans AVX2, compatibilité PostgreSQL/migrations Snuba et preuve restaurable de la base ClickHouse dédiée.
- **NO GO Langfuse** : aucune mutation des deux conteneurs ni de son schéma ; le Redis partagé est un **changement indirect** à qualifier par une recette BullMQ, et les upgrades du ClickHouse partagé doivent être arbitrés à part.
- **NO GO OpenSearch consolidation** sans version backend et plugins ; **NO GO Wazuh indexer fusion** ; **NO GO Scanopy 0.20.2** sans deux digests OCI valides.
- **NO GO suppression Mimir/Kuma/Gatus** sans mesure des rôles et absence de perte des points de vue ; les statuts du catalogue V2 ne sont jamais recalculés d'après un tag Compose.

**Preuves minimales opérateur :** manifestes d'image/digests, `app.query`, origine des datas/zvol ZFS, sauvegardes testées, traces/PromQL/LogQL, chronologie UTC, vérification des refus et post-reboot ; stockage privé `0600`. Prochaine action : relever la configuration *effective* des quatre infrastructures fondamentales et résoudre les deux anomalies n8n avant un `--apply`. 

## Décisions ultérieures du propriétaire : convergence maximale (05/12)

- Les interruptions sont acceptables. Les anciens historiques SMART Scrutiny peuvent être abandonnés. Le remplacement de la **fonction** Scrutiny est déjà préparé par `scripts/truenas/export-smartctl-textfile.py` et les règles Prometheus ; conserver Scrutiny/InfluxDB en service tant que les reçus de la nouvelle sonde SMART ne sont pas prouvés. [Runbook](smart-prometheus-retire-scrutiny-influxdb-2026-12-05.md).
- Open WebUI 0.13.5 utilise maintenant explicitement la base PostgreSQL partagée `openwebui` et `VECTOR_DB=pgvector`, sur serveur PostgreSQL avec extension `vector`. L'historique SQLite/Chroma peut être laissé derrière mais la conservation des uploads, secrets et clés nécessite une recette. [Runbook](openwebui-pgvector-convergence-2026-12-05.md).
- n8n utilise `DB_TYPE=postgresdb`, TLS vérifié, montage persistant et origine HTTP Traefik. La migration des credentials et clé `N8N_ENCRYPTION_KEY` est fail-closed. [Runbook](n8n-postgres-traefik-convergence-2026-12-05.md).
- Une destination **Apprise** centralise l'envoi Slack et canaux alternatifs, mais Alertmanager conserve sa déduplication et les règles. [Runbook](apprise-alertmanager-convergence-2026-12-05.md).
- **Wazuh** : un pilote manager-only via Alloy→Loki→Grafana peut remplacer la fonction indexer/dashboard et économiser leur RAM, au prix des fonctionnalités Wazuh Dashboard natif. L'ancien indexer ne peut pas être remplacé en direct par OpenSearch générique comme une image compatible. [Arbitrage](wazuh-opensearch-resource-convergence-2026-12-05.md).

## Arbitrage opérateur 06/12/2026 — remplace les propositions antérieures

- **Open WebUI inchangé** : ni mise à jour d'image ni migration PostgreSQL/pgvector ; préserver SQLite/Chroma, fichiers et compte de service actuels.
- **InfluxDB conservé** : ntopng le consomme ; Scrutiny conserve son stockage et son historique. Pas d'activation RRD ou d'export SMART de remplacement.
- **Wazuh** : priorité au test privé du forwarder Logstash existant vers OpenSearch Security, sans extinction de l'indexer/dashboard Wazuh. L'analyse Manager-only/Alloy antérieure reste une alternative non retenue pour ce pilote.
- Les propositions de migration présentes plus haut sont des constats historiques de l'audit et ne constituent plus des actions autorisées dans #527.
