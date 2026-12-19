# Proposition — Composants et observabilité du Deception Lab

## Why

Composants et observabilité du Deception Lab. Ce changement migre uniquement les résidus nécessaires à H04 et à la démonstration IA, sans modifier l'ordre du portefeuille.

## What Changes

Migrer HP-01/03/06/07/10/11 côté Compose ; préciser les décisions HP-04/05/08/09/12 sans introduire de tâche hors pilote.

## Capabilities

### New Capabilities

- `deception-components` : Composants et observabilité du Deception Lab.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée dans cette migration documentaire.

## Impact

Plan de contrôle de confiance sur TrueNAS : Gatus, Prometheus/Mimir, Grafana/Alloy, Apprise, Catalogue V2, FastAPI OWNER et éventuellement Wazuh existants. Sujet/instrumentation séparés sur workstation : INetSim, Suricata EVE, auditd et proxy local sans upstream. OpenCanary optionnel si besoin établi ; modèles et artefacts uniquement synthétiques. Pas de nouveau Redis, Langfuse ou SIEM permanent, ni connexion directe guest→SI.
