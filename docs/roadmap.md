# Services Homelab — plan actif (4 décembre 2026)

> **Backlog canonique :** [portefeuille H01–H21](roadmap-portfolio.md). Ce plan ne duplique pas les 21 fiches : il affiche uniquement les prochaines **preuves de réception** et leurs dépendances. Les procédures relèvent des [runbooks](runbooks/README.md), les constats datés des [journaux d'exécution](runbooks/2026-12-04-roadmap-loop-state.md) et les incidents de `docs/incidents/`. Aucun état de production n'est déduit d'un merge GitHub.

> **Arbitrage à valider :** [revue de priorités du 5 décembre](roadmap-priorities-review-2026-12-05.md). Proposition indépendante : l'ordre actuellement approuvé H17 → H13 → H05, H18 en parallèle, reste inchangé.

## Règles d'acceptation

`CODED` = code versionné ; `TESTED` = tests associés à un SHA ; `DEPLOYED` = installation prouvée ; `ACCEPTED` = recette runtime indépendante, datée et réussie. `PARTIAL` et `NOT_VERIFIED` ne sont pas des succès. `DENIED`, `NOT_RUN`, `STALE` et `UNVERIFIED` ne prouvent jamais `DOWN`. Conserver les preuves privées, hors GitHub public, avec provenance, horodatage et rollback.

## Priorités exécutables — au 4 décembre

| Ordre | Chantier | Prochaine action et gate | Référence |
| --- | --- | --- | --- |
| **1 · P0** | **H17 — Catalogue Backstage V2** | Recevoir 4 instantanés privés sur les **SHAs réellement déployés** Compose/Sample/Site/OWNER ; faire passer `check-h17-runtime-receipts.py`, comparer `catalogRevision` et `entityRef`, contrôler l'App unique `sentry-edge`, les refus anonymes et le rollback avant tout retrait V1 | [Recette H17](runbooks/h17-catalog-runtime-acceptance.md) |
| **2 · P0** | **H13 — CTEM, Dependency-Track, DefectDojo et crypto** | Accepter un SBOM CycloneDX, confirmer Test/Findings et déduplication via DefectDojo, relier les reçus privés au catalogue ; un pilote SSH/TLS/PQC par cible **autorisée**. Ne pas convertir des marqueurs source en vulnérabilités | [CTEM](security/ctem-private-dashboard.md) · [D-Track](runbooks/ctem-dependency-track-acceptance.md) · [Crypto/PQC](security/homelab-crypto-agility-audit.md) |
| **3 · P0** | **H05 — Observabilité et DNS Gatus** | Après [#493](https://github.com/AlbanAndrieu/nabla-compose/pull/493), actualiser les preuves datées du 04/12 (Gatus via Pi-hole confirmé, isolation DNS public non reçue) ; vérifier Traefik, fraîcheur Gatus/Prometheus et corrélation `app.query` / Sample, arrêts opérateur inclus | [DNS/ingress](dns-ingress-ownership.md) · [Triage](runbooks/homelab-runtime-acceptance.md) |
| **Parallèle · P1** | **H18 — EnOcean/Somfy** | HAOS neuf (H19), Flexom/Overkiz lecture seule avant achat ; inventaire de tous actifs physiques/IoT dont workstation/NAS/Freebox/R7000/switches/Hue/Roborock/balance/TV ; HAOS + Scanopy + ntopng → NetBox/V2 ; pilote IP + radio sans doublon ni mutation d'alarme ; 4 Resource attestées intégrées au V2, corrélation des reçus Docker TESTED, NetBox/API live NOT_RUN | [Étude](roadmap-homeassistant-integrations.md) · [Actifs physiques/V2](runbooks/catalog-v2-physical-inventory.md) |
| **Stabilisation** | **H10/H11/H21 — NAS, workstation, nuit** | Recetter la persistance post-reboot de l'arrêt Ollama TrueNAS observé le 04/12 et la charge GPU après [#487](https://github.com/AlbanAndrieu/nabla-compose/pull/487), une nuit de publication RSS après [#488](https://github.com/AlbanAndrieu/nabla-compose/pull/488), les démarrages espacés [#492](https://github.com/AlbanAndrieu/nabla-compose/pull/492) ; préparer Devbox VM isolée, sans double cron ; profils TP-01–TP-07 : inventaire exhaustif et garde avant transition | [Déport workstation](runbooks/workstation-offload-budget.md) · [Profils](runbooks/truenas-operational-profiles.md) |
| **Conditionnel** | **H03/H04/H09/H16** | Secrets strictement nécessaires, TLS verify-full, WAN/Access refusé et Keycloak pré-optimisé [#494](https://github.com/AlbanAndrieu/nabla-compose/pull/494) : ne pas confondre image fusionnée et cluster récupéré ; DECEPTION bloqué jusqu'aux preuves TP-06/07 et HP-02/10 | [Secrets](secrets-runtime-initialization.md) · [Ingress](dns-ingress-ownership.md) · [Deception Lab](security/deception-lab.md) |
| **Différé** | **H08 et autres reliquats** | Nexus/Joplin et autres Apps selon nouvel arbitrage ; H07 pfSense et H15 média/VPN suspendus | [Portefeuille](roadmap-portfolio.md) |
| **Dernier** | **IPv6 Freebox/R7000** | RA/NDP, délégation IPv6, pare-feu, tests négatifs WAN et rollback **après** clôture des gates principales | [Décisions réseau](dns-ingress-ownership.md) |

## Acquis à ne pas rejouer sans régression démontrée

- **H01/H02 (21/11)** : CSI NFS RWX multi-workers, reclaim, Cilium/Falco, neuf sauvegardes PostgreSQL et trois restaurations isolées sur le périmètre historique. Les rotations et l'extension des contrôles restent dans H03/H09/H16.
- **H03** : Vaultwarden et les secrets matérialisés fin novembre, mais toutes les applications consommatrices et la rotation ne sont pas réceptionnées.
- **H08/H13** : Nexus APT/npm/PyPI déployé le 27/11 ; Dependency-Track 5.2.0 et premier SBOM de test observés fin novembre. La disponibilité d'un outil ne prouve ni import complet ni restauration.
- **H13/H17** : les PR [#480](https://github.com/AlbanAndrieu/nabla-compose/pull/480), [#481](https://github.com/AlbanAndrieu/nabla-compose/pull/481), [#482](https://github.com/AlbanAndrieu/nabla-compose/pull/482), [#485](https://github.com/AlbanAndrieu/nabla-compose/pull/485) et [#491](https://github.com/AlbanAndrieu/nabla-compose/pull/491) sont **fusionnées** ; leurs contrats hors ligne ne remplacent pas une réception runtime.
- **Réseau** : pfSense retiré depuis le 18/11 au profit de Freebox/R7000 ; les procédures pfSense sont historiques. Gatus direct Pi-hole #493 est fusionné mais pas encore recetté sur le NAS.
- **Support site** : backend reçu le 27/11, qualité des citations et test du widget en navigateur toujours non réceptionnés. Les limites des réponses RAG ne doivent pas être marquées `ACCEPTED`.

## Maintenance et réconciliation

1. Un changement de statut, d'owner, de preuve ou de blocage se fait **une seule fois** dans la ligne Hxx du [portefeuille](roadmap-portfolio.md) ; ce plan n'est modifié qu'en cas de changement d'ordre/de gate.
2. Toutes les PR doivent distinguer SHA testé, résultat GitHub Actions et preuve runtime ; si l'opérateur ou le LAN est indisponible, laisser `NOT_VERIFIED`.
3. Déplacer les comptes rendus clôturés vers `archive/` et les incidents vers `incidents/` après vérification des liens ; conserver runbooks de restauration et décisions d'architecture.
4. Le worklist **actuel** est produit hors réseau avec `python3 scripts/quality/check-roadmap-portfolio.py --worklist`. L'ordre du 14/11 figure uniquement comme historique, pas comme nouveau backlog.

La quality gate canonique reste `mise run agent-pre-push` ; Dagger est un POC expérimental, jamais une preuve d'acceptation. Le contexte antérieur est conservé dans [l'archive technique du 24/10](archive/roadmap-through-2026-10-24.md). Voir [gouvernance documentaire](README.md) et [instructions agents](../AGENTS.md).
