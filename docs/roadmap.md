# Services Homelab — plan actif (16 décembre 2026)

> **Backlog canonique :** [portefeuille H01–H21](roadmap-portfolio.md). Ce plan ne duplique pas les 21 fiches : il affiche uniquement les prochaines **preuves de réception** et leurs dépendances. Les procédures relèvent des [runbooks](runbooks/README.md), les constats datés des [journaux d'exécution](runbooks/2026-12-04-roadmap-loop-state.md) et les incidents de `docs/incidents/`. Aucun état de production n'est déduit d'un merge GitHub.

> **Décision opérateur validée le 13 décembre :** [portefeuille et ordre approuvé](roadmap-portfolio.md) ; [historique du 5 décembre](roadmap-priorities-review-2026-12-05.md) — H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18. Les recettes Home Assistant sont les derniers chantiers actifs. IPv6 et média/VPN demeurent différés hors séquence.

> **File de réception Workstation :** [index des recettes](roadmap-recettage.md), dont [H19 — HAOS](recettes/h19-haos-final.md). Un test hors ligne ne clôture pas une réception.

## Règles d'acceptation

`CODED` = code versionné ; `TESTED` = tests associés à un SHA ; `DEPLOYED` = installation prouvée ; `ACCEPTED` = recette runtime indépendante, datée et réussie. `PARTIAL` et `NOT_VERIFIED` ne sont pas des succès. `DENIED`, `NOT_RUN`, `STALE` et `UNVERIFIED` ne prouvent jamais `DOWN`. Conserver les preuves privées, hors GitHub public, avec provenance, horodatage et rollback.

## Priorités exécutables — décision du 13 décembre

**24/12 :** [réconciliation du portefeuille](roadmap-portfolio.md#réconciliation-inter-dépôts--24-décembre-2026). Restaurer en préalable les portes master rouges (Compose smoke p95 et Bababou Node 24), sans changer l'ordre opérateur H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18.

| Ordre | Chantier | Prochaine action et gate | Référence |
| --- | --- | --- | --- |
| **1** | **H17 — Fermer les grandes recettes V2** | Retrait V1 livré, catalogue V2 **accepté le 23/12** (parité des révisions/ACL dans la roadmap FastAPI). Ne pas rejouer la migration ; compléter uniquement SHA/digests, versions Cloud OWNER, `/sickz` et rollback sur capture fraîche avec le même `catalogRevision` et les mêmes `entityRef`. | [Recette H17](runbooks/h17-catalog-runtime-acceptance.md) |
| **2** | **H05 — Fiabiliser les observations** | Préflight FastAPI 109/109 accepté le 18/12 ; reprendre uniquement les résidus : retour SSH, cible OpenSearch Security (#764), nouvelles sources Gatus (#781/FastAPI #658), lots relayés vides/partiels, fraîcheur et révision. Contrôler H21 sans mutation. | [Triage](runbooks/homelab-runtime-acceptance.md) · [DNS](dns-ingress-ownership.md) |
| **3** | **H13 — Terminer CTEM** | CycloneDX → Dependency-Track → DefectDojo (import + réimport), findings qualifiés et jointure V2 ; pilote SSH/TLS/PQC autorisé, reçu d'import devbox #633 et Nuclei natif Vercel Bababou #330 ; aucun scan non approuvé ni règle bypass custom appliquée sans recette. | [CTEM](security/ctem-private-dashboard.md) · [D-Track](runbooks/ctem-dependency-track-acceptance.md) · [Crypto/PQC et durcissement prioritaire](security/homelab-crypto-agility-audit.md) · [ADR 0006](adr/0006-crypto-agility.md) |
| **4** | **H10 — Garde des profils TrueNAS** | Inventorier crons, VM, auto-restarts, datasets et services critiques ; budgets et TP-06/07, tests de reprise après reboot et non-réactivation ; `DECEPTION` reste bloqué. | [Profils](runbooks/truenas-operational-profiles.md) · [Budget](runbooks/workstation-offload-budget.md)  · [complete-deception-profile](../openspec/changes/complete-deception-profile/tasks.md) |
| **5** | **H16 — ESO et identité** | Après H10 et diagnostic etcd, recetter la chaîne ESO/Keycloak déjà déployée (redémarrage Ready le 22/12), RBAC/TLS, rotation, refus, restauration et SSO OWNER/MCP. Pas de Vault/OpenBao, pas de nouveau coffre ni de `bw serve` exposé. | [Architecture](architecture/common-goals-oss.md) |
| **6** | **H04 — Isolation / Deception Lab** | Après les barrières H10, vérifier HP-01–12, refus LAN/WAN, accès aux datasets/secrets et rollback sur simulation bénigne ; aucune activation ni échantillon réel. | [Deception Lab](security/deception-lab.md)  · [complete-deception-components](../openspec/changes/complete-deception-components/tasks.md) · [add-ai-security-lab](../openspec/changes/add-ai-security-lab/tasks.md) |
| **7** | **H19 — Recette finale HAOS** | Onboarding terminé le 19/12 ; recetter proxy, sauvegardes neuves restaurables et reboot de la VM déjà déployée ; conserver l'App legacy arrêtée. | [HAOS](runbooks/homeassistant-os-fresh-install.md) |
| **8** | **H18 — Inventaire/IoT Home Assistant** | Reprendre check R7000 (401 avant correction, conflit TrueNAS), sources NetBox/Scanopy/ntopng, puis Flexom/Overkiz et pilotes IP/radio. Aucune mutation d'alarme ni achat non justifié. | [Étude](roadmap-homeassistant-integrations.md) · [Actifs V2](runbooks/catalog-v2-physical-inventory.md) |
| **Prérequis** | **H03/H09** | Secrets et TLS verify-full uniquement quand une gate active en dépend. H16 est désormais la cinquième porte ; aucune installation anticipée. | [Secrets](secrets-runtime-initialization.md) |
| **Pilote factory autorisé en parallèle** | **H11 — SF-04/SF-05** | OpenHands 1.51.0, deux workers dont `taloswkws`, accès privé et LLM via LiteLLM reçus le 11/12 sur périmètre pilote. Restent 13 scénarios, sauvegarde PV, PT-01 et diagnostic etcd/SLOG ; pas de passthrough GPU. Garder H17/H05 et la séquence de sécurité inchangés. | [Portefeuille](roadmap-portfolio.md) |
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

**P0 (PR #527, code préparé) :** n8n `DB_TYPE=postgresdb`, clé de chiffrement conservée et volume ZFS `/mnt/cpool/n8n` ; HTTPS terminé par Traefik, origine HTTP 5678. Alertmanager → **Apprise** via le réseau privé, sans secret Slack sur Alertmanager. **Open WebUI inchangé : ni upgrade, ni nouvelle base, ni pgvector dans cette PR.** Les migrations n8n restent `NOT_RUN` sans sauvegarde et vérification TLS/rollback. [n8n](runbooks/n8n-postgres-traefik-convergence-2026-12-05.md) · [Apprise](runbooks/apprise-alertmanager-convergence-2026-12-05.md).

**P1 observabilité :** **InfluxDB conservé**, car `ntopng` exploite son historique persistant. Scrutiny reste sur son backend actuel ; aucun switch forcé vers RRD, aucune suppression de dataset et aucune migration SMART dans cette PR. Les mises à niveau d'images restent soumises aux recettes de sauvegarde et de rollback. **NOT_RUN** sur TrueNAS.

**P1 sécurité / RAM (pilote à tester) :** réutiliser le forwarder **Logstash** existant (`wazuh-forwarder`, profil `forwarding`) pour lire `alerts.json` du Wazuh Manager 4.14 et répliquer dans `opensearch-security` 2.19.5, profil `security`, sans remplacement immédiat de Wazuh Indexer/Dashboard. Préparer un test `--check`, puis réception privée de la livraison d'alertes, des index/mappings, de la sécurité réseau et de la consommation mémoire réelle ; la configuration OpenSearch générique désactive encore son plugin de sécurité : **NO GO production** sans TLS/RBAC. [Runbook](runbooks/wazuh-opensearch-resource-convergence-2026-12-05.md).

**P1 en attente :** durcir Alloy/Loki/OTLP ingress non authentifiés (CIDR/ACL/quotas), retirer les labels de l'ancien pfSense conjointement avec les acquisitions CrowdSec, et unifier `service.name` / `entityRef` / preuves Backstage V2, Gatus, FastAPI Cloud et Prometheus ; réduire les notifications et sondes redondantes sans effacer leur vantage distincte. [Audit](runbooks/big-bang-convergence-2026-12-05.md).

**P2 en attente :** intégrations inventaire physique Scanopy → NetBox (DCIM/IPAM) → Backstage V2, ntopng/HAOS ; CTEM SBOM → Dependency-Track → DefectDojo et alertes Wazuh/CrowdSec avec enrichissement sans nouveaux stocks ; OpenSearch `OPENRAG_VERSION:-latest` et version Dashboards à rendre compatibles, digests réels Scanopy 0.20.2 à résoudre, outils `mise.lock` sur Workstation. **Langfuse reste exclu des upgrades**, mais il faut tester son Redis/BullMQ après une mise à niveau Redis partagée. Aucune nouvelle exposition WAN.

## Maintenance et réconciliation

1. Un changement de statut, d'owner, de preuve ou de blocage se fait **une seule fois** dans la ligne Hxx du [portefeuille](roadmap-portfolio.md) ; ce plan n'est modifié qu'en cas de changement d'ordre/de gate.
2. Toutes les PR doivent distinguer SHA testé, résultat GitHub Actions et preuve runtime ; si l'opérateur ou le LAN est indisponible, laisser `NOT_VERIFIED`.
3. Déplacer les comptes rendus clôturés vers `archive/` et les incidents vers `incidents/` après vérification des liens ; conserver runbooks de restauration et décisions d'architecture.
4. Le worklist **actuel** est produit hors réseau avec `python3 scripts/quality/check-roadmap-portfolio.py --worklist`. L'ordre du 14/11 figure uniquement comme historique, pas comme nouveau backlog.

La quality gate canonique reste `mise run agent-pre-push` ; Dagger est un POC expérimental, jamais une preuve d'acceptation. Le contexte antérieur est conservé dans [l'archive technique du 24/10](archive/roadmap-through-2026-10-24.md). Voir [gouvernance documentaire](README.md) et [instructions agents](../AGENTS.md).

## DAST agentique — décision du 20/12/2026

DAST-03/06 : [tâches OpenSpec](../openspec/changes/add-agentic-dast-infrastructure/tasks.md). Préparation documentaire, runtime NOT_RUN. Extension H13/AISEC, PentAGI conditionné à H10/H04; ordre global inchangé. Ne pas rejouer les acquis ni dupliquer les tâches existantes. Strix prioritaire, ZAP/Nuclei conservés. Référence transverse : [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/docs/agentic-dast-openspec/docs/roadmap-portfolio.md).
