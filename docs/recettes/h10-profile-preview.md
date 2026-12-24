# H10 — profils en prévisualisation

## Item

H10 rang 4, priorité P1 ; OpenSpec `receive-operational-profiles-h10` 1.1.
Contrats déjà implémentés ; aucune activation ni nouvelle architecture.

## Préconditions

Workstation autorisée, capture privée récente `app.query` limitée aux id/états,
SHA du checkout et révisions du catalogue connus. Mesures CPU/RAM/IO réelles
nécessaires ; jamais déduites d'une preview. MEDIA/DECEPTION restent bloqués.

## Commandes

Obtenir `APPS_SNAPSHOT` : [captures communes](README.md#captures-privées-communes).

Sur la Workstation, avec `APPS_SNAPSHOT` désignant la capture privée :

```sh
git rev-parse HEAD
python3 scripts/truenas/plan-app-lifecycle-order.py --apps "$APPS_SNAPSHOT" --states __NONE__ --profile private-ai --pretty
python3 scripts/truenas/plan-app-lifecycle-order.py --apps "$APPS_SNAPSHOT" --states __NONE__ --profile smart-home-security --pretty
python3 scripts/truenas/plan-app-lifecycle-order.py --apps "$APPS_SNAPSHOT" --states __NONE__ --profile maintenance --pretty
```

Les résultats détaillés restent privés. Aucune commande apply/reboot/start.

## Critères d'acceptation

Révisions et dépendances complètes, HAOS hors planner, absence de réactivation
d'une App arrêtée. `resourceBudgetAccepted=false`, `securityAccepted=false`
et `applySupported=false` tant que les preuves correspondantes manquent.
Mesurer les ressources via le [runbook existant](../runbooks/truenas-operational-profiles.md)
avant toute décision d'activation ; projection FastAPI à recevoir séparément.

## Reçu

21/12 devbox : 56 tests et 58 sous-tests PASS (preview, état, delta,
autostart, crons et gardes Python). Runtime/budgets NOT_RUN : capture privée
et accès Workstation absents. Responsable : propriétaire / agent Workstation ;
déclencheur : capture autorisée au SHA déployé. Aucun statut ACCEPTED ajouté.
