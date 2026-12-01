# Boucle roadmap du 30/11/2026 : état

Mode sprint ([skill](../../.agents/skills/nabla-roadmap-loop/SKILL.md)). Branche
`chore/roadmap-20261130`, préparée dans un clone séparé : le checkout
`nabla-compose` porte le travail en cours des sessions « Workstation Talos » et
« HomeLab » (branche `feat/talos-workstation-worker-20261130`), qui n'est pas
repris ici.

## Compteur

| Passe | Début | Fin | Réconciliation |
|---|---|---|---|
| 1 | 30/11 | en cours | après la passe 3 |

## Journal

| Item | Statut | Preuve |
|---|---|---|
| H21 RSS : ligne du portefeuille | CODED | état du 30/11 : publication manuelle `published`, Cloud `/api/site/rss/v1` HTTP 200 avec 1 item ; cron limité à la fenêtre de nuit (#488) |
| H05 / fenêtre de nuit : démarrages espacés | TESTED | `restore-optional-apps.sh --start` attend `NABLA_OPTIONAL_APPS_START_GAP_SECONDS` (60 s par défaut) entre deux démarrages ; vérifié avec un `midclt` factice ; acceptation : PSI IO de la nuit du 01/12 01:00-01:20 inférieur au relevé du 28/11 (86-90 %) |
| H05 / fastapi-sample#476 sur TrueNAS | DEPLOYED | `update-fastapi-sample.sh` : TrueNAS en 1.48.3 (`7cfdf98a`), image vérifiée, observateur et Prometheus/Gatus OK ; Cloud aussi en 1.48.3 |
| Sentry arrêté sur TrueNAS (`SentryTaskbrokerConsumerMissing` critique) | en cours | catalogue `active`, aucun arrêt volontaire consigné ; `sentry-clickhouse` puis `sentry` redémarrés le 01/12 (unité `nabla-sentry-start-20261201`) |
| H13 / skill security-audit sur fastapi-sample | DEPLOYED | run-1 `quick` (`7cfdf98a`), privé hors git : 0 `confirmed`, 2 `needs_validation` ; importé dans DefectDojo (produit 3, engagement 3, Test 1), réimport sans doublon |
| Importeur DefectDojo : premier import impossible | TESTED | aucun Test n'existait : `reimport-scan` exige un Test et le nom du produit ; `DEFECTDOJO_FIRST_IMPORT=YES` et `DEFECTDOJO_PRODUCT_NAME`/`DEFECTDOJO_ENGAGEMENT_NAME` ajoutés |

## Laissé aux autres sessions

- Catalogue `talos` : `operational-state: disabled` alors que `taloscp01` tourne. Les VM sont arrêtées volontairement depuis le 28/11, et la session « Workstation Talos » travaille sur ce périmètre.

## Questions parquées

- Rotation de `LITELLM_API_KEY` (propriétaire) : un identifiant dérivé de la clé est apparu dans un log le 30/11.
- Fusion de #492 (propriétaire).
- Leads du run security-audit (propriétaire) : notes publiques en démo ou non, et `OPS_ROUTE_POLICY_STRICT` ou un limiteur sur les relais Tavily/LLM.
