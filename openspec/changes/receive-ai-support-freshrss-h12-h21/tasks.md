# Tâches — Support IA, RAG et publication RSS

## 1. Résidus H12/H21

- [ ] 1.1 H12 : recevoir budgets/quota/refus des clés OpenWebUI, Homarr, Langfuse et groupes legal, citations/repli opérateur avec Site ; vérifier RAG/Docling/embeddings privés, sans key master.
- [ ] 1.2 H21 : établir cron unique et état effectif FreshRSS 24/7, nuit complète, dimanche/expiration, démarrage froid GPU et reçu publication Cloud ; ne pas refaire le pilote manuel reçu.
  - [x] 1.2a [CODE] `fastapi-rss-publish` tourne tous les jours, dimanche compris (accord du propriétaire, 24/12/2026) ; FreshRSS n'est pas une App de nuit, elle reste donc démarrée ce jour-là. CODED/TESTED.
  - [ ] 1.2b **RUNTIME_WAIT (LAN/SSH)** Après fusion et `cron.sh` : `sudo midclt call cronjob.query '[["description","=","fastapi-rss-publish"]]' | jq '.[].schedule'` → une seule tâche, `dow` = `*` ; puis, un dimanche après 06:17, flux Cloud `GET /api/site/rss/v1` en 200 avec une date du jour.
- [ ] 1.3 Vérifier Langfuse/ClickHouse disponibilité et HMAC, expurgation, rotation de clé RSS sur décision opérateur ; AISEC et benchmarks restent dans leur changement dédié.
- [ ] 1.4 H12 : recevoir le pilote Docling sur `taloswkws`, puis basculer OpenRAG dans une PR séparée ([recette](../../../docs/recettes/h12-docling-talos.md)).
- [ ] 1.5 H12 : recevoir DSOMM sur `taloswkws` (décision du propriétaire du 24/12, manifestes CODED/TESTED), puis basculer catalogue et sondes dans une PR séparée ([recette](../../../docs/recettes/h12-dsomm-talos.md)).

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.
