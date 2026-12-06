# Mise à jour graduelle des images de la stack TrueNAS — 5 décembre 2026

> **PR Draft / code préparé seulement.** Aucune installation, migration DB, redémarrage, exposition publique ou copie de secret n'est autorisée par ce fichier. Préserver les profils opérationnels et les volumes ZFS. Ne pas traiter les tests statiques comme une validation de compatibilité runtime.

## Versions et bénéfices vérifiés

| Service | Image actuelle (avant la PR) | Image proposée | Release officielle et point d'attention |
| --- | --- | --- | --- |
| **Traefik** | `docker.io/traefik:v3.7.0` | `v3.7.20` | [v3.7.20 — 23/11/2026](https://github.com/traefik/traefik/releases/tag/v3.7.20) : correctifs de trois advisories GHSA, assainissement des champs providers/logs, correction ACME/OCSP. Rester en 3.7 plutôt que prendre immédiatement 3.8 et sa migration. |
| **Grafana** | `grafana/grafana:13.1.3` | `13.1.11` | [v13.1.11 — 24/11/2026](https://github.com/grafana/grafana/releases/tag/v13.1.11) : correctifs CVE-2026-107561, CVE-2026-88943 et CVE-2026-88960 ; rester dans la même ligne 13.1. Vérifier la compatibilité des plugins. |
| **CrowdSec** | `crowdsecurity/crowdsec:v1.8.1` | `v1.8.2` | [v1.8.2 — 26/10/2026](https://github.com/crowdsecurity/crowdsec/releases/tag/v1.8.2) : WAF rate limiting opt-in, empreintes JS, performance d'analyse/AppSec. Aucune nouvelle fonction anti-bot active par défaut ; tester LAPI et bouncer Traefik. |
| **Dependency-Track** | `ghcr.io/dependencytrack/{apiserver,frontend}:5.2.0` | `5.2.2` pour **les deux** | [5.2.2 — 18/11/2026](https://github.com/DependencyTrack/dependency-track/releases/tag/5.2.2) : correctif de révocation des sessions, cache/mémoire, EPSS/ENISA, GHSA Rust et politiques CEL. **Sauvegarder et vérifier l'état de la DB** avant toute migration. |
| **FastAPI Sample** | Sous-module initial `b176a94a`, première wave 1.56.1 `d6b7849f` | **[1.57.0](https://github.com/AlbanAndrieu/fastapi-sample/releases/tag/1.57.0) / `fee00665` (Draft #526)** | H05 `--expect-total` ; [runbook 1.57.0](fastapi-sample-upgrade-1.57.0.md). Release du 05/12 hors délai Renovate 7 jours : **staging sans GO de déploiement**. |

Renovate : `minimumReleaseAge=7 days`, `automerge=false` sur ces services. Les quatre versions d'images datent d'au moins sept jours au 5 décembre 2026. **Les tags Docker, plateformes et digests restent à vérifier au registre** avant déploiement ; une release GitHub ne prouve pas l'existence de chaque architecture. Conserver un digest de l'ancienne image et la sauvegarde spécifique des volumes. Les images sont volontairement des tags de version (aucun `latest` ajouté), sans digest imaginé.

## Waves de déploiement — séquentielles, jamais globales

| Wave | Composant | Préflight/rollback obligatoire | Critère de réception |
| --- | --- | --- | --- |
| 0 | **Git/Workstation** | `git status --short`, versions, `docker compose config` sur chaque fichier, tests locaux et audit Renovate, comparaison des digests dans les registres | PASS local sur le SHA exact, **aucun container modifié** |
| 1 | **Dependency-Track** | Sauvegarde PostgreSQL et version de schéma ; vérification `sslmode=verify-full`, endpoint privé et clés | API 401 anonyme, import CycloneDX/traitement asynchrone/réimport dédupliqué H13 |
| 2 | **Grafana** | Sauvegarde données/plugins, compatibilité plugins, health/API et provisionnement des datasources | Dashboards/Grafana et requêtes Prometheus/Loki/Tempo corrects, métriques fraîches |
| 3 | **CrowdSec** | Sauvegarde config/data, inventaire et santé LAPI, politique AppSec, bouncer, machine key | Ingestion Traefik, décision LAPI et bouncer, tests de refus négatifs sans ouverture WAN |
| 4 | **Traefik** | Sauvegarde `acme.json`/certificats, fichiers dynamiques, source d'IP client et proxy, `insecureSkipVerify=false` | TLS/SNI, routes internes et Cloudflare, plugin CrowdSec, métriques et absence de 5xx ; rollback immédiat si régression |
| 5 | **FastAPI Sample** | [Runbook 1.57.0](fastapi-sample-upgrade-1.57.0.md), précédent [1.56.1](fastapi-sample-upgrade-1.56.1.md), seulement après maturité et digest d'image prouvé | H17/H05 (OWNER + SERVICE, 401/403/429, état `DENIED` distinct de `DOWN`) et smoke RSS |

**N'effectuer aucune wave automatiquement.** Exiger, pour chaque wave, un opérateur connecté, une fenêtre d'interruption acceptée, `app.query`, sauvegarde et image précédente, plan `--check`, autorisation de la mutation, puis smoke réel + rollback préparé. La présence d'un tag sur GitHub n'est ni `DEPLOYED` ni `ACCEPTED`.

## Contrôles de source — à lancer dans un clone dédié

```bash
cd /chemin/absolu/nabla-compose
git diff master...HEAD -- apps/traefik/compose.yml apps/grafana/compose.yml apps/crowdsec/compose.yml apps/dependency-track/compose.yml
python3 -m unittest -q tests.test_stack_release_upgrade_contract
python3 -m unittest -q tests.test_renovate_config_contract
for app in dependency-track grafana crowdsec traefik; do
  docker compose -f "apps/$app/compose.yml" config --quiet --no-interpolate --no-env-resolution || exit 1
done
mise run agent-pre-push
```

Le rendu Compose est une validation syntaxique et de références ; certains fichiers `env_file` TrueNAS n'existent que sur le NAS et nécessitent une recette dédiée. **Ne pas remplacer** des variables manquantes par des secrets artificiels ni désactiver les exigences TLS. Les revalidations CI sur les PR **Draft** peuvent être `skipped`; ne pas les déclarer vertes.

**Réception non exécutée au 5 décembre 2026 : `NOT_RUN`.** Les tests complets sur la Workstation, la résolution des digests dans les registres, la disponibilité des fichiers/secrets TrueNAS, les validations Compose avec l'environnement de production, le déploiement, les smokes et les exercices de rollback sont **NOT_RUN**. Un tag de release et des contrats Git ne valent pas une validation runtime.

## Avancement gitlink vers FastAPI Sample 1.58.0 (06/12)

Le submodule `apps/fastapi-sample` pointe maintenant sur le commit `e6ae81a3e4a492b47d415a558702f555c6de2e65`, correspondant au tag Git immuable **1.58.0** vérifié dans `AlbanAndrieu/fastapi-sample` ; l'ancien jalon **1.57.0** reste documenté ci-dessus. Ce relevé est une **preuve du gitlink déclaré**, pas une preuve `DEPLOYED` ni `ACCEPTED` sur TrueNAS. L'alignement du test doit suivre le tag réellement versionné sans revenir à une version antérieure.
