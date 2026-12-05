# Services Homelab — plan actif (5 décembre 2026)

> **Backlog canonique :** [portefeuille H01–H21](roadmap-portfolio.md). Ce plan ne duplique pas les 21 fiches : il affiche uniquement les prochaines **preuves de réception** et leurs dépendances. Les procédures relèvent des [runbooks](runbooks/README.md), les constats datés des [journaux d'exécution](runbooks/2026-12-04-roadmap-loop-state.md) et les incidents de `docs/incidents/`. Aucun état de production n'est déduit d'un merge GitHub.

> **Décision opérateur validée le 5 décembre :** [ordre et dépendances](roadmap-priorities-review-2026-12-05.md) — H17 → H05 → H13 → H10 → H04 → H19 → H18. Les recettes Home Assistant sont les derniers chantiers actifs. IPv6 et média/VPN demeurent différés hors séquence.

## Règles d'acceptation

`CODED` = code versionné ; `TESTED` = tests associés à un SHA ; `DEPLOYED` = installation prouvée ; `ACCEPTED` = recette runtime indépendante, datée et réussie. `PARTIAL` et `NOT_VERIFIED` ne sont pas des succès. `DENIED`, `NOT_RUN`, `STALE` et `UNVERIFIED` ne prouvent jamais `DOWN`. Conserver les preuves privées, hors GitHub public, avec provenance, horodatage et rollback.

## Priorités exécutables — décision du 5 décembre

| Ordre | Chantier | Prochaine action et gate | Référence |
| --- | --- | --- | --- |
| **1** | **H17 — Fermer les grandes recettes V2** | Recevoir quatre documents privés du même déploiement (Compose/Sample/Site/OWNER), vérifier SHA/`catalogRevision`/`entityRef`, `sentry-edge`, refus anonyme et rollback. Sans preuve runtime : `NOT_VERIFIED` et aucune suppression V1. | [Recette H17](runbooks/h17-catalog-runtime-acceptance.md) |
| **2** | **H05 — Fiabiliser les observations** | Relever `app.query`, Gatus, Prometheus et API Cloud/TrueNAS, traiter doublons, fraîcheur et états refusés ; valider FastAPI #500. Contrôler le drift FreshRSS H21 en lecture seule. | [Triage](runbooks/homelab-runtime-acceptance.md) · [DNS](dns-ingress-ownership.md) |
| **3** | **H13 — Terminer CTEM** | CycloneDX → Dependency-Track → DefectDojo (import + réimport), findings qualifiés et jointure V2 ; pilote SSH/TLS/PQC autorisé, sans scan non approuvé. | [CTEM](security/ctem-private-dashboard.md) · [D-Track](runbooks/ctem-dependency-track-acceptance.md) · [Crypto/PQC](security/homelab-crypto-agility-audit.md) |
| **4** | **H10 — Garde des profils TrueNAS** | Inventorier crons, VM, auto-restarts, datasets et services critiques ; budgets et TP-06/07, tests de reprise après reboot et non-réactivation ; `DECEPTION` reste bloqué. | [Profils](runbooks/truenas-operational-profiles.md) · [Budget](runbooks/workstation-offload-budget.md) |
| **5** | **H04 — Isolation / Deception Lab** | Après les barrières H10, vérifier HP-01–12, refus LAN/WAN, accès aux datasets/secrets et rollback sur simulation bénigne ; aucune activation ni échantillon réel. | [Deception Lab](security/deception-lab.md) |
| **6** | **H19 — Recette finale HAOS** | Terminer onboarding, sauvegardes neuves restaurables et reboot de la VM déjà déployée ; conserver l'App legacy arrêtée. | [HAOS](runbooks/homeassistant-os-fresh-install.md) |
| **7** | **H18 — Inventaire/IoT Home Assistant** | Flexom/Overkiz et Scanopy/NetBox/ntopng ; pilotes IP/radio, aucune mutation d'alarme ni achat non justifié. | [Étude](roadmap-homeassistant-integrations.md) · [Actifs V2](runbooks/catalog-v2-physical-inventory.md) |
| **Prérequis** | **H03/H09/H16** | Secrets, TLS verify-full et identité uniquement quand une gate active en dépend ; tester les refus. | [Secrets](secrets-runtime-initialization.md) |
| **Pilote factory autorisé en parallèle** | **H11 — SF-04/SF-05** | Préparer [OpenHands Community privé sur Talos](../kubernetes/openhands/README.md) et workers isolés Workstation ; activation NOT_RUN jusqu’à recette. Garder H17/H05 et la séquence de sécurité inchangés. | [Portefeuille](roadmap-portfolio.md) |
| **Maintenance/différé** | **H21/H08/H07/H15 et IPv6** | Ne pas bloquer les corrections de sécurité urgentes ou les preuves RSS nécessaires à H05 ; pas de déploiement du média/VPN ni d'IPv6 avant nouvelle décision. | [Portefeuille](roadmap-portfolio.md) |

**La gate suivante n'est ouverte qu'après réception documentée de la précédente.** Un `CONTRACT_PASS` offline, une CI verte et un merge sont des preuves techniques, jamais une acceptation runtime. Les tests de sûreté urgents sont autorisés hors séquence sans modifier ces priorités.

## Acquis à ne pas rejouer sans régression démontrée

- **H01/H02 (21/11)** : CSI NFS RWX multi-workers, reclaim, Cilium/Falco, neuf sauvegardes PostgreSQL et trois restaurations isolées sur le périmètre historique. Les rotations et l'extension des contrôles restent dans H03/H09/H16.
- **H03** : Vaultwarden et les secrets matérialisés fin novembre, mais toutes les applications consommatrices et la rotation ne sont pas réceptionnées.
- **H08/H13** : Nexus APT/npm/PyPI déployé le 27/11 ; Dependency-Track 5.2.0 et premier SBOM de test observés fin novembre. La disponibilité d'un outil ne prouve ni import complet ni restauration.
- **H13/H17** : les PR [#480](https://github.com/AlbanAndrieu/nabla-compose/pull/480), [#481](https://github.com/AlbanAndrieu/nabla-compose/pull/481), [#482](https://github.com/AlbanAndrieu/nabla-compose/pull/482), [#485](https://github.com/AlbanAndrieu/nabla-compose/pull/485) et [#491](https://github.com/AlbanAndrieu/nabla-compose/pull/491) sont **fusionnées** ; leurs contrats hors ligne ne remplacent pas une réception runtime.
- **Réseau** : pfSense retiré depuis le 18/11 au profit de Freebox/R7000 ; les procédures pfSense sont historiques. Gatus direct Pi-hole #493 est fusionné mais pas encore recetté sur le NAS.
- **Support site** : backend reçu le 27/11, qualité des citations et test du widget en navigateur toujours non réceptionnés. Les limites des réponses RAG ne doivent pas être marquées `ACCEPTED`.

## Autorisation opérateur — upgrade Big Bang (5 décembre 2026)

**Décision validée :** préparer un upgrade rapide et massif des applications TrueNAS et outils de développement, **coupure de service acceptée**, sans ajouter de déploiement implicite ni promouvoir les gates H17/H05/H13. Les sauvegardes et snapshots restaurables, la conservation des identités/TLS/Cloudflare Access, l'inventaire des versions/digests et le rollback font partie de l'autorisation et restent obligatoires. **Langfuse reste exclu** ; Home Assistant/HAOS restent les derniers chantiers. [Runbook d'opération Big Bang](runbooks/big-bang-upgrades-2026-12-05.md).

## Convergence des services et optimisations ressources — CODED / NOT_RUN

**P0 (PR #527, code préparé) :** Open WebUI `DATABASE_URL` vers la base PostgreSQL partagée `openwebui`, extension serveur pgvector `vector` obligatoire et sauvegarde `pgbackup` ; n8n `DB_TYPE=postgresdb`, clé de chiffrement conservée, volume ZFS `/mnt/cpool/n8n`, HTTPS côté Traefik mais HTTP sur l'origin 5678 ; Alertmanager → **Apprise** via le réseau privé, sans secret Slack sur l'instance Alertmanager. Les matériels/migrations de bases doivent rester `NOT_RUN` tant que le secret, le certificat, les ACL et le snapshot restaurable n'ont pas été vérifiés. [Runbooks](runbooks/openwebui-pgvector-convergence-2026-12-05.md) · [n8n](runbooks/n8n-postgres-traefik-convergence-2026-12-05.md) · [Apprise](runbooks/apprise-alertmanager-convergence-2026-12-05.md).

**P1 observabilité (préparée) :** remplacement fonctionnel Scrutiny/InfluxDB par un export `smartctl --scan-open` sur TrueNAS → `node_exporter` existant → Prometheus/Mimir/Grafana, avec alertes SMART et fraîcheur ; le cron et l'activation n'ont pas été exécutés. **Arrêter Scrutiny et InfluxDB uniquement après métriques/alertes acceptées et contrôle qu'aucun autre service ne consomme InfluxDB** ; suppression de l'historique SMART autorisée, suppression des datasets non automatique. [SMART et sortie d'InfluxDB](runbooks/smart-prometheus-retire-scrutiny-influxdb-2026-12-05.md).

**P1 sécurité / RAM (pilote à tester) :** Wazuh 4.14.11 ne partage pas directement son indexer avec OpenRAG/Generic OpenSearch 2.x/3.x, car Filebeat + Wazuh Dashboard consomment une distribution/version/index/security plugin spécifique. **Option retenue à étudier** : Wazuh Manager seul pour collecte/détection, livraison `alerts.json` vers Alloy → Loki et visualisation dans Grafana, puis arrêt de l'indexer et du dashboard Wazuh (économie potentielle de 2 Gio de limite indexer + 384 Mio dashboard ; pas une mesure de RAM live). Contrôle de parité alerts, règles, alertes et enrollment ; ne pas retirer ces composants tant que la recette n'est pas faite. Le cluster générique `opensearch-security` est déjà opt-in et normalement arrêté. [Décision Wazuh](runbooks/wazuh-opensearch-resource-convergence-2026-12-05.md).

**P1 en attente :** durcir Alloy/Loki/OTLP ingress non authentifiés (CIDR/ACL/quotas), retirer les labels de l'ancien pfSense conjointement avec les acquisitions CrowdSec, et unifier `service.name` / `entityRef` / preuves Backstage V2, Gatus, FastAPI Cloud et Prometheus ; réduire les notifications et sondes redondantes sans effacer leur vantage distincte. [Audit](runbooks/big-bang-convergence-2026-12-05.md).

**P2 en attente :** intégrations inventaire physique Scanopy → NetBox (DCIM/IPAM) → Backstage V2, ntopng/HAOS ; CTEM SBOM → Dependency-Track → DefectDojo et alertes Wazuh/CrowdSec avec enrichissement sans nouveaux stocks ; OpenSearch `OPENRAG_VERSION:-latest` et version Dashboards à rendre compatibles, digests réels Scanopy 0.20.2 à résoudre, outils `mise.lock` sur Workstation. **Langfuse reste exclu des upgrades**, mais il faut tester son Redis/BullMQ après une mise à niveau Redis partagée. Aucune nouvelle exposition WAN.

## Maintenance et réconciliation

1. Un changement de statut, d'owner, de preuve ou de blocage se fait **une seule fois** dans la ligne Hxx du [portefeuille](roadmap-portfolio.md) ; ce plan n'est modifié qu'en cas de changement d'ordre/de gate.
2. Toutes les PR doivent distinguer SHA testé, résultat GitHub Actions et preuve runtime ; si l'opérateur ou le LAN est indisponible, laisser `NOT_VERIFIED`.
3. Déplacer les comptes rendus clôturés vers `archive/` et les incidents vers `incidents/` après vérification des liens ; conserver runbooks de restauration et décisions d'architecture.
4. Le worklist **actuel** est produit hors réseau avec `python3 scripts/quality/check-roadmap-portfolio.py --worklist`. L'ordre du 14/11 figure uniquement comme historique, pas comme nouveau backlog.

La quality gate canonique reste `mise run agent-pre-push` ; Dagger est un POC expérimental, jamais une preuve d'acceptation. Le contexte antérieur est conservé dans [l'archive technique du 24/10](archive/roadmap-through-2026-10-24.md). Voir [gouvernance documentaire](README.md) et [instructions agents](../AGENTS.md).
