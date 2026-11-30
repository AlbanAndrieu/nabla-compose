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
| H05 / fastapi-sample#476 sur TrueNAS | en cours | `update-fastapi-sample.sh` lancé (unité `nabla-sample-update-20261130b`) ; Cloud est déjà en 1.48.3 |

## Laissé aux autres sessions

- Catalogue `talos` : `operational-state: disabled` alors que `taloscp01` tourne. Les VM sont arrêtées volontairement depuis le 28/11, et la session « Workstation Talos » travaille sur ce périmètre.

## Questions parquées

- Rotation de `LITELLM_API_KEY` (propriétaire) : un identifiant dérivé de la clé est apparu dans un log le 30/11.
- Fusion de #488 (propriétaire).
