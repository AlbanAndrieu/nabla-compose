# FastAPI Sample 1.57.0 — mise à niveau TrueNAS (préparation)

> 5 décembre 2026 · **Draft — CODED sur branche, TESTED/DEPLOYED/ACCEPTED : NOT_RUN**.
> Suivre le [runbook de validation et rollback 1.56.1](fastapi-sample-upgrade-1.56.1.md) : les mêmes contrôles de profil opérationnel, de secrets 0600, image/SHAs et captures privées s'appliquent.

## Périmètre exact

- Sous-module `apps/fastapi-sample` : `d6b7849fa95757ff29ad2e0535e4b5b8c7bd2be4` → tag FastAPI Sample `1.57.0` (`fee00665de630ac6467f55ca1d971a5d3b0ca4a1`), évolution **3 commits**, sans divergence de branche.
- Release [1.57.0](https://github.com/AlbanAndrieu/fastapi-sample/releases/tag/1.57.0) : `scripts/compare-ui-services.py --expect-total` (H05). Elle embarque le builder Docker uv `0.12.22` fusionné précédemment ; aucun changement de Compose, Cloudflare, volumes, profils, secrets, ports ou ressources dans cette PR.
- La [PR H17 #501](https://github.com/AlbanAndrieu/fastapi-sample/pull/501) n'est **pas fusionnée** et **n'est pas incluse** dans la release 1.57.0.
- La CI historique de FastAPI #502 a rapporté `QG_BASE_STALE` car son preflight comparait à `origin/master` mobile. Le correctif CI est proposé sur la PR #501 ; un ancien run rouge n'atteste pas l'échec du binaire 1.57.0.

## Recette avant déploiement

Depuis un worktree Compose propre, sur le SHA exact de cette PR :

```bash
git submodule status apps/fastapi-sample
git -C apps/fastapi-sample rev-parse HEAD
python3 scripts/quality/check-roadmap-portfolio.py --check
python3 -m pytest -q tests/test_truenas_app_lifecycle_contract.py
mise run agent-pre-push
```

**Depuis TrueNAS, après validation opérateur et sauvegarde des preuves de version/image/digest et rollback :**

```bash
cd /mnt/cpool/compose/nabla-compose
sudo env FASTAPI_SAMPLE_REF=1.57.0 FASTAPI_SAMPLE_DEPLOY_MODE=pull \
  bash scripts/truenas/update-fastapi-sample.sh
```

Le mode pull est fail-closed : **ne jamais** forcer un build Docker Hub en cas d'échec/quota, désactiver la protection du profil TrueNAS, ni exposer des clés OWNER. La commande ci-dessus est une **recette proposée, non exécutée**.

Après déploiement : image SHA/`/v2/version` égaux à `fee00665de630ac6467f55ca1d971a5d3b0ca4a1`, `/health` et route H05 `--expect-total`, SONDES Gatus/Prometheus, contrôles anonymes refusés, Cloud/TrueNAS sur une même fenêtre UTC. Un merge est seulement `CODED`. Conserver l'ancienne image et l'inventaire des montages ; rollback via le SHA précédent sous approbation et le script versionné, pas une restauration destructive implicite.

**État** : version source comparée ; tests locaux, disponibilité du tag GHCR, déploiement, recette runtime et rollback réel `NOT_RUN`.
