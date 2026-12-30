# Tâches — Réconcilier l'architecture et la santé des services

## 1. nabla-compose — pfSense retiré, Freebox routeur

- [x] 1.1 Passer pfSense, pfSense Unbound et pfSense Exporter en `operational-state: retired` (pfSense HAProxy et HAProxy Exporter déjà retirés) et régénérer catalogue V2, inventaire opérateur, Gatus, AutoKuma, Homarr et rapport de préparation.
- [x] 1.2 Retirer les relations actives vers pfSense (Alloy, CrowdSec), le conteneur pfSense Exporter de l'App Prometheus et la sonde pfSense Unbound devenue celle du R7000.
- [x] 1.3 Déclarer la Freebox routeur principal actif (BIA provisoire) et ajouter `tests/test_architecture_pfsense_retired.py`.
- [x] 1.4 Décision propriétaire du 20/12/2026 : profil BIA Freebox revu pour un routeur FAI grand public (MTPD PT4H, RTO PT1H, `validated`) ; R7000 actif avec `dependsOn` vers la Freebox (condition H18 levée pour ce seul lien, BIA R7000 `provisional`).
- [ ] 1.5 Redéployer l'App Prometheus par le chemin revu et observer l'absence du conteneur `pfsense-exporter` (NOT_RUN ; conteneur encore présent le 29/12).

## 2. fastapi-sample — raison des UNKNOWN

- [x] 2.1 Ajouter le champ optionnel `reason` (valeurs fermées) aux entrées UNKNOWN de `/api/site/health/v2`, lifecycle prioritaire, `stale_evidence` au-delà de 900 s. Livré par [fastapi-sample#588](https://github.com/AlbanAndrieu/fastapi-sample/pull/588) (`UnknownReason`, `nabla/api/site_health_v2.py`) ; CODED/TESTED, valeur servie NOT_RUN.
- [x] 2.2 Tests de contrat : chaque valeur, absence de `reason` hors UNKNOWN, rétrocompatibilité du schéma. `tests/unit/test_site_health_v2.py` : 42 PASS sur fastapi-sample `2246f03a` le 23/12.

## 3. nabla-site-alban — présentation

- [x] 3.1 Afficher la raison et distinguer DOWN, UNKNOWN et STALE (dernier état et âge, jamais ok). Livré par [nabla-site-alban#413](https://github.com/AlbanAndrieu/nabla-site-alban/pull/413) puis #417 (`ServiceHealthReasons.tsx`) ; affichage en production NOT_RUN.
- [x] 3.2 Masquer `retired`/`planned` par défaut et afficher la synthèse des états. Livré par nabla-site-alban#413 (retirés masqués par défaut) ; CODED/TESTED.

## 4. Suite

- [ ] 4.1 Enrichissement TrueNAS des 36 entités sans ligne board.
- [ ] 4.2 Filtres et vue C4 de l'architecture.

Ne cocher qu'après preuve de la tâche ; DEPLOYED/ACCEPTED restent NOT_RUN sans observation. Aucun changement de priorité.
