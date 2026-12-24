---
name: nabla-roadmap-loop
description: Adaptateur nabla-compose du skill de passe canonique (nabla-openclaw nabla-roadmap-pass) ; triage, porte L3 et réservations propres au dépôt.
---

# Passe roadmap — adaptateur nabla-compose

Le comportement commun (aucune question, décisions contestées, défauts,
`RUNTIME_WAIT`, publication, compte rendu) est le skill canonique
`workspaces/coder/skills/nabla-roadmap-pass/SKILL.md` de nabla-openclaw, que
`scripts/agent-pass-gate.sh` recopie dans la consigne. `AGENTS.md` reste
prioritaire. Ce fichier ne garde que ce qui est propre à ce dépôt.

## Triage local

Depuis la racine du clone (sautés si la consigne contient déjà la sortie du
triage) :

```bash
python3 scripts/agent-pass-triage.py start --repo-root "$PWD" --run-id "$PASS_RUN_ID"
python3 scripts/agent-pass-triage.py check --repo-root "$PWD" --run-id "$PASS_RUN_ID"
python3 scripts/agent-pass-triage.py report --repo-root "$PWD" --run-id "$PASS_RUN_ID"
```

- `ITEMS` (jusqu'à `AGENT_PASS_MAX_ITEMS`, 5 par défaut) : les traiter dans
  l'ordre, `check` après chaque commit. Un élément bloqué est noté, puis la
  passe continue avec le suivant.
- Réservation avant de modifier une PR ou une ligne :
  `agent-pass-triage.py claim --repo-root "$PWD" --key <n° PR|H05>` (label
  `claim:<session>` ; code 3 = réservée ailleurs, sauter), `release` après
  publication.
- `TASK_<changement>-<n>` : tâche OpenSpec marquée `[hors-ligne]`, à livrer en PR
  Draft sans runtime (`DEPLOYED`/`ACCEPTED` `NOT_RUN`). Ne marquer ainsi qu'une
  tâche codable et testable sans TrueNAS, SSH, coffre ni propriétaire.
- `MAINTENANCE` (une fois par jour, quand toutes les lignes sont parquées) :
  section « Refactorer, accélérer, stabiliser » du skill canonique, sur les
  fichiers chauds que liste la commande ; un changement petit, testé et mesuré
  (gain ≥ 10 % pour une optimisation), sinon la raison observée en une ligne.
- `ROADMAP_UNCHANGED` seul (`ACTIONABLE : non`) : rien de faisable ; répondre en
  une ligne, sans relire la roadmap. Une ligne parquée revient quand son texte
  change ou quand la connexion maître TrueNAS s'ouvre (`ssht`).
- Le triage lit la roadmap et OpenSpec sur `origin/master` tant que la branche
  ne les a pas modifiés : une branche fusionnée ne fausse plus la passe.

## Porte L3 et sorties

`mise run agent-pre-push` sur le SHA commité, sortie redirigée vers un journal
de `~/w/nabla-ops/logs/`, dont seules les 15 dernières lignes sont lues. `gh`
toujours avec `--json … --jq`. Une seule PR en Draft ; `DEPLOYED` et
`ACCEPTED` restent `NOT_RUN` sans réception connectée.

En job planifié, chaque message contient réellement un appel d'outil.

## Limites propres au dépôt

Aucun `apply`, redéploiement TrueNAS, accès au coffre ou contournement de hook
ne découle d'une recette statique : ces étapes deviennent des fiches
`docs/recettes/<item>.md` pour la Workstation (skill `truenas-ops`).
Architecture (TrueNAS, ZFS, Cilium, Backstage, Vaultwarden) : lire la skill
dédiée seulement quand l'ITEM l'exige. Historique et arbitrages :
[audit](../../../docs/agent-pass-rule-audit.md), non chargé en passe ordinaire.
