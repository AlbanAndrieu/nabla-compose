# Proposition — Réconcilier l'architecture et la santé des services

## Why

Le catalogue V2 public déclarait encore pfSense (routeur critique), pfSense Unbound et pfSense Exporter en état actif alors que pfSense est parti le 18/11/2026 ; le propriétaire a confirmé son retrait définitif le 19/12/2026 : la Freebox est le routeur principal, Keycloak reste l'IdP commun et Cloudflare Access le contrôle en bordure. Côté santé, deux causes mesurées produisent des UNKNOWN trompeurs : le relais TrueNAS→Cloud ne publie qu'aux créneaux `WAKE_HOURS` (budget Hobby), donc les preuves de plus de 900 s sont jetées en UNKNOWN ; et 36 entités du catalogue n'ont aucune ligne dans le board. L'utilisateur voit UNKNOWN sans savoir s'il s'agit d'un service retiré, prévu, non observé ou d'une preuve périmée.

## What Changes

- **nabla-compose (cette PR)** : pfSense, pfSense Unbound, pfSense Exporter passent en `operational-state: retired` (pfSense HAProxy et HAProxy Exporter l'étaient déjà) ; les relations actives vers pfSense (Alloy, CrowdSec) sont retirées ; le conteneur pfSense Exporter quitte l'App Prometheus ; la Freebox devient le routeur principal actif (profil BIA provisoire) ; test de contrat `tests/test_architecture_pfsense_retired.py`.
- **fastapi-sample** : champ optionnel `reason` sur les entrées UNKNOWN de `/api/site/health/v2`.
- **nabla-site-alban** : affichage de la raison, distinction DOWN/UNKNOWN/STALE, masquage par défaut des entrées retirées/prévues, synthèse des états.
- **Suite** : enrichissement TrueNAS et filtres/C4, non engagés ici.

## Capabilities

### New Capabilities

- `reconcile-architecture-service-health` : architecture réseau fidèle au retrait de pfSense et raison explicite des états non observés, de Compose au Site.

### Modified Capabilities

Aucune spec acceptée modifiée ; le catalogue V2 (H17) reste le contrat d'identité.

## Impact

Compose : catalogue et artefacts générés, consommateurs Gatus/AutoKuma/Homarr, App Prometheus (un conteneur en moins au prochain déploiement revu). FastAPI et Site : contrat additif et rétrocompatible (`reason` optionnel). Aucun apply, redéploiement, changement d'exposition, de secret ou d'identité dans ce changement.
