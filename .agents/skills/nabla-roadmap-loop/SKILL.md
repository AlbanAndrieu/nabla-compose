---
name: nabla-roadmap-loop
description: Execute one evidence-based roadmap item; deterministic choice, CI gate, wait and report belong to scripts/agent-pass-triage.py.
---

# Roadmap pass — jugement uniquement

`AGENTS.md` est prioritaire. `CLAUDE.md` et `agent.md` ne font qu'adapter
l'environnement. Le triage, les commandes de gate, la source canonique,
l'ordre des priorités, le délai de reprise et les statuts de rapport sont
calculés par `scripts/agent-pass-triage.py`, **pas par le modèle**.

## Exécution

Le job résout le clone avant tout appel. Depuis la **racine du clone** :

```bash
python3 scripts/agent-pass-triage.py start --repo-root "$PWD" --run-id "$PASS_RUN_ID"
```

La liste `ITEMS` renvoyée (jusqu'à `AGENT_PASS_MAX_ITEMS`, 5 par défaut, dans
l'ordre de priorité) est le travail de la passe, avant toute optimisation
libre : traiter chaque élément dans l'ordre, relancer `check` après chaque
commit et s'arrêter sur un élément bloquant (porte, secret, matériel).
Un élément déjà pris par une autre session ou PR est sauté, pas dupliqué :
avant de modifier une PR ou une ligne, la réserver avec
`agent-pass-triage.py claim --repo-root "$PWD" --key <n° PR|H05>` (PR : label GitHub
`claim:<session>`, commun avec `pass-triage claim` des devbox ; code 3 :
réservée ailleurs, sauter) et la libérer par `release` une fois la PR publiée ;
`start` saute ce que d'autres ont réservé (`RÉSERVÉS`).
Quand le prompt contient déjà la sortie du triage (passe lancée par
`scripts/agent-pass-gate.sh`), ne pas relancer `start`.
Une ligne de roadmap déjà proposée et inchangée est sautée par `start` pendant
`AGENT_PASS_UNCHANGED_HOURS` (24 h) ; `ROADMAP_UNCHANGED` seul signifie « lignes
déjà proposées et inchangées », pas « tout attend le propriétaire » : faire
`check` et `report` sans rejouer les sondes, puis nommer en une ligne la part
faisable sans le propriétaire (correctif de code, test, diagnostic LAN en
lecture seule) au lieu de conclure au blocage. Un accès manquant (SSH, jeton)
bloque l'étape qui l'exige, pas le reste de la ligne.
Un élément `TASK_<changement>-<n>` est une tâche OpenSpec marquée `[hors-ligne]` :
elle se livre en PR Draft sans runtime (`DEPLOYED`/`ACCEPTED` `NOT_RUN`). Ne marquer
ainsi qu'une tâche codable et testable sans TrueNAS, SSH, coffre ni propriétaire.
Le propriétaire ne répond pas pendant une passe : contester la question, appliquer
le défaut réversible et noter le reste dans « Décisions différées » de la PR.
Le modèle reproduit la défaillance avec le test ciblé et corrige le code, la
configuration ou le contrat concerné ; les modifications restent petites,
réversibles et accompagnées d'un test négatif adapté. Une erreur de CI prouvée
se corrige dans le code ; elle ne devient pas une simple proposition. Un
blocage de secret, autorisation, matériel ou runtime est documenté sans
mutation spéculative. La compétence architecturale (TrueNAS, ZFS, Cilium,
Backstage, Vaultwarden) reste un jugement nécessitant lecture ciblée de la
skill pertinente.

Après le commit, depuis le **même clone**, répéter :

```bash
python3 scripts/agent-pass-triage.py check --repo-root "$PWD" --run-id "$PASS_RUN_ID"
```

La validation complète de publication demeure `mise run agent-pre-push`
exécutée sur la Workstation, **sur le SHA commité**, sortie redirigée vers un
journal de `~/w/nabla-ops/logs/` dont seules les 15 dernières lignes sont lues
(`> "$log" 2>&1; tail -n 15 "$log"`) ; de même, `gh` toujours avec `--json … --jq`. Le contrôle automatique
ne prétend pas remplacer L3 ni accepter une recette TrueNAS. L'agent ne
fusionne pas et laisse sa PR en Draft jusqu'aux validations appropriées.

## Restitution

Depuis la **racine du clone** :

```bash
python3 scripts/agent-pass-triage.py report --repo-root "$PWD" --run-id "$PASS_RUN_ID"
```

Reprendre les faits calculés par la commande, puis expliquer brièvement ce
qui a changé et ce qui manque. Les résultats d'un autre SHA ne valent pas
preuve. Sans réception connectée, `DEPLOYED` et `ACCEPTED` sont `NOT_RUN`.

Pendant une exécution de job planifié, chaque message intermédiaire doit
**contenir réellement un appel d'outil** : ne pas se contenter d'annoncer le
prochain appel. Les outils de lecture partent de la racine de l'espace de
travail ; les commandes ci-dessus partent du clone après un `cd` explicite.

## Sécurité et limites

L'autorisation de sprint historique ne transforme pas une session hors ligne
en session Workstation. Aucun `apply`, redéploiement, accès au coffre, nouveau
WAN, effacement ou contournement de hook ne découle d'une recette statique.
Ne pas publier de secrets, ni éditer `master`, ni dégrader les contrôles CI.
Les décisions de changement de flux, de coût et de rupture de compatibilité
restent soumises à l'autorité de `AGENTS.md` et à la revue du propriétaire.

Incidents datés, arbitrages, classification des règles et vérification
inter-modèles : [audit](../../../docs/agent-pass-rule-audit.md). Ils ne sont
pas chargés lors de la passe ordinaire.
