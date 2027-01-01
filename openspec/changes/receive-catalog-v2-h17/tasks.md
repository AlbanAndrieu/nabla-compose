# Tâches — Réception du catalogue V2 inter-dépôts

## 1. Résidus H17

- [ ] 1.1 Recevoir quatre vues Compose/FastAPI Cloud/TrueNAS/Site au même déploiement, provenance SHA/digest, révision, OWNER et rollback des consommateurs ; coordonner H05.
- [ ] 1.2 Recevoir le refus applicatif anonyme du Site depuis vantage autorisée hors OWNER, distinguer 429 Vercel ; aucune règle WAF générale ni ouverture.
- [ ] 1.3 Compléter jointure version/LTS/Renovate/VM/NetBox et test d'absence/inconnu ; ne pas rouvrir le retrait V1.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

Reprise 1.1/1.2 : [sonde du catalogue](../../../docs/recettes/h17-catalog-probe.md). `SITE_CATALOG_PROBE_KEY` DEPLOYED
dans FastAPI Cloud le 23/12 ; lecture de `/sickz` NOT_RUN.

## 3. Capacités de supervision

- [x] 3.1 (25/12) Projeter dans le V2 les moniteurs Gatus actifs et les jobs
  Prometheus déclarés depuis leur configuration native. Aucune nouvelle liste
  de jobs côté UI ; les identifiants seuls entrent au catalogue.
- [ ] 3.2 NOT_RUN : vérifier le nouveau digest et les observations sur les quatre
  consommateurs, y compris Keycloak et un service sans sonde.

## 4. Automatisation des modifications d'images

- [ ] 4.1 Rendre les quatre projections V2 atomiques avec les mises à jour
  Docker Compose Renovate ; vérifier allowlist, idempotence et dérive simulée.
  **31/12 — CODED/TESTED selon #914 fusionnée :** régénération des quatre projections, allowlist et simulation Sentry ; dry-run réel et L3 NOT_RUN.
  **#900 — Hermes :** régression hors ligne sur une image interpolée et épinglée, contrôle des quatre révisions, idempotence et stabilité des identités/relations. Le dry-run Renovate réel reste NOT_RUN.
- [ ] 4.2 Recevoir un run Renovate réel et une PR générée avec le catalogue
  cohérent au SHA exact (#914 fusionnée ; run réel NOT_RUN).

- [ ] 4.3 Recevoir un run Renovate git-submodules OpenClaw : le gitlink master,
  le snapshot version/digest et les quatre projections doivent être dans la même PR.
  Aucun déploiement implicite ; #915 fusionnée avec gitlink et projections, recette Renovate réelle NOT_RUN.
