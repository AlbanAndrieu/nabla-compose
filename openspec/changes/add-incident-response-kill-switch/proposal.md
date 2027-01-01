# Proposition — Réponse à compromission et kill switch

## Why

Une compromission d'identité ne doit pas entraîner directement l'arrêt de
tout le homelab : révoquer les sessions et préserver les preuves avant la
coupure si la situation le permet. Le kill switch existant H13/H15 doit
rester utilisable en cas d'échec partiel.

## What Changes

- Skill canonique et runbook en quatre phases : révocation, verrouillage
  et snapshots, confinement, reprise contrôlée.
- Durcir le kill switch existant sans nouveau déploiement : journal
  atomique, inventaire préalable, reprise des seules charges arrêtées,
  contrôle explicite des opérations incertaines.
- Distinguer preuves, actions prévues et réception réelle ; priorité à
  l'isolement immédiat si exfiltration ou chiffrement en cours.

## Capabilities

### New Capabilities

- `incident-response` : réponse à incident et reprise contrôlée.

## Impact

H13/H15 : aucun changement IAM, snapshot, arrêt, ouverture réseau ou
déploiement implicite. Tests hors ligne ; recette propriétaire distincte.
