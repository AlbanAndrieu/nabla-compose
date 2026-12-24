# H04 — inventaire préalable DECEPTION

## Item

H04 rang 6, P0 ; OpenSpec `complete-deception-profile`, tâche 1.1 / TP-01.
Inventaire exhaustif réel requis ; DECEPTION reste BLOCKED.

## Préconditions

Workstation autorisée, captures privées récentes (Apps, VM, crons, autostarts,
exports et ressources), SHA et révisions V2 connus. Pas de secrets en sortie.
Pas de collecte distante depuis la devbox ni d'accès guest à la production.

## Commandes

Obtenir `CRON_SNAPSHOT` : [captures communes](README.md#captures-privées-communes).

```sh
git rev-parse HEAD
AGENT_EXECUTION_MODE=offline uv run pytest -q tests/test_deception_guard_contract.py tests/test_operational_profile_autostart.py tests/test_operational_profile_cron_review.py
# Analyse hors ligne d'une capture privée déjà autorisée :
python3 scripts/truenas/audit-operational-profile-crons.py --cron-json "$CRON_SNAPSHOT"
```

Pour l'inventaire complet, suivre [TP-01 et TP-06/07](../runbooks/truenas-operational-profiles.md).
Ne pas exécuter apply, reboot, création de VM ou activation de profil.

## Critères d'acceptation

Chaque acteur réel est attribué à une identité/révision fraîche ; identifier
les voies de reprise non protégées, ressources manquantes et preuves négatives.
Le reçu partiel du 19/12 ne lève pas BLOCKED. Isolation indépendante, arrêt et
restauration restent obligatoires avant une décision opérateur distincte.

## Reçu

21/12 devbox : 23 tests / 45 sous-tests PASS ; 5 tests NOT_RUN
(fixture root requise, aucune élévation).
Runtime exhaustif NOT_RUN : captures privées et accès Workstation absents.
Responsable : propriétaire / agent Workstation ; déclencheur : inventaire
privé autorisé et revue des garanties. Les tests hors ligne ne prouvent ni
isolation effective ni continuité réelle ; aucune nouvelle exposition WAN.
