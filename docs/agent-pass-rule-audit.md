# Audit des consignes d'agents — nabla-compose — 05/12/2026

Périmètre : textes de démarrage et instructions **effectivement susceptibles
d'être chargés**. `AGENTS.md` est prioritaire. Les entrées OpenClaw sont
gérées dans **nabla-openclaw** et ne sont pas automatiquement installées
quand ce dépôt change. Source Git pour les tailles : `master` du 05/12.

## Inventaire de chargement (UTF-8)

| Texte | Avant (octets) | Après | Exécutant / moment |
| --- | ---: | ---: | --- |
| `AGENTS.md` | 10 830 | inchangé | toutes les familles au démarrage |
| `CLAUDE.md` | 314 | inchangé | Claude Code, adaptateur |
| `.claude/CLAUDE.md` | 313 | inchangé | Claude à la demande |
| `agent.md` | 1 877 | inchangé | OpenCode build (petit modèle) |
| `.opencode/agents/build.md` | 1 850 | inchangé | OpenCode build `gpt-4.1-mini` |
| `.agents/skills/nabla-roadmap-loop/SKILL.md` | 10 511 | 3 175 | GPT-4.1, Codex, Claude selon job roadmap |
| `.agents/skills/local-first-quality/SKILL.md` | 6 088 | inchangé | familles, CI sur demande |
| `docs/agent-execution-playbook.md` | 6 109 | inchangé | familles, en référence conditionnelle |
| `docs/agent-pass-job.message.md` | absent | 2 316 | gabarit pour le scheduler OpenClaw (proposé) |
| `policies/cron/roadmap-pass.message.md` (nabla-openclaw #55) | 5 043 | hors dépôt | job gpt-5.3-codex, puis Claude et gpt-4.1 en fallback |
| `workspaces/coder/skills/nabla-roadmap-pass/SKILL.md` (nabla-openclaw #55) | 17 858 | hors dépôt | trois familles, skill externe au clone |
| `pr-body.md` (template interne skill OpenClaw) | variable | hors dépôt | tous, généré par la session |

Le vrai inventaire des **autres skills/prompt/templates conditionnels**
(dont `.agents/skills/*/SKILL.md`, `.opencode/commands/*`, gabarits de
PR, `.claude/rules/*`) se calcule sur le checkout exact avec :

```bash
cd /chemin/absolu/nabla-compose
python3 scripts/agent-pass-triage.py inventory --repo-root "$PWD"
```

Cette commande énumère leurs tailles, mais ne prétend pas qu'ils sont chargés
à chaque passe. Elle ne suit pas les fichiers du dépôt OpenClaw ; les deux
fichiers externes ci-dessus sont un instantané de la PR #55, non un runtime
réceptionné. Une lecture conditionnelle n'est pas une lecture obligatoire.

## Classification des prescriptions effectives

Règles groupées par *unité normative*, les références `fichier:ligne`
pointent vers les versions avant ce lot. Les anecdotes historiques sont
exclues de la nouvelle skill : l'assertion de non-régression vit dans les
tests, pas dans la fenêtre de contexte du modèle.

| fichier:ligne | règle | classe |
| --- | --- | --- |
| `AGENTS.md:5-12` | hiérarchie projet/skill externe/exemple fournisseur | GARDE-FOU |
| `AGENTS.md:13` | ZFS, Vaultwarden, CSI préservés ; pas d'apt/compose/apply accidentel | GARDE-FOU |
| `AGENTS.md:15-19` | sécurité, ownership par dépôt, script versionné `check/apply` | GARDE-FOU |
| `AGENTS.md:20` | statut CODED ≠ TESTED ≠ DEPLOYED ≠ ACCEPTED | DÉTERMINISTE |
| `AGENTS.md:21-24` | ni push, ni commit, ni API par défaut sur `master` | GARDE-FOU |
| `AGENTS.md:25-31` | capacités Workstation vs offline ; runtime interdit sans preuve | GARDE-FOU |
| `AGENTS.md:32-47` | ordre TrueNAS / Cloud et interprétation 401/403/STALE | DÉTERMINISTE |
| `AGENTS.md:48-55` | une tâche/PR, sources minimales, L1 ciblé | DÉTERMINISTE |
| `AGENTS.md:56-63` | budget de contexte, jobs/logs bornés, skill sur demande | DÉTERMINISTE |
| `AGENTS.md:64-78` | PR compatible avant nouvelle, rebase/revue, Draft, pas de merge | GARDE-FOU |
| `AGENTS.md:79-87` | L1/L2/L3 sur le HEAD, autofix à revalider | DÉTERMINISTE |
| `AGENTS.md:88-97` | chargement OpenCode sans instruction dupliquée | GARDE-FOU |
| `CLAUDE.md:1-7` | adaptateur, mode workstation uniquement vérifié | GARDE-FOU |
| `.claude/CLAUDE.md:1-6` | règles Claude conditionnelles, AGENTS canonique | GARDE-FOU |
| `agent.md:1-14` | choix contexte, branche, CI, status mode selon capacités | DÉTERMINISTE |
| `agent.md:15-28` | correction de code et jugement de la plus petite modification | JUGEMENT |
| `.opencode/agents/build.md:1-14` | modèle, commandes d'amorce et périmètre | DÉTERMINISTE |
| `.opencode/agents/build.md:15-32` | refactor borné, erreurs, lecteur sans secrets | JUGEMENT |
| `.agents/skills/local-first-quality/SKILL.md:11-35` | mode, PR, source prioritaire | GARDE-FOU |
| `.agents/skills/local-first-quality/SKILL.md:36-79` | portes L0/L1/L2/L3, état SHA et exécutable | DÉTERMINISTE |
| `.agents/skills/local-first-quality/SKILL.md:80-109` | convergence, attente, CI et log échoué | DÉTERMINISTE |
| `.agents/skills/local-first-quality/SKILL.md:110-135` | adapter une source, installation d'une skill externe | GARDE-FOU |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:12-34` | activation de services sans demande en sprint historique | CONTRADICTION |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:35-50` | demander seulement au cinquième passage, actions auto | CONTRADICTION |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:51-58` | Vaultwarden via session et secret en runtime | GARDE-FOU |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:59-71` | PR existante, branches, pas de merge | DÉTERMINISTE |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:72-92` | priorité, état et gates des items | DÉTERMINISTE |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:93-113` | gitlinks mis à jour à toute passe ; compteur de passes | CONTRADICTION |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:114-136` | portefeuille unique H01–H21, receipts, ne pas refaire gates reçus | DÉTERMINISTE |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:137-188` | incidents stash, .venv, next typegen, gitlinks, I/O, etc. | ANECDOTE |
| `.agents/skills/nabla-roadmap-loop/SKILL.md:189-195` | état durable, blocages et compteur dans runbook | DÉTERMINISTE |
| `docs/agent-execution-playbook.md:5-40` | branche compatible, accès runtime, mode API-only | GARDE-FOU |
| `docs/agent-execution-playbook.md:42-63` | chargement adaptateurs et script propriétaire | GARDE-FOU |
| `docs/agent-execution-playbook.md:65-90` | probe d'état d'abord TrueNAS, puis Cloud | DÉTERMINISTE |
| `nabla-openclaw:policies/cron/roadmap-pass.message.md:1-21` | premier read, deuxième appel exec, chemins explicites | DÉTERMINISTE |
| `nabla-openclaw:policies/cron/roadmap-pass.message.md:23-62` | toujours appeler un outil jusqu'au rapport ; attendre une porte longue | DÉTERMINISTE |
| `nabla-openclaw:policies/cron/roadmap-pass.message.md:64-79` | CI rouge à corriger, aucune icône autonome, silence calculé | DÉTERMINISTE |
| `nabla-openclaw:policies/cron/roadmap-pass.message.md:80-100` | branch/Draft/master/no-merge | GARDE-FOU |

## Contradictions tranchées (deux sources citées)

1. **Runtime** : `nabla-roadmap-loop/SKILL.md:12-27` autorise des apply/restarts
   sans nouvelle question ; `AGENTS.md:25-31` interdit toute invocation LAN
   depuis un agent hors ligne et demande une capacité et une autorisation
   prouvées. **Décision :** `AGENTS.md` gagne ; les recettes sont `NOT_RUN`
   tant que la Workstation n'a pas exécuté les commandes autorisées.
2. **Questions** : `nabla-roadmap-loop/SKILL.md:35-50` reporte toutes les
   questions après cinq passes ; `AGENTS.md:13,64-78` impose une approbation
   pour skill externe ou architecture non revue. **Décision :** ne pas
   contourner une approbation, noter le blocage, continuer les autres items.
3. **Gitlinks** : `nabla-roadmap-loop/SKILL.md:93-103` exige un pin global en
   fin de passe ; `AGENTS.md:48-63` impose un périmètre de changements étroit,
   plus `AGENTS.md:64-78` protège les travaux concurrents. **Décision :** pin
   uniquement si la tâche demande un cutover de sous-module et après revue
   des diff/SHAs ; ne pas déplacer des gitlinks dans un changement d'agent.
4. **Skill CI** : `local-first-quality/SKILL.md:98-107` propose `[skip ci]`
   pour économiser les crédits ; `AGENTS.md:21-24` et `AGENTS.md:79-87`
   interdisent de bypass les contrôles requis. **Décision :** ne jamais
   supprimer des required checks ou présenter une CI ignorée comme verte.
5. **Commandes d'amorce** : `.opencode/agents/build.md:10-13` demande mise
   sans condition ; `AGENTS.md:25-31` limite les commandes au mode et à la
   toolchain disponibles. **Décision :** capacité avant commande ; `NOT_RUN`
   si le binaire manque.

## Contrats de non-régression

- **gpt-4.1 / gate abandonnée** : un `start` ré-invoqué retrouve son worker par
  SHA sans exécuter deux portes ; `EN_COURS` ne vaut pas `NOT_RUN`.
- **gpt-4.1 / master rouge** : une CI rouge est un `ITEM`, jamais une proposition,
  et `report` interdit le silence et l'icône verte.
- **gpt-4.1 / ✅ erroné** : l'icône nécessite porte `PASS` sur HEAD propre,
  code commité, PR sans check rouge, état GitHub exploitable.
- **codex / message sans outil** : la skill et le message job prescrivent
  l'appel effectif avant tout rapport et ne contiennent pas de préambule
  « je vais appeler ... ». Contrat statique sur ces marqueurs.
- **codex / NO_REPLY prématuré** : `report` exige l'identifiant de run et une
  sortie `start` sur le même SHA, sans erreur ni PR.
- **concurrency** : le lock empêche deux workers de gate pour un même SHA.
- **sources** : tailles et provenance calculées à la lecture, non devinées.
- **statuts** : `DEPLOYED`/`ACCEPTED` restent `NOT_RUN` sans observation runtime.

Contrôle de la passerelle à vérifier : `apps/litellm/config.yaml` a
`litellm_settings.drop_params: true` et un ordre codex FREE → PLUS → Claude
→ GPT-4.1 ; les caps indiqués le 05/12 (PLUS 20 USD / 7 j,
Claude 50 USD / 7 j) ne prouvent pas le bon fonctionnement en runtime.
La déclaration `reasoning: true` existe dans le provider OpenClaw, hors de
ce dépôt ; `--thinking medium` est un paramètre du job à tester en recette.

## Validation inter-modèles — résultat réel

| Modèle | HEAD de l'essai | Durée | Coût | Résultat |
| --- | --- | --- | --- | --- |
| gpt-4.1 | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| gpt-5.3-codex (reasoning, medium) | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |
| Claude | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |

Depuis une **Workstation autorisée**, après synchronisation de la PR Draft :

```bash
cd /chemin/absolu/nabla-compose
python3 -m unittest -q tests/test_agent_pass_triage.py
python3 scripts/agent-pass-triage.py inventory --repo-root "$PWD"
export PASS_RUN_ID="comparaison-$(git rev-parse --short HEAD)"
python3 scripts/agent-pass-triage.py start --repo-root "$PWD" --run-id "$PASS_RUN_ID"
python3 scripts/agent-pass-triage.py check --repo-root "$PWD" --run-id "$PASS_RUN_ID"
python3 scripts/agent-pass-triage.py report --repo-root "$PWD" --run-id "$PASS_RUN_ID"
mise run agent-pre-push
```

Pour le comparatif, exécuter **la même tâche, le même HEAD et la même
configuration de clé** dans trois sessions OpenClaw isolées, avec les
modèles demandés ; mesurer durée monotone, coût réel LiteLLM, nombre d'appels
d'outils, corrections et verdict de tests, puis inscrire le SHA et les reçus
privés datés. Une simulation locale ne mesure ni les prix ni l'aptitude des
modèles en runtime. **Aucune modification TrueNAS n'est autorisée par cet audit.**
