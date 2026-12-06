# Wazuh : faut-il conserver l'indexer ou réutiliser OpenSearch / Loki ?

**Décision demandée le 05/12/2026 : minimiser la RAM**, downtime toléré, sans perte de capacité de détection. Audit de code seulement : ni indexer, ni Wazuh Manager, ni cluster OpenSearch n'ont été sondés ou redémarrés.

## Consommation déclarée dans Compose

| Élément | Image (déclarée) | Limite mémoire déclarative | État attendu |
| --- | --- | --- | --- |
| Wazuh Manager | wazuh/wazuh-manager:4.14.11 | 1536 Mio | composant natif |
| Wazuh Indexer | wazuh/wazuh-indexer:4.14.11 | 2 Gio, heap JVM 1 Gio | dédié à la chaîne native |
| Wazuh Dashboard | wazuh/wazuh-dashboard:4.14.11 | 384 Mio | plugin lié au Wazuh Indexer |
| Wazuh Logstash forwarder | nabla/wazuh-logstash:8.19.20 | non mesurée | profil `forwarding` inactif par défaut |
| OpenSearch Security générique | opensearchproject/opensearch:2.19.5 | 2 Gio, heap JVM 1 Gio | profil `security` inactif par défaut |
| OpenRAG OpenSearch | langflowai/openrag-opensearch:`latest` | 2 Gio | **autre instance** (version serveur réelle inconnue) |

**Ce sont des limites, pas de la RAM actuellement utilisée.** L'économie potentielle des seuls indexer/dashboard Wazuh atteint 2 Gio + 384 Mio de *limites* ; aucun gain réel n'a été mesuré.

## Pourquoi l'indexer Wazuh n'est pas interchangeable avec le générique

Le Wazuh Manager 4.14.11 contient Filebeat configuré avec `INDEXER_URL=https://wazuh.indexer:9200`, une PKI et des identités internes Wazuh ; l'indexer expose le schéma/les plugins de sécurité et Wazuh Dashboard 4.14.11 interroge sa distribution. Wazuh Indexer **repose techniquement sur OpenSearch**, mais il ne suffit pas de remplacer l'image par `opensearchproject/opensearch:2.19.5` ou d'envoyer le trafic vers le cluster OpenRAG 3.x : index templates, Wazuh Dashboard plugin, rôles, TLS, migrations et versions doivent être revalidés. La configuration générique du dépôt est d'ailleurs `DISABLE_SECURITY_PLUGIN=true` sur un autre réseau.

Le repository fournit déjà `wazuh-forwarder` **opt-in** (Logstash) vers `opensearch-security` ; ce n'est pas la même chose que la migration du backend natif Wazuh ni une économie s'il fait démarrer une deuxième JVM/Logstash. [Wazuh sur OpenSearch](https://documentation.wazuh.com/current/integrations-guide/opensearch/index.html), [guide Wazuh](https://documentation.wazuh.com/current/installation-guide/wazuh-indexer/index.html).

## Architecture allégée candidate : Manager → Alloy → Loki → Grafana

```mermaid
flowchart LR
  A[Wazuh agents] --> M[Wazuh Manager]
  M -->|alerts.json read-only| AL[Alloy déjà existant]
  AL --> L[Loki déjà existant]
  L --> G[Grafana déjà existant]
  L --> AM[Alertmanager]
  AM --> AP[Apprise]
  M -.->|désactivation après recette| WI[Wazuh Indexer]
  WI -.->|désactivation après recette| WD[Wazuh Dashboard]
```

**Pilote proposé, non implémenté/réceptionné :** ajouter un input JSON de `/var/ossec/logs/alerts/alerts.json` à Alloy, labels faibles cardinalités (`rule.level`, `agent.id`, `entity_ref` si correspondance prouvée), filtrage PII/sensitive avant transmission et retentions Loki actuelles (30 j). Définir les tableaux de bord/règles LogQL nécessaires, tester parité des alertes Manager, intégrité des agents/enrollments et taux d'ingestion. **Il faut prouver que Wazuh Manager continue de détecter et d'accepter les agents si la sortie indexer/Filebeat est indisponible** ; si non, conserver l'indexer et réduire sa heap/retention à partir des metrics effectives.

**Décision opérateur 06/12** : tester d'abord le forwarder Logstash déjà déclaré dans `apps/wazuh/compose.yml` (profil `forwarding`) vers `opensearch-security` (profil `security`). L'indexer/dashboard Wazuh sont **conservés pendant le pilote** : le flux double est transitoire et ne constitue pas un gain RAM. La piste Manager-only → Alloy/Loki n'est pas la voie de test retenue.

## Critères GO/NO GO

- `--check` / lecture seule depuis Workstation : `midclt app.query`, RSS et OOM réels, captures de `wazuh-agentd`, `wazuh-analysisd`, Filebeat, PKI, état du cluster et licences/plugins ; identifier ce qui tourne réellement. Les fonctionnalités Wazuh Dashboard utilisées et l'historique nécessaire sont à documenter.
- Test de flux sur fixture artificielle hors production : rejouer un `alerts.json` expurgé via Alloy vers Loki, prouver index labels + métriques de perte + retention ; vérifier la livraison Alertmanager/Apprise sans doublons.
- **Avant arrêt** indexer/dashboard : sauvegarde des certs, données et config Wazuh, conserver le rollback ; désactiver avec mécanisme de profil versionné, pas `down -v`. Si Manager échoue sans indexer, conserver architecture native.
- Intégrer au catalogue Backstage V2 les relations effectivement déployées et marquer `disabled` seulement après reçu runtime. **Langfuse exclu**, aucune suppression de données ou de secrets autorisée.

**Statut :** analyse `CODED`, POC `NOT_RUN`, pas d'économie RAM mesurée.

## Pilote prioritaire : Wazuh Manager → Logstash → OpenSearch Security (06/12)

```mermaid
flowchart LR
  A[Wazuh agents] --> M[Manager 4.14.11]
  M --> I[Wazuh Indexer et Dashboard conservés]
  M -->|alerts.json RO| L[Logstash, profile forwarding]
  L --> S[OpenSearch Security 2.19.5, profile security]
  S --> V[Comparaison index et RAM]
```

La [documentation officielle Wazuh](https://documentation.wazuh.com/current/integrations-guide/opensearch/index.html) décrit un input Logstash `file` sur `/var/ossec/logs/alerts/alerts.json`, un output `logstash-output-opensearch` et un index `wazuh-alerts-4.x-*`. Le dépôt dispose déjà de `apps/wazuh/Dockerfile.logstash`, `config/logstash/wazuh-opensearch.conf` et du volume `wazuh_logs` monté en **lecture seule**.

1. **Préflight offline** : `python3 scripts/wazuh/check-logstash-opensearch-pilot.py --check` ; garde les profils opt-in et la séparation d'OpenRAG.
2. **NO GO sécurité par défaut** : `opensearch-security` est en HTTP et `DISABLE_SECURITY_PLUGIN=true`, le forwarder est actuellement UID 0. Pilote uniquement en laboratoire privé, sans logs sensibles ou exposition nouvelle ; avant production, TLS, authentification/RBAC, UID non-root et gestion des secrets Vaultwarden sont obligatoires.
3. **Réception TrueNAS après approbation** : prouver la stabilité de Wazuh Manager/Indexer/Dashboard avant activation ; versionner l'activation des deux profils et capturer `app.query`, sauvegardes, ports réellement publiés et rollback. Aucun `docker compose up` automatique depuis la CI.
4. **Lecture seule des index après activation intentionnelle** : `NABLA_WAZUH_PILOT_RUNTIME_APPROVED=YES python3 scripts/wazuh/check-logstash-opensearch-pilot.py --runtime`. La sonde interroge uniquement `http://127.0.0.1:9201` et rapporte état cluster + compteur `wazuh-alerts-4.x-*`. Un compteur non nul n'établit pas à lui seul la parité, la fraîcheur ni la complétude.
5. **GO/NO GO** : comparer sur une fenêtre bornée les alertes et identifiants générés par Manager avec les index Logstash ; contrôler dédoublonnage, perte, retard, mapping/template Wazuh, redémarrage Logstash (sincedb), règles, enrollment agents, dashboards et RAM/RSS en MiB de chaque JVM sur `docker stats --no-stream`. Aucune dépublication du backend natif avant démonstration de parité **et** d'économie nette de RAM. Préserver données historiques et rollback.

**Statut : CODED ; tests offline, activation, performances et récupération : NOT_RUN.**
