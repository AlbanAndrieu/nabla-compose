# Tâches — Fiabilité des observations et des alertes

## 1. Résidus H05/H14

- [ ] 1.1 Comparer les reçus fraîcheur et révision H05, relayRows/âge, inactifs, Gatus appId, absence de faux DOWN et reprise après veille/reboot ; coordonner FastAPI.
- [ ] 1.2 Mesurer cpool avant/après arrêt documenté, CPU/RAM/IO et effet des vagues ; aucune relance automatique de Langfuse/ClickHouse. **29/12 :** fusions ClickHouse en boucle trouvées, effet sur cpool à mesurer avant/après ; **31/12 :** #917 fusionnée, cron FastAPI en pull GHCR versionné sans build local ; gel TrueNAS rapporté, causalité non démontrée, mesures post-déploiement NOT_RUN ; [recette](../../../docs/recettes/h05-clickhouse-merges.md).
- [ ] 1.3 Recevoir chaîne Alertmanager→Apprise et ntopng→Alloy/Loki sans double notification ; retirer envoi direct uniquement après parité.
- [ ] 1.4 Comparer app.stats et cAdvisor borné, OTLP FastAPI/LiteLLM/Alloy/Tempo, dashboard métriques absentes ≠ zéro.
  - [x] 1.4a [hors-ligne] Préparer migration majeure Tempo 3.1.2 (#895), validation configuration à image épinglée, mode monolithique, conservation du stockage et recette de retour arrière (sans sauvegarde des traces, décision opérateur du 01/01). Tests statiques uniquement.
  - [ ] 1.4b [OWNER] Recetter migration selon [runbook Grafana](../../../apps/grafana/README.md#migration-majeure-tempo-210--31-h05h14), traces historiques/nouvelles, RAM/IO, OTLP et retour à une instance vide si nécessaire (historique non garanti). NOT_RUN.
  - [ ] 1.4c [hors-ligne puis OWNER] Étudier le pilote distribué Tempo/Talos avec Kafka partagé et Garage S3 : compatibilité, topic/bucket dédiés, sécurité réseau, quotas, rétention, rejeu et impact Sentry ; maintenir le monolithe tant que non reçu. NOT_RUN.
- [x] 1.5 H14 : fermer au LAN l'interface d'administration d'Alloy et la réception OTLP, sans secret ni nouveau service ; tests de refus avec les images épinglées. `CODED/TESTED` le 23/12.

## 2. Recette des entrées d'observabilité (NOT_RUN, attend l'accès SSH à TrueNAS)

- [ ] 2.1 **Avant** de redéployer `grafana` : relever `curl -s http://172.17.0.24:12345/metrics | grep otelcol_receiver_accepted`. Attendu : aucun compteur, ou une valeur stable sur 24 h. S'il augmente, un émetteur non déclaré existe : l'identifier, le déclarer, et poser `ALLOY_OTLP_BIND_ADDRESS=172.17.0.24` en attendant de l'authentifier.
- [ ] 2.2 Après le redéploiement, sur TrueNAS : `bash scripts/observability/verify-stack.sh --strict` passe (OTLP compris).
- [ ] 2.3 Depuis un autre poste du LAN : `http://172.17.0.24:12345/` répond 403, `/-/healthy` répond 200, les ports 4319 et 4320 sont fermés. Les cibles Prometheus `alloy`, `loki`, `mimir` et `tempo` sont `up`, et Gatus est vert pour Alloy. **29/12 :** App pas encore redéployée : `/` répond 200, 4319 et 4320 ouverts ; aucun compteur `otelcol_receiver_accepted` relevé (relevé 2.1 ponctuel).
- [ ] 2.4 Retour arrière : relever le SHA déployé avant, revenir à ce SHA et redéployer l'App ; aucune donnée n'est touchée.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

## 3. Alertes muettes faute de source (H05)

- [x] 3.1 Signaler une source d'alerte injoignable et un collecteur en échec, ne plus afficher zéro alerte critique quand Prometheus n'envoie rien, et contrôler en CI que chaque job est couvert ou exempté. **24/12, CODED/TESTED** avec `promtool`.
- [x] 3.2 Après fusion et rechargement par le cron (`NOT_RUN`, attend l'accès) : dans Prometheus, `node_scrape_collector_success{job="truenas_node"}` liste les cinq collecteurs surveillés à 1, et les deux nouvelles règles sont inactives. Une règle active dès le premier jour est un angle mort réel à corriger, pas à faire taire. **29/12, reçu depuis le LAN :** les cinq collecteurs à 1, `NablaCollectorFailed` et `NablaAlertSourceDown` inactives.
- [x] 3.3 MinIO : règle `MinioClusterDiskOffline`, sans métrique collectée, remplacée par `MinioStorageUnavailable` fondée sur la sonde Gatus, et cette sonde passée de TCP à `/minio/health/cluster`. **24/12, CODED/TESTED** avec l'image épinglée : disque illisible, cette route répond 503 alors que le port reste ouvert et que `/minio/health/live` répond 200. Ni jeton ni collecte à ajouter.
- [x] 3.4 Après fusion et rechargement de Gatus (`NOT_RUN`, attend l'accès) : la sonde MinIO est verte et `MinioStorageUnavailable` est inactive. Si l'App est arrêtée volontairement, le déclarer au catalogue plutôt que d'assouplir la sonde. **29/12, reçu depuis le LAN :** sonde `data/MinIO` verte, règle inactive.
- [x] 3.5 Alerter sur les sondes Gatus en échec depuis 10 minutes : notification pour les services `critical` et `high` du catalogue, observation muette pour les autres, une seule alerte au-delà de 10 sondes rouges. Un service déjà couvert par sa propre règle est exclu, et un test vérifie que cette règle existe. **24/12, CODED/TESTED** avec `promtool` et l'image Gatus épinglée.
- [ ] 3.6 Après rechargement (`NOT_RUN`, attend l'accès) : comparer la liste privée `FASTAPI_APPRISE_ALERT_SERVICE_IDS` aux services de `NablaCoreServiceDown` et retirer ces derniers de la liste, sauf si le propriétaire veut deux messages. Après 14 jours, lire dans Mimir `ALERTS{alertname="NablaServiceProbeFailing"}` : corriger ou déclarer arrêtés les services bruyants, puis retirer `notify: observation`.

Préparation 1.1 au 21/12 : collecteur d’audit CODED/TESTED hors ligne
(fraîcheur Gatus partagée, board périmé/inconnu, absence de séries).
[Recette ciblée](../../../docs/recettes/h05-audit-freshness.md) NOT_RUN ;
la tâche reste ouverte pour la réception et le relais bout-en-bout.

Reprise 1.1 dès que SSH revient : [exporteur `opensearch-security`](../../../docs/recettes/h05-opensearch-security-exporter.md)
(diagnostic, redéploiement de deux Apps, retour arrière) NOT_RUN au 23/12.

## 4. Keycloak après migration Talos (25/12/2026)

- [x] 4.1 [CODE] Réconcilier la déclaration active, l’origine du tunnel sur taloscp01:30238, Gatus readiness et le scrape privé sur :30239 ; régénérer les projections et vérifier la pertinence. Profil BIA direct provisoire (MTPD 4 h, RTO 1 h), objectifs non validés en recette.
- [ ] 4.2 **RUNTIME_WAIT (LAN)** Recevoir trois preuves indépendantes : TCP sur :30238, readiness HTTP 200 avec status UP sur :30239, et `up{job="keycloak"} == 1` avec échantillons récents. Vérifier la révision catalogue FastAPI et le refus public de /metrics et /health. Aucun redéploiement ni rechargement effectué dans cette passe. **29/12 :** TCP :30238 ouvert, readiness 200 `UP`, `up{job="keycloak"}` à 1 (échantillon de 21 s), `/metrics` et `/health` publics refusés (403), découverte OIDC publique 200. Reste la révision catalogue FastAPI.

- [ ] Recevoir le relay WAN inverse en lecture seule : [OpenSpec FastAPI](https://github.com/AlbanAndrieu/fastapi-sample/tree/master/openspec/changes/add-cloud-external-status-relay). Aucun accès entrant TrueNAS ni nouveau scan ; activation et recette OWNER différées.

- [x] [CODE] Figer le consommateur WAN à false dans Compose, contrat de secrets privé et test statique ; implémentation FastAPI [#666](https://github.com/AlbanAndrieu/fastapi-sample/pull/666).
- [ ] **RUNTIME_WAIT (LAN/OWNER)** Recevoir la chaîne signée aller/retour, la monotonie du watermark Redis après redémarrage, la couverture et l'âge séparés du LAN. Vérifier l'absence de fuite PUBLIC. Ne pas activer sans preuve de durabilité ni revue des secrets.

## Recette — couverture API V2 (26/12)

- [x] [CODE] Déclarer les chemins API vérifiables en source, exporter et valider
  `apiProbePath` sans modifier la disponibilité HTTP publique.
- [ ] [RECETTE] Rejouer la génération `python scripts/generate-catalog-v2-artifacts.py --check`,
  vérifier la révision identique dans les quatre projections, puis charger la
  révision sur FastAPI avec le consommateur compatible.
- [ ] [RECETTE] Pour chaque route déclarée, depuis le seul observateur LAN :
  GET borné sans credentials, sans redirection ni lecture du corps ; comparer
  le code HTTP et Content-Type avec la badge API, Gatus et la configuration
  du service. Prometheus conserve /-/ready et Dependency-Track cible 31083,
  non 31084. Garage Admin cible 3903 (401/403 attendu si protégé). Les deux
  LiteLLM utilisent /health/liveliness : ne pas appeler /v1/models anonymement
  (bruit auth connu), ni conclure sur l'inférence. Keycloak utilise OIDC
  discovery sur 30238, jamais le port privé management. Aucun changement WAN.
- [ ] [RECETTE] Vérifier invalidation d'une ancienne preuve liée à un chemin
  différent, refresh/cache Redis/browser, 404/HTML/401/403/timeout, absence
  d'API native HTTP sur Redis/Garage S3, et sites Vercel hors LAN. Capturer
  révision, ID d'entité/route et état expurgés ; NOT_RUN sans accès runtime.
- [ ] [RECETTE] Compléter les routes encore sans preuve : consulter Compose,
  Gatus, OpenAPI versionnée de chaque produit et contrat de son port réel.
  Ne pas inventer des chemins génériques /api, ne pas interroger un endpoint
  de mutation, une API exigeant une clé dans l'URL ou une API S3 signée.
  Scanopy serveur/daemon, MinIO console/S3 et applications sans preuve de
  chemin/port restent à qualifier. Les quatre *Arr et Pi-hole utilisent les
  GET de statut/version documentés ; ne pas créer de session ni fournir de clé. Les probes TCP/native sont
  indépendantes.

Sources des nouvelles déclarations : Compose/Gatus et scripts de diagnostic
pour Autoxpose, Grafana, Joplin, Scrutiny, Vaultwarden, Langfuse, OpenSearch,
Keycloak, Dependency-Track, FastAPI Sample, Sentry et LiteLLM ; documentation
[Prometheus](https://prometheus.io/docs/prometheus/latest/querying/api/#build-information),
[Ollama](https://github.com/ollama/ollama/blob/main/docs/openapi.yaml),
[Garage Admin v2](https://garagehq.deuxfleurs.fr/api/garage-admin-v2.html),
[NetBox](https://docs.netbox.dev/en/stable/integrations/rest-api/),
[Portainer](https://api-docs.portainer.io/),
[Langflow](https://docs.langflow.org/api-reference-api-examples) et
[AdGuard](https://github.com/AdguardTeam/AdGuardHome/blob/master/openapi/openapi.yaml).

Complément de couverture : [Akvorado](https://www.akvorado.net/docs/usage)
(/api/v0/healthcheck), [Lidarr](https://skmtc.dev/lidarr/apis/lidarr/docs/api/v1/system/status/get),
[Prowlarr](https://github.com/Prowlarr/Prowlarr/blob/develop/src/Prowlarr.Api.V1/openapi.json),
[Radarr](https://github.com/Radarr/Radarr/blob/develop/src/Radarr.Api.V3/openapi.json),
[Sonarr](https://github.com/Sonarr/Sonarr/blob/develop/src/Sonarr.Api.V3/openapi.json),
[Pi-hole v6](https://docs.pi-hole.net/api/auth/). Un 401/403 constate une
protection ; il ne valide pas les API authentifiées.
