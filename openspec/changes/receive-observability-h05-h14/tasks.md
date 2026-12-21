# Tâches — Fiabilité des observations et des alertes

## 1. Résidus H05/H14

- [ ] 1.1 Comparer les reçus fraîcheur et révision H05, relayRows/âge, inactifs, Gatus appId, absence de faux DOWN et reprise après veille/reboot ; coordonner FastAPI.
- [ ] 1.2 Mesurer cpool avant/après arrêt documenté, CPU/RAM/IO et effet des vagues ; aucune relance automatique de Langfuse/ClickHouse.
- [ ] 1.3 Recevoir chaîne Alertmanager→Apprise et ntopng→Alloy/Loki sans double notification ; retirer envoi direct uniquement après parité.
- [ ] 1.4 Comparer app.stats et cAdvisor borné, OTLP FastAPI/LiteLLM/Alloy/Tempo, dashboard métriques absentes ≠ zéro.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

Préparation 1.1 au 21/12 : collecteur d’audit CODED/TESTED hors ligne
(fraîcheur Gatus partagée, board périmé/inconnu, absence de séries).
[Recette ciblée](../../../docs/recettes/h05-audit-freshness.md) NOT_RUN ;
la tâche reste ouverte pour la réception et le relais bout-en-bout.
