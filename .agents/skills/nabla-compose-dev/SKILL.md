---
name: nabla-compose-dev
description: Boucle de développement de nabla-compose (dépendances, tests du plus ciblé au plus large, publication en PR Draft, interdits). À consulter pour les commandes propres au dépôt et la publication, quel que soit l'exécutant (OpenClaw, Codex, workstation).
---

# nabla-compose — boucle de développement

Ce dépôt décrit l'infrastructure (TrueNAS, Talos, pfSense, secrets,
Cloudflare) : une tâche de code **modifie** le dépôt, elle ne l'applique
jamais. Le clone vient de GitHub, jamais du checkout de déploiement TrueNAS
(`/mnt/cpool/compose/nabla-compose`), qui contient des secrets.

L'exécutant (devbox, Codex, workstation) fournit le clone et le moteur de
passe ; ce skill ne décrit que ce qui est propre au dépôt.

## 1. Avant d'éditer

- Lire `AGENTS.md`, puis un ou deux skills utiles de `.agents/skills/`
  (`local-first-quality` décrit les niveaux L0–L3).
- Ne pas cloner les sous-modules (`apps/fastapi-sample`, `apps/openclaw`,
  `litellm`…) : autres dépôts, hors périmètre ; n'en initialiser un que si la
  tâche l'exige, en lecture seule.
- Choisir le mode par capacité réelle : `AGENT_EXECUTION_MODE=offline` par
  défaut, `workstation` seulement sur une workstation vérifiée.
- Reprendre la PR ouverte compatible ; sinon une branche de fonctionnalité
  depuis `origin/master`. Jamais d'écriture sur `master`.

## 2. Vérifications, du plus ciblé au plus large

```bash
export AGENT_EXECUTION_MODE=offline
uv sync --frozen
uv run pytest -q tests/<fichier_le_plus_proche>.py   # L1 ciblé
just offline                                         # L1 syntaxique, sans dépendance
just context && just preflight                       # L0, mise requis
mise run agent-loop && mise run agent-fix            # L2, workstation
mise run agent-pre-push                              # L3, sur le SHA commité
```

Dans un bac à sable sans réseau sortant ni accès LAN/TrueNAS, une
vérification qui télécharge, sonde le LAN ou appelle un service externe est
`NOT_RUN` avec sa raison, jamais un PASS. Il en va de même pour un outil
absent (`mise`, Docker, scanners) : `just quality`, `just pre-push` donnent
alors `NOT_RUN`. Ne lancer aucune recette qui se connecte à un hôte
(`*-apply`, `truenas-*`, `*-tunnel*`), même en `check`, sans autorisation de
la tâche.

## 3. Publier

- Commit au format Conventional Commits, en anglais ; n'indexer que ses
  fichiers (`git add <fichier>`), jamais `git add -A`/`.`, jamais
  `--no-verify`.
- `mise run agent-pre-push` (aussi le hook pre-push) passe sur le SHA exact
  avant tout `git push`. Hors workstation, la PR reste Draft et le corps donne
  les commandes de réception à lancer sur la workstation pour ce qui est
  `NOT_RUN`.
- Corps de PR en français selon le gabarit du skill
  [`pr`](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/workspaces/coder/skills/pr/SKILL.md)
  (Résumé, Preuves avant/après au SHA, Risque de fusion, Statuts).
- PR Draft ; pas de merge, pas de Ready, pas de relance CI implicite.

## Interdits propres à ce dépôt

- Lire, créer ou modifier un `.env`, `.env.secrets` ou un fichier sous
  `/mnt/cpool/secrets/` ; un secret ne passe jamais dans un diff ou un message.
- Affaiblir une protection (authentification, exposition publique, pare-feu,
  ruleset, gate) ou supprimer une donnée persistante.
- Appliquer `docker compose up/down`, `kubectl apply`, `helm upgrade`, une
  migration ou un redémarrage comme validation.
