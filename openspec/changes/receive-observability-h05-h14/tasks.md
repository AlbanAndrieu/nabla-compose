# Tâches — Fiabilité des observations et des alertes

## 1. Résidus H05/H14

- [ ] 1.1 Comparer les reçus fraîcheur et révision H05, relayRows/âge, inactifs, Gatus appId, absence de faux DOWN et reprise après veille/reboot ; coordonner FastAPI.
- [ ] 1.2 Mesurer cpool avant/après arrêt documenté, CPU/RAM/IO et effet des vagues ; aucune relance automatique de Langfuse/ClickHouse.
- [ ] 1.3 Recevoir chaîne Alertmanager→Apprise et ntopng→Alloy/Loki sans double notification ; retirer envoi direct uniquement après parité.
- [ ] 1.4 Comparer app.stats et cAdvisor borné, OTLP FastAPI/LiteLLM/Alloy/Tempo, dashboard métriques absentes ≠ zéro.
- [x] 1.5 H14 : fermer au LAN l'interface d'administration d'Alloy et la réception OTLP, sans secret ni nouveau service ; tests de refus avec les images épinglées. `CODED/TESTED` le 23/12.

## 2. Recette des entrées d'observabilité (NOT_RUN, attend l'accès SSH à TrueNAS)

- [ ] 2.1 **Avant** de redéployer `grafana` : relever `curl -s http://172.17.0.24:12345/metrics | grep otelcol_receiver_accepted`. Attendu : aucun compteur, ou une valeur stable sur 24 h. S'il augmente, un émetteur non déclaré existe : l'identifier, le déclarer, et poser `ALLOY_OTLP_BIND_ADDRESS=172.17.0.24` en attendant de l'authentifier.
- [ ] 2.2 Après le redéploiement, sur TrueNAS : `bash scripts/observability/verify-stack.sh --strict` passe (OTLP compris).
- [ ] 2.3 Depuis un autre poste du LAN : `http://172.17.0.24:12345/` répond 403, `/-/healthy` répond 200, les ports 4319 et 4320 sont fermés. Les cibles Prometheus `alloy`, `loki`, `mimir` et `tempo` sont `up`, et Gatus est vert pour Alloy.
- [ ] 2.4 Retour arrière : relever le SHA déployé avant, revenir à ce SHA et redéployer l'App ; aucune donnée n'est touchée.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

Préparation 1.1 au 21/12 : collecteur d’audit CODED/TESTED hors ligne
(fraîcheur Gatus partagée, board périmé/inconnu, absence de séries).
[Recette ciblée](../../../docs/recettes/h05-audit-freshness.md) NOT_RUN ;
la tâche reste ouverte pour la réception et le relais bout-en-bout.
