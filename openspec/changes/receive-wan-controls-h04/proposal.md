# Proposition — Réception WAN et capteurs publics existants

## Why

Honeypot login via Traefik avec 429 observés ; certains contrôles WAN/Cloudflare et preuves indépendantes restant non reçus. Le lab privé est suivi séparément.

## What Changes

Migrer les résidus H04 résidu WAN (hors lab privé) de la roadmap existante en exigences et tâches traçables. Les preuves datées et l'ordre opérateur restent dans la roadmap ; ne pas rejouer ce qui est déjà reçu.

## Capabilities

### New Capabilities

- `receive-wan-controls-h04` : Réception WAN et capteurs publics existants.

### Modified Capabilities

Aucune modification de service par cette proposition.

## Impact

Maintenir refus POST, segmentation, règles et capteurs existants. Toute recette WAN nécessite autorisation et fenêtre, aucune exposition ni baisse de contrôle.
