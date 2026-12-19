# Proposition — Fiabilité des observations et des alertes

## Why

H05 qualité du relais partiellement reçue ; arrêt Langfuse/ClickHouse documenté, pression IO et réception des alertes restent à mesurer. H14 métriques par App et OTLP non reçus.

## What Changes

Migrer les résidus H05/H14 de la roadmap existante en exigences et tâches traçables. Les preuves datées et l'ordre opérateur restent dans la roadmap ; ne pas rejouer ce qui est déjà reçu.

## Capabilities

### New Capabilities

- `receive-observability-h05-h14` : Fiabilité des observations et des alertes.

### Modified Capabilities

Aucune modification de service par cette proposition.

## Impact

Préserver Gatus/Prometheus/Alloy/Grafana/Apprise existants ; FastAPI projette, aucune sonde Cloud→LAN. H05 préflight reste prioritaire.
