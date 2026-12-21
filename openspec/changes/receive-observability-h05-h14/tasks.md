# Tâches — Fiabilité des observations et des alertes

## 1. Résidus H05/H14

- [ ] 1.1 Comparer les reçus fraîcheur et révision H05, relayRows/âge, inactifs, Gatus appId, absence de faux DOWN et reprise après veille/reboot ; coordonner FastAPI.
- [ ] 1.2 Mesurer cpool avant/après arrêt documenté, CPU/RAM/IO et effet des vagues ; aucune relance automatique de Langfuse/ClickHouse.
- [ ] 1.3 Recevoir chaîne Alertmanager→Apprise et ntopng→Alloy/Loki sans double notification ; retirer envoi direct uniquement après parité.
- [ ] 1.4 Comparer app.stats et cAdvisor borné, OTLP FastAPI/LiteLLM/Alloy/Tempo, dashboard métriques absentes ≠ zéro.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

## Avancement borné du 21 décembre 2026

H05/1.1 : correctif du collecteur d’audit dans la Draft #711, tests hors ligne
`tests/test_collect_fastapi_audit_snapshot.py` (board périmé, sources vides ou
partielles, pannes conservées malgré expurgation). La tâche 1.1 reste ouverte :
relais Cloud, révisions déployées, fraîcheur Gatus et réception après veille
non prouvés. Voir [fiche de recette](../../../docs/recettes/h05-audit-observations.md).
