# FastAPI Sample — montée de version 1.56.0 (préparation TrueNAS)

> **Draft / staging uniquement, 5 décembre 2026.** Aucune installation, migration, relance ni recette WAN n'est accomplie par cette PR. L'autorité de déploiement reste `scripts/truenas/update-fastapi-sample.sh` (garde de profils opérationnels et vérification de l'image). Ne pas contourner ces contrôles.
>
> Source : [release FastAPI Sample 1.56.0](https://github.com/AlbanAndrieu/fastapi-sample/releases/tag/1.56.0), tag immuable pointant vers `f12fc928bb718313f4a5e1044814862d6c90f652`. Gitlink précédent : `b176a94a8e51e4082c211808c5260bb0f4f7fb3f`. Diff source : **19 commits, 46 fichiers**. Le tag `1.56.0` n'inclut **pas** les PR Draft FastAPI #500/#501/#502.

## Portée

- Changement **uniquement** du gitlink `apps/fastapi-sample` vers le tag `1.56.0` et de ce runbook. `apps/sample/compose.yml` reste inchangé : port `8091`, protection Cloudflare, variables/secrets TrueNAS, limites mémoire, volumes et probes conservés.
- Nouveaux éléments dans la plage comparée : route privée de pentest, pilotage de sécurité des modèles, prévisualisation des profils homelab, comparateur public H05. Recetter particulièrement la frontière OWNER, les erreurs 401/403/429 et l'état `503` quand LiteLLM est indisponible. Ne pas élargir les clés ni activer `uncensored` depuis une URL publique.
- Les validations H17/H05/H13 restent distinctes de la mise à jour du package. Ne pas attribuer `ACCEPTED` aux routes sur la base de la seule release.

## Préflight — poste connecté autorisé, lecture seule

Depuis la **racine réelle** du clone `nabla-compose`, branche et worktree dédiées :

```bash
git status --short
git submodule status apps/fastapi-sample
git -C apps/fastapi-sample rev-parse HEAD
git -C apps/fastapi-sample describe --tags --exact-match HEAD
docker compose -f apps/sample/compose.yml config --quiet --no-interpolate --no-env-resolution
# Avant la mutation, relever et sauvegarder en privé :
bash scripts/truenas/diagnose-fastapi-sample.sh --cycles 1 --color never
```

Bloquer la suite si la configuration diffère, si les variables/secrets `0600` sont absents, si le profil opérationnel interdit l'opération, si la sauvegarde/rollback de l'image précédente n'est pas vérifiable ou si le serveur est déjà dégradé. Les sorties privées ne vont pas dans Git.

## Application contrôlée — uniquement depuis TrueNAS après préflight

```bash
cd /mnt/cpool/compose/nabla-compose
# Épingler le tag : ne pas utiliser la valeur par défaut REF=master (ref mouvante).
sudo env FASTAPI_SAMPLE_REF=1.56.0 FASTAPI_SAMPLE_DEPLOY_MODE=pull \
  bash scripts/truenas/update-fastapi-sample.sh
```

Le mode `pull` **échoue fermé** si l'image de release n'est pas disponible ou si le registre retourne 429. Ne pas forcer de rebuild Docker Hub ni modifier le profil pour le contourner. Un build local `FASTAPI_SAMPLE_DEPLOY_MODE=build` est une décision séparée, après vérification des images de base et des quotas.

## Recette et rollback

- Attester `/health`, `/v2/version`, le SHA source `f12fc928`, digest/image ID du conteneur et `BUILD_REVISION`. Vérifier les probes depuis TrueNAS, puis Gatus/Prometheus et Cloudflare Access avec point de vue autorisé (refus anonymes attendus).
- Rejouer les tests des routes OWNER, API V2, RSS, quotas LiteLLM, et une UI après suspension/reconnexion. Distinguer erreurs d'autorisation `DENIED`, service `DOWN`, absence de preuve `NOT_RUN` et historique `STALE`.
- **Rollback préparé, non lancé :** conserver l'image actuelle et la version de configuration avant application ; sur décision opérateur, utiliser `FASTAPI_SAMPLE_REF=b176a94a8e51e4082c211808c5260bb0f4f7fb3f` et le mode de déploiement préalablement éprouvé pour ce SHA, puis vérifier à nouveau l'image et le schéma DB. Ne pas restaurer des données ou réinitialiser une base sans procédure approuvée.
- Reporter dans [la roadmap](../roadmap-portfolio.md) le **SHA du code, digest d'image, date UTC, environnement, point de vue et preuves de retour arrière**. Sans cette chaîne, `DEPLOYED/ACCEPTED = NOT_RUN`.

**Statut de la PR** : version/gitlink préparés ; tests de qualité Compose, CI, disponibilité de l'image release et réception TrueNAS **NOT_RUN** depuis l'environnement GitHub/API.
