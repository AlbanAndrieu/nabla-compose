# Tâches — Fiabilité des observations et des alertes

## 1. Résidus H05/H14

- [ ] 1.1 Comparer les reçus fraîcheur et révision H05, relayRows/âge, inactifs, Gatus appId, absence de faux DOWN et reprise après veille/reboot ; coordonner FastAPI.
- [ ] 1.2 Mesurer cpool avant/après arrêt documenté, CPU/RAM/IO et effet des vagues ; aucune relance automatique de Langfuse/ClickHouse.
- [ ] 1.3 Recevoir chaîne Alertmanager→Apprise et ntopng→Alloy/Loki sans double notification ; retirer envoi direct uniquement après parité.
- [ ] 1.4 Comparer app.stats et cAdvisor borné, OTLP FastAPI/LiteLLM/Alloy/Tempo, dashboard métriques absentes ≠ zéro.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

## 3. Alertes muettes faute de source (H05)

- [x] 3.1 Signaler une source d'alerte injoignable et un collecteur en échec, ne plus afficher zéro alerte critique quand Prometheus n'envoie rien, et contrôler en CI que chaque job est couvert ou exempté. **24/12, CODED/TESTED** avec `promtool`.
- [ ] 3.2 Après fusion et rechargement par le cron (`NOT_RUN`, attend l'accès) : dans Prometheus, `node_scrape_collector_success{job="truenas_node"}` liste les cinq collecteurs surveillés à 1, et les deux nouvelles règles sont inactives. Une règle active dès le premier jour est un angle mort réel à corriger, pas à faire taire.
- [ ] 3.3 MinIO : `MinioClusterDiskOffline` ne peut pas se déclencher, car aucun job ne collecte MinIO. Vérifier si l'App tourne encore, puis ajouter la collecte ou retirer la règle.

Préparation 1.1 au 21/12 : collecteur d’audit CODED/TESTED hors ligne
(fraîcheur Gatus partagée, board périmé/inconnu, absence de séries).
[Recette ciblée](../../../docs/recettes/h05-audit-freshness.md) NOT_RUN ;
la tâche reste ouverte pour la réception et le relais bout-en-bout.
