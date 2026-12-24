# H05 — fraîcheur de l'instantané d'audit

## Item

H05 P0, rang 2 du portefeuille ; tâche OpenSpec
`receive-observability-h05-h14` 1.1. Cette fiche reçoit uniquement le
collecteur d'audit, pas l'ensemble du relais Cloud/TrueNAS.

## Préconditions

Workstation connectée et checkout publié revu sur TrueNAS. Le propriétaire
reste responsable du déploiement ; cette fiche n'autorise ni apply, ni
redémarrage, ni rotation de secret. Conserver les réponses détaillées en privé.

## Commandes

Depuis le checkout TrueNAS déjà déployé, en lecture seule (sans `--write`) :

```sh
git rev-parse HEAD
sudo python3 scripts/truenas/collect-fastapi-audit-snapshot.py
```

Hors ligne, sur le même SHA :

```sh
AGENT_EXECUTION_MODE=offline uv run pytest -q tests/test_collect_fastapi_audit_snapshot.py tests/test_gatus_observations_contract.py
```

## Critères d'acceptation

- Relever SHA, heure UTC et point d'observation. Ne pas publier les réponses brutes.
- Board périmé/en attente, vide ou inconnu : `UNVERIFIED`, jamais `PASS`.
- Gatus : dernier résultat horodaté depuis au plus 180 s, non futur ; absence,
  péremption ou refus 401/403 : compteur `unverified`, pas `down`.
- Une panne fraîche reste `FAIL` même si son identifiant est inexposable.
- Aucune série Prometheus : `UNVERIFIED`, pas un faux zéro sain.
- L'agrégat reste `INCOMPLETE` lorsqu'une preuve manque sans panne avérée.
- Aucun changement des Apps, du cron, des alertes ou du schéma v1.

## Reçu

NOT_RUN sur TrueNAS dans la passe du 21/12/2026 : devbox hors ligne,
aucun accès hôte autorisé. Les fixtures vérifient le contrat, pas la santé
réelle ni le déploiement. Responsable : propriétaire / agent de recette
Workstation ; déclencheur : fusion revue et déploiement autorisé du SHA.
