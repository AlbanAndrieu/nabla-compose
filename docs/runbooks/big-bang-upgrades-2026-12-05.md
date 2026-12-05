# Plan d'upgrade Big Bang — autorisation opérateur du 5 décembre 2026

**Décision expresse** : le propriétaire autorise une mise à niveau **massive et rapide** du homelab, y compris une interruption des services. Il ne demande pas un blue/green systématique ni un accord renouvelé pour chaque App. Cette autorisation **ne permet pas** de supprimer des données, d'affaiblir l'authentification, de publier de nouveaux ports ni de supprimer une sauvegarde/les secrets. Le périmètre est celui des images et outils versionnés ci-dessous. **Langfuse et Home Assistant/HAOS sont exclus des mutations de ce lot.** La réception H17 → H05 → H13 → H10 → H04 → H19 → H18 reste inchangée.

**État source : CODED** ; Workstation, validation des digests OCI sur la plateforme, installation TrueNAS, tests de restauration et réception runtime **NOT_RUN** depuis l'API GitHub. Les anciennes déclarations d'état et logs ne représentent pas la version effectivement en exécution.

## Périmètre du lot Git — revue 5 décembre 2026

| Domaine | Ancien → préparé | Risque spécifique |
| --- | --- | --- |
| Observabilité | Gatus 5.36.0→5.38.0 ; Prometheus 3.13.2→3.16.0 ; Loki 3.7.6→3.7.11 | Ne pas perdre config Gatus/Pi-hole, règles PromQL, TSDB/WAL, ingestion Loki/CrowdSec ; CI promtool doit utiliser exactement la version cible |
| DNS | Pi-hole 2026.07.2→2026.11.0 | Préserver DNS LAN et config, valider Freebox/routeur et *.int avant reprise des sondes |
| EDR | Wazuh manager+indexer+dashboard 4.14.7→4.14.11 | Versions identiques ; sauvegarder indexer, certs, users/keystore, tester TLS et agent enrollment |
| Stockage/SMART | Scrutiny web+collector 0.9.3→0.10.0 | Historique SMART, WWN/UUID, influx ; ne pas effacer de données en cas d'erreur de migration |
| Core | Redis 8.8.0→8.12.1 | Persistence ACL et compatibilité clients, snapshot/backup RDB/AOF ; ne pas réutiliser l'identité Redis pour des workloads non autorisés |
| Disponibilité/portails | Uptime Kuma 2.5.10-rootless→2.5.13-rootless ; Homarr 2.6.0→2.16.0 ; Dozzle 10.6.3→11.6.1 | Dozzle **version majeure**, exige revue des droits au Docker Socket Proxy et de l'authentification ; sauvegarde Kuma/Homarr |
| UI IA | Open WebUI 0.11.0→0.13.5 ; LiteLLM main-stable→v1.112.2 | Migrations de base Open WebUI, politiques d'accès modèles ; contrôler le budget/rate limit, Langfuse tracing uniquement comme **consommateur non muté** |
| Automatisation | n8n latest→3.4.4 | Tag flottant d'origine : relever la version réellement déployée avant une migration, sauvegarder workflows, credentials chiffrés et clé N8N_ENCRYPTION_KEY ; v3 peut introduire des ruptures |
| Sentry self-hosted | Sentry/Snuba/Taskbroker/Relay 26.8.0→26.11.0 ; ClickHouse dédié Altinity 25.3→ClickHouse 26.8.36.3 | Migration coordonnée **critique** : l'amont exige `SENTRY_TSDB = "sentry.tsdb.snuba.SnubaTSDB"` et **AVX2** pour ClickHouse 26.8 ; [release self-hosted](https://github.com/getsentry/self-hosted/releases/tag/26.11.0) |
| Outillage immédiat | Prettier 3.4.2→3.10.2 ; Zizmor 1.31.1→1.33.1 | Contrôle formatter + analyse Actions, pas de désactivation des hooks |
| Outillage Workstation | Just 1.58.0→1.59.0 ; Dagger 0.21.10→0.21.12 ; uv 0.13.0→0.13.13 ; Terragrunt 0.97.0→1.2.4 ; Biome 2.4.12→2.6.10 | **À générer avec `mise lock` et `npm install --package-lock-only`** sur la Workstation. `mise.lock` et `package-lock.json` sont des fichiers générés, ne pas inventer les checksums ; Terragrunt 1.x implique revue des changements majeurs |
| **Langfuse** | **4.30.0, inchangé** | Exclusion explicite ; ne pas mettre à jour les images worker/UI, migrations ou bases |
| **Scanopy** | 0.19.5, **inchangé pour l'instant** | Cible 0.20.2 connue mais tags `daemon/server` dotés de SHA256 immuables : récupérer les **deux nouveaux digests réels** avant de toucher le Compose. Ne pas supprimer le pin ni inventer un digest |
| **Autres reports** | MegaLinter v9.6.0→v10.2.0, OpenSearch 2.x/3.x, Home Assistant | Migration majeure/outillage SHA GitHub Actions à vérifier ; OpenSearch dashboards non alignés, HAOS suit sa roadmap en **dernier**. Aucune promotion de ces systèmes par ce lot |

**Les tags Docker ne sont pas des preuves d'image disponible.** Avant application, l'opérateur résout les manifestes/digests multi-architecture et confirme qu'aucune régression majeure TLS/ACL/profils n'est introduite. La dérogation au `minimumReleaseAge=7 days` est limitée au lot explicitement autorisé (versions récentes n8n/LiteLLM/Homarr/Kuma/Redis) ; elle ne désactive pas Renovate globalement.

## Big Bang — un créneau, mais préflight atomique avant toute mutation

1. **Inventaire réel, read-only** : depuis Workstation autorisée, vérifier `git rev-parse HEAD`, `midclt call app.query` et IDs/digests/plateformes Docker réellement actifs ; rapprocher Compose, applications stoppées/désactivées et profils CORE/DEVSECOPS/PRIVATE_AI. Ne réveiller ni Ollama TrueNAS ni HA legacy. Déterminer les Apps qui relèvent effectivement de ce lot.
2. **Sauvegardes contrôlées** : inventorier les vrais noms ZFS `zfs list -o name,mountpoint` (ne pas déduire le nom du dataset du seul chemin), produire des snapshots des données applicatives concernées, vérifier des restaurations **à froid/isolées** des données critiques PostgreSQL, Redis, Sentry/ClickHouse, Wazuh indexer, n8n, Open WebUI, Gatus, Prometheus/Loki, Pi-hole et Scrutiny. Sauvegarder `acme.json` si l'ingress est touché. Préserver les valeurs secrètes existantes sans les imprimer ni les copier dans Git.
3. **Gates de compatibilité fail-closed** : vérifier `grep -m1 -w avx2 /proc/cpuinfo` sur l'hôte réel du ClickHouse Sentry ; vérifier version PostgreSQL dédiée (amont self-hosted 26.11 utilise PostgreSQL 18, mais le NAS partage peut-être une version différente), schéma et permissions de migration Snuba, `SENTRY_TSDB`, config ClickHouse, évènements Relay/Kafka, requêtes historiques et 401/403. En cas d'échec, **exclure Sentry de la vague**, sans faux PASS.
4. **Préflight code** : sur le SHA exact, `python3 -m unittest -q tests.test_bigbang_upgrade_contract` et `tests.test_observability_wave2_versions`, puis `mise run agent-pre-push`. Depuis un vrai runtime seulement, valider `docker compose config --quiet` sur les Apps avec leurs env/secrets existants, sans inventer des secrets. `scripts/truenas/bootstrap-repository-runtime.sh --check` et diagnostics `--check` connus. Le rapport `--check` ne doit pas créer/recréer des datasets.
5. **Application massive autorisée** : un seul créneau de coupure, regroupement des App Updates **par dépendance** (fondations DNS/Redis/ClickHouse avant consommateurs ; Wazuh composants couplés ; Sentry composantes couplées ; Gatus/Prometheus après leurs fournisseurs). Utiliser exclusivement les scripts versionnés d'App `--check` puis `--apply` et le middleware TrueNAS supporté ; **pas de `docker compose down -v`, `docker system prune`, modification arbitraire de ports/WAN, ni activation du profil DECEPTION**. Aucune nouvelle confirmation par microservice n'est nécessaire après préflight satisfaisant ; l'autorisation de Big Bang s'applique à ce créneau.
6. **Recettes puis rollback ciblé** : vérifier résolution DNS Pi-hole/Gatus, récupération Prometheus, requêtes Loki, décisions CrowdSec, EDR Wazuh, SMART Scrutiny, notifications/moniteurs Kuma, sessions Home WebUI, proxy LiteLLM et coûts/tokens. Pour Sentry, exécuter `scripts/truenas/smoke-sentry-event.sh` (Relay→Kafka→Snuba→ClickHouse) et vérifier les tables, les migrations et le rollback **compatible avec le nouveau schéma**. Un rollback d'image seul ne suffit pas après une migration de base de données. Statut `PARTIAL/NOT_VERIFIED` si le vantage ou une gate manque.

## Workstation — outils verrouillés

La commande préparatoire hors runtime est `python3 scripts/maintenance/stage-bigbang-tooling.py --check`, puis explicitement `--apply` sur une branche/worktree propre. L'application régénère `mise.lock` via `mise lock` et `package-lock.json` via `npm install --package-lock-only` ; elle prépare la convergence Biome/Dagger/Just/uv/Terragrunt sans créer des checksums factices. Exécuter `mise run agent-pre-push` puis committer **ensemble** tous les fichiers générés après revue du diff. L'upgrade MegaLinter majeur attend le SHA GitHub Actions vérifié et un test séparé, sans supprimer les garde-fous CI.

## Evidence contract

- `CODED` : Compose et documents sur SHA de PR ; `TESTED` : full L3 passé sur ce SHA ; `DEPLOYED` : images réellement constatées dans `app.query` ; `ACCEPTED` : smokes indépendants, négatifs de sécurité et rollback documentés.
- Conservation des logs et rapports privés (0600), aucune donnée de clients ou secret dans le dépôt.
- Pas de second catalogue : `apps/*/compose.yml` et Backstage V2 demeurent déclaratifs, FastAPI Sample observe uniquement ; les statuts ont priorité sur les numéros de tag.
