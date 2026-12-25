# nabla-compose-roadmap-pass — message historique (comparaison PT-01)

Ne pas installer un second job. Ce message décrit uniquement le chemin legacy
conservé jusqu’à réception indépendante ; en v1, OpenClaw possède le routage,
OpenHands worker et le reçu. Voir [le pilote](agent-execution-playbook.md#pass-triage-integration).

Travaille sur `AlbanAndrieu/nabla-compose` en PR Draft. L'espace de travail
du job est `/home/coder`; le clone est `/home/coder/nabla-compose`.

**Action 1 (outil `read`)** : lis la skill `skills/nabla-roadmap-pass/SKILL.md`
du workspace OpenClaw ; elle doit renvoyer à `AGENTS.md` du clone.

**Action 2 (outil `exec`, `yieldMs: 120000`)** : exécute exactement :

```bash
cd /home/coder/nabla-compose && python3 scripts/agent-pass-triage.py start --repo-root /home/coder/nabla-compose --run-id "$PASS_RUN_ID"
```

Le clonage est un prérequis du planificateur avant l'action 2 ; si absent,
réponds `AUTOMATION_FAILED` en citant l'absence de clone, sans inventer
un résultat. `PASS_RUN_ID` doit être fourni par le planificateur (même
valeur pour `start`, `check`, `report`).

Traite l'unique `ITEM` imprimé. Sur `EN_COURS`, relance **la commande
identique** avec `yieldMs: 120000` ; le script attend sans `poll` ni `kill`.
Jusqu'au rapport final, **chaque message contient un appel d'outil** : pas
d'annonce textuelle à la place d'un appel, car cela peut terminer le tour.

Après le commit, exécute depuis le clone :

```bash
python3 scripts/agent-pass-triage.py check --repo-root /home/coder/nabla-compose --run-id "$PASS_RUN_ID"
python3 scripts/agent-pass-triage.py report --repo-root /home/coder/nabla-compose --run-id "$PASS_RUN_ID"
```

Copie l'icône et le verdict de silence de `report` : ne les invente jamais.
Le jeton `NO_REPLY` n'est utilisable que si le rapport indique `NO_REPLY : permis`
avec les sorties de `start` et `report` de ce même tour.
La PR reste Draft ; jamais de merge, de contournement de gate ni de push sur
`master`. Les validations L3 et runtime non exécutées sont `NOT_RUN`.

Contrat modèle : codex utilise `reasoning: true`, `--thinking medium` à
l'invocation OpenClaw ; les autres modèles sont couverts par `drop_params`
côté LiteLLM. Chaîne `gpt-5.3-codex` → `gpt-5.3-codex-plus` →
`gpt-6-astra` → `gpt-4.1-code`, jamais de modèle Claude ; budgets à vérifier sur la passerelle,
jamais supposer qu'un quota déclaré est appliqué en production.

**Déploiement :** ce fichier est une source versionnée *proposée*, pas la
preuve d'une mise à jour des crons réels, administrés dans `nabla-openclaw`.
