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

**Deux voies exclusives** : (A) conserver l'intégration Wazuh officielle et son indexer (support et Dashboard natifs), (B) manager-only + Alloy/Loki/Grafana (moins de containers, fonctionnalités Wazuh Dashboard perdues). Ne pas activer en parallèle `wazuh-forwarder` + generic `opensearch-security` + Wazuh Indexer : c'est l'inverse de l'optimisation.

## Critères GO/NO GO

- `--check` / lecture seule depuis Workstation : `midclt app.query`, RSS et OOM réels, captures de `wazuh-agentd`, `wazuh-analysisd`, Filebeat, PKI, état du cluster et licences/plugins ; identifier ce qui tourne réellement. Les fonctionnalités Wazuh Dashboard utilisées et l'historique nécessaire sont à documenter.
- Test de flux sur fixture artificielle hors production : rejouer un `alerts.json` expurgé via Alloy vers Loki, prouver index labels + métriques de perte + retention ; vérifier la livraison Alertmanager/Apprise sans doublons.
- **Avant arrêt** indexer/dashboard : sauvegarde des certs, données et config Wazuh, conserver le rollback ; désactiver avec mécanisme de profil versionné, pas `down -v`. Si Manager échoue sans indexer, conserver architecture native.
- Intégrer au catalogue Backstage V2 les relations effectivement déployées et marquer `disabled` seulement après reçu runtime. **Langfuse exclu**, aucune suppression de données ou de secrets autorisée.

**Statut :** analyse `CODED`, POC `NOT_RUN`, pas d'économie RAM mesurée.
