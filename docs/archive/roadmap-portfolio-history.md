# Historique du portefeuille de roadmap

Entrées datées retirées de `docs/roadmap-portfolio.md` par `scripts/quality/archive-roadmap-history.py`, ajoutées sans réécriture.

## H03

### Archivé le 23/12/2026

** le 21/11, `bitwarden-api` revenu healthy après suppression des anciens overrides Pi-hole ; `talosconfig`/kubeconfig placés en pièces jointes privées.

## H04

### Archivé le 23/12/2026

**#436 fusionnée le 22/11 (CODED)** : Traefik/CrowdSec AppSec, honeypot `login` sans credentials, Gatus/Prometheus et correction du graphe pfSense retiré ; Hello HTTPS/SNI + réseau Docker observés depuis le LAN, **pas de preuve WAN**. CNAME `login`, Access bypass ciblé, SNI réel, client IP, 403, rate limit, tests négatifs DNS et `/realms/master` restent à réceptionner. **`hello.int`/`s3.int` publics retirés** ([#648](https://github.com/AlbanAndrieu/nabla-compose/pull/648), décision du 17/12 qui annule l'exception du 20/11) ;

**04/12 : Deception Lab PLANNED**, complément passif au Project Honey Pot (aucun switch imposé), isolation VM/egress deny-all, honeytokens synthétiques, proxy/DLP et capteurs réseau ; audit ArtexPot privé uniquement, aucun hack-back public. Sous-gates HP-01–HP-12 et preuves H05/H13/H17 dans [Deception Lab](security/deception-lab.md). Aucun changement de l'ordre global. Sécurité du profil DECEPTION : garde fail-closed, 10 contrats cron protégés dans le code sur 17 déclarés et audit de capture expurgée TESTED offline (PARTIAL), activation toujours BLOCKED ; dépend de TP-06/TP-07 ([profils TrueNAS](runbooks/truenas-operational-profiles.md)) ; simulations bénignes uniquement sur NAS, aucune exécution malware réelle ni exposition nouvelle.

**05/12 refus Keycloak (WAN via Cloudflare, `cf-ray` CDG) TESTED :** `/realms/nabla` 200 (issuer exact), `/realms/master/*`, `/admin/` et `/` 403 ; route appliquée par OpenTofu depuis master `f79d0c00`. **G4 après #512 :** retrait App TrueNAS OpenHands (Talos H11 préservé), Dockhand observateur via filtre GET/HEAD devant proxy partagé ; audits des frontières et garde du déploiement proxy CODED. [Recette privée G4/G5](runbooks/deception-boundary-review.md), NOT_RUN runtime, DECEPTION toujours BLOCKED.

**15/12 (#631) :** le CNAME `github.albandrieu.com` (cible Pages sans site) est déjà supprimé par API le 14/12 à la demande du propriétaire ; son id quitte les imports de la phase adopt et le nom reste dans `retired_hostnames` (CODED, `tofu apply` NOT_RUN) .

** : CNAME gitlab supprimé par API le 15/12, zéro enregistrement et CNAME vide observés ; id retiré des imports adopt, nom maintenu dans retired_hostnames. Aucun CNAME github/gitlab à réadopter ; plans adopt/retire et nouveau scan NOT_RUN. **#642 fusionnée** : dédoublonnage des candidats ingress et exclusion squid/opensearch (6 tests rapportés) ; nouveau relevé NAS NOT_RUN.

## H05

### Archivé le 23/12/2026

**Observations opérateur 04/12

**Revue 05/12 :** [FastAPI #500](https://github.com/AlbanAndrieu/fastapi-sample/pull/500), correction des rapprochements Cloud/TrueNAS ambigus, est fusionnée ; [FastAPI #532](https://github.com/AlbanAndrieu/fastapi-sample/pull/532) fusionnée également (relais des services inactifs). Recette sur SHAs déployés NOT_RUN. Ne pas traiter des doublons ou écarts de catalogue comme un service réellement DOWN. **Big Bang H05 en préparation** : Gatus 5.38.0, Prometheus 3.16.0, Loki 3.7.11, Pi-hole 2026.11.0, Uptime Kuma 2.5.13-rootless ; vérification après redémarrage obligatoire, zéro inférence de santé depuis CI. **Convergence H05** : transport Alertmanager→Apprise via réseau privé CODED ; recette de notification reçue et déduplication inter-sources NOT_RUN. InfluxDB et Scrutiny conservés en l'état ; aucun nouveau cron SMART. Éviter les notifications directes redondantes Gatus/Kuma/Sentry.

**12/12 — chemin de notification unique CODED/TESTED** : inventaire `config/monitoring/notification-senders.yml` et contrat hors ligne (Alertmanager→Apprise seul chemin d'alerte, émetteurs directs déclarés, ntopng en exception) ; recette de dédoublonnage au runtime NOT_RUN — [Buts communs et OSS](architecture/common-goals-oss.md)

**13/12 :** valider le contrat de drift catalogue/version LTS/Renovate sur les réponses réellement servies, sans confondre absence de preuve avec DOWN.

**13/12 ntopng → Apprise :** endpoint syslog `nabla-syslog` (RFC 5424 → Alloy :1514) et recipient créés par `scripts/ntopng/control.sh apply` (DEPLOYED) ; chaîne Alloy → Loki prouvée par un message `app=ntopng` ; règle Loki `NtopngAlert` → Alertmanager → Apprise CODED/TESTED, chargée après fusion ; l'endpoint Slack direct `nabla-slack` n'est retiré qu'une fois la règle servie par le ruler ; émission par ntopng lui-même NOT_VERIFIED (action test ntopng en erreur `dkjson`).

**14/12 (#627) :** relais des états inactifs vers FastAPI Cloud activé (`TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE=true`, littéral Compose revu, retour arrière `false`) avec test de contrat hors ligne : CODED/TESTED ; Cloud annoncé en 1.70.3 par le message de commit, version servie et rapprochement `DENIED/STALE/NOT_RUN` ≠ `DOWN` NOT_RUN.

## H08

### Archivé le 23/12/2026

**Non urgent par arbitrage du 22/11.** Nexus 3.92.3 : dépôts APT, npm et PyPI **DEPLOYED

** le 27/11 (`terraform/nexus`, compte `nabla-opentofu`, dérive lecture seule enrôlée le 28/11, #454 fige `enabled_formats`) ; restent Joplin et les autres Apps. NetBox était `RUNNING` le 21/11. **Dependency-Track sort de ce lot** et appartient désormais au suivi sécurité H13, sans changer son identité technique — [Apps](runbooks/2026-11-06-catalog-apps-to-compose.md)

**Autorisation Big Bang 05/12/2026** : mise à jour massive des Apps/outils autorisée avec coupure, snapshots/backup/rollback et contrôles négatifs obligatoires ; Langfuse explicitement exclu ; [runbook](runbooks/big-bang-upgrades-2026-12-05.md). Scanopy 0.20.2 bloqué pour nouveaux digests daemon/server ; outils mise/Node soumis au lock régénéré sur workstation.

**Revue de convergence 05/12** : [Audit Big Bang et réutilisation](runbooks/big-bang-convergence-2026-12-05.md) ; mutualiser PostgreSQL/Redis/Alloy-Grafana, garder Sentry ClickHouse et Wazuh indexer dédiés. Deux blocages n8n (DB/volume non prouvés et HTTPS origin contradictoire), OpenSearch/Dashboards flottant, labels pfSense hérités ; migrations destructives interdites. Pas de suppression de service sur hypothèse.

## H10

### Archivé le 23/12/2026

**arrêt réel observé 04/12 ~20:19Z depuis TrueNAS** (STOPPED, 226 Mio libérés selon journal opérateur) ; persistance post-reboot et capacité GPU/RAM NOT_VERIFIED. [#489](https://github.com/AlbanAndrieu/nabla-compose/pull/489) : worker Talos libvirt workstation initialement disabled ; déployé le 07/12 (H11). Optimisation des plafonds mémoire et des démarrages nocturnes [#492](https://github.com/AlbanAndrieu/nabla-compose/pull/492) à mesurer ; Devbox OpenClaw ensuite dans une VM isolée, pas de déport implicite de Docling/Immich ML/LanguageTool — [Budget/rollback](runbooks/workstation-offload-budget.md), [Reboot](homelab-reboot-runbook.md)

**04/12 : profils opérationnels TrueNAS PARTIAL** : catalogue V2 et preview combinable CODED (#495), graphe IA et smart-home corrigé (#501), garde TP-03 étendue aux chemins Sample, App Ops, FreshRSS, rollout, RSS/sauvegardes et night-window/ClamAV/prune/DefectDojo ; 05/12 : audits cron/VM autostart/Docker restart privés, delta observation/cible v1, garde étendue à 8 CLI Python et DTO FastAPI TESTED offline (PR #503 + branche FastAPI dédiée). Relais read-only documenté ; MEDIA bloqué par états déclarés, DECEPTION toujours BLOCKED. Inventaire runtime exhaustif, budgets, diff/rollback et barrières d'isolation restent ouverts ; profils CORE, DEVSECOPS, PRIVATE_AI, SMART_HOME_SECURITY, MEDIA, MAINTENANCE, ECO_NIGHT et DECEPTION exclusif. Sous-gates TP-01–TP-09 dans [Profils TrueNAS](runbooks/truenas-operational-profiles.md).

**Revue 05/12 :

** Relevé opérateur 05/12 : `app.query` confirme `ollama` STOPPED, workstation Ollama active et RTX 2060 avec un modèle chargé. Ce constat daté n'atteste pas encore l'arrêt persistant après reboot ni le budget RAM/GPU par profil.

**05/12 :** relevé connecté #512 : 65/103 Apps actives, RAM disponible limitée ; 6 profils résolvent en preview, MEDIA/DECEPTION refusés. Capture datée, pas de validation d’activation. Retrait OpenHands legacy et revue privée des frontières Docker/auto-restarts en code ; réception des acteurs, ressources et rollback toujours ouverte. Reçus et résidus DECEPTION/TP-01–07 : [complete-deception-profile](../openspec/changes/complete-deception-profile/tasks.md). Profil bloqué ; aucune modification d'ordre ni d'activation.

## H11

### Archivé le 23/12/2026

**11/12 — OpenHands 1.51.0 DEPLOYED et reçu** ([#567](https://github.com/AlbanAndrieu/nabla-compose/pull/567)) : `install-openhands.sh check` (PV/PVC/namespace inchangés, diff limité aux labels de version et à l'image) puis `apply` ; canvas `sha-2c5f235` et workers `agent-server` 1.67.0 sur `taloswk02`/`taloswkws` Ready, 0 redémarrage, `/alive` `/ready` `/health` 200, `openhands.int` 401 sans basic auth. Egress : LiteLLM 200 depuis les trois pods, internet refusé. Bout en bout : `bonsai` 200 en 0,5 s depuis `taloswkws` avec la clé `nabla/prod/openhands`.

**07/12 — pilote OpenHands DEPLOYED** (owner : « installer sur le k8s Talos et connecter les workers ») : `taloswk01`/`taloswk02` démarrés et Ready, zvol 20 Gio → volume Talos `openhands` → PV local Retain, canvas `openhands-0` et worker `agent-server-taloswk02` Ready, `/alive`/`/ready` 200, deny-all vérifié (internet, LiteLLM, DNS bloqués), clés générées sans affichage, Checkov 90/0 ; [installation](../kubernetes/openhands/README.md). ACCEPTED NOT_RUN (LLM, 13 scénarios, PT-01).

**10/12 — relevé Workstation** : 4 nœuds Ready, `openhands-0` + 2 `agent-server` (1.66.0) `/alive`/`/ready` 200, `openhands.int.albandrieu.com` 401 (basic auth) ; GPU : aucun worker n'expose `nvidia.com/gpu`, conforme au [préflight W16](https://github.com/AlbanAndrieu/ansible-workstation/blob/master/docs/factory-worker-preflight.md) (RTX 2060 unique, boot VGA, groupe IOMMU partagé → pas de passthrough) ; chemin GPU = pod → LiteLLM `172.17.0.24:4000` (seul egress autorisé, liveliness 200) → Ollama Workstation, complétion `bonsai` 200 en 0,5 s, modèle en VRAM. Accès direct pod → `172.17.0.57:11434` refusé par deny-all (attendu). **Dette Talos** : etcd `taloscp01` « apply request took too long » 30–60/h (p50 184 ms, max 1,6 s) et perte d'élection cilium-operator/controller-manager (335 redémarrages en 73 j, dernier 10/12 05:16 UTC) : vérifier le SLOG `cpool` du 11/11 côté TrueNAS (NOT_RUN, session SSH propriétaire).

**07/12 (#548)** : worker Workstation `taloswkws` (nocloud + macvtap) Ready avec `agent-server-taloswkws`, clé LiteLLM `openhands`, accès `openhands.int` ACCEPTED (basic auth Traefik). **R7000 :** réservations Talos déclarées effectuées par le propriétaire ; contrôle authentifié UNVERIFIED (HTTP 401 rapporté), transport Basic/Digest corrigé en #581 sans nouvelle recette. Voir H18 et [runbook](runbooks/talos-workstation-worker-node.md). [#437](https://github.com/AlbanAndrieu/nabla-compose/pull/437) fusionnée : sous-module OpenClaw épinglé, automation/skills de Devbox préparés ; **pas de recette d'exécution Devbox 01–05**, ni des permissions GitHub App, egress Squid ou coûts LLM. Réconciliation du 05/12 : [#503](https://github.com/AlbanAndrieu/nabla-compose/pull/503) (garde de profils opérationnels) et [#507](https://github.com/AlbanAndrieu/nabla-compose/pull/507) (acceptation pass-1 RSS/catalogue) sont `CODED` mais restent `NOT_VERIFIED` côté runtime. Suite validée le 05/12 : OpenHands Community privé mono-utilisateur sur Talos, Gateway conservé sur TrueNAS, workers CPU isolés et extension Workstation (sans socket Docker/HOME hôte), futur GPU Talos après recette ; un seul ordonnanceur, tests de refus, pas de fusion automatique. Auditer les scripts résiduels selon [ownership](runbooks/operator-script-ownership-inventory.md)

**Revue 05/12 :** [Compose #516](https://github.com/AlbanAndrieu/nabla-compose/pull/516) fusionnée avec Pre-commit et CodeQL verts sur son SHA : triage d'agent déterministe et consignes réduites CODED/TESTED Git ; publication du job réel OpenClaw et comparaison GPT-4.1/Codex/Claude en conditions identiques NOT_RUN. **PT-01 (migration planifiée, NOT_RUN)** : intégrer pass-triage ([moteur principal](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/scripts/coder/devbox-pass-triage.py) ; [contrat d'extensions et déploiement](https://github.com/AlbanAndrieu/nabla-openclaw/pull/57)) ; convertir `scripts/agent-pass-triage.py` en extension de faits propre à Compose (H17/catalogue, contraintes infrastructure et gates offline/pré-push). Parité sur fixtures avant wrapper/retrait, `just offline` / `mise run agent-pre-push` au SHA exact ; aucune activation de services ou modification de priorité. **SF-04/SF-05 — historique de préparation (avant déploiement du 07/12)** : [décision factory SF-04/SF-05](https://github.com/AlbanAndrieu/nabla-openclaw/pull/58) ; [candidat Helm](../kubernetes/openhands/README.md), chart épinglé, PVC bloc/local RWO, namespace privé.

**05/12 — rendu Helm et digest OCI vérifiés** : tag release 1.49.0 absent du registre au relevé, build exact par commit et labels OCI vérifiés amd64/arm64 ; signature/runtime NOT_RUN. Générateur hors ligne du lot, option PV local Retain (20 Gio, montage dédié à confirmer), tests de refus ; stockages réels, PSA/CNI, fédération des workers et séparation des droits avant 13 scénarios toujours NOT_RUN. H17 : source catalogue déclarée privée planifiée, H05 : état uniquement observé. W16/W12 : GPU, isolation et ressources côté Workstation. Big bang = arrêt des 8 jobs/écrivains avant bascule, rollback sans coexistence. En parallèle de la séquence approuvée, sans modifier les autres priorités. **CI #529** : deux constats Checkov sur la fixture OpenHands non déployable (rootfs writable + NetworkPolicy séparée) ; exclusion ultra-ciblée dans MegaLinter et test de portée préparés en #527, gate courant NOT_RUN. Dette de sécurité : expérimenter rootfs read-only avec montages dédiés avant usage sensible ; [runbook Checkov](runbooks/openhands-checkov-ci-529-2026-12-05.md).

## H12

### Archivé le 23/12/2026

**26–27/11, chatbot de support du site (option Open WebUI retenue par le propriétaire)** : le site appelle le modèle `site-support` d'Open WebUI (base `support-site`, compte et groupe dédiés, `scripts/openwebui/reconcile-site-support.py`) avec un jeton de service Cloudflare Access (politique `site-support-service-auth`, `terraform/cloudflare`), sans nouvelle exposition ; repli formulaire et escalade Slack vers OpenClaw. 27/11 : objets Open WebUI DEPLOYED (v0.11 : `access_grants`, réglage `ENABLE_API_KEYS` activé, l'ancien env `ENABLE_API_KEY` était ignoré), jeton Access, widget Turnstile et clé dans Vaultwarden `nabla/prod/site-support` puis dans l'env Vercel (production ; preview sans Turnstile). Backend ACCEPTED le 27/11 : l'appel du site, rejoué avec le jeton Access et la clé, répond HTTP 200 avec une source de la base (v0.11 exige aussi la lecture du modèle de base et `function_calling: legacy` pour injecter la base dans un appel API) ; #339 fusionnée le 27/11, page en production ; widget NOT_VERIFIED : le checkpoint anti-bot Vercel répond 429 à tout client non navigateur, production comprise, donc contrôle par le propriétaire sur `/fr/support`. Réconciliation du 05/12 : [#506](https://github.com/AlbanAndrieu/nabla-compose/pull/506), [#508](https://github.com/AlbanAndrieu/nabla-compose/pull/508) et [#510](https://github.com/AlbanAndrieu/nabla-compose/pull/510) classées `CODED` (clés d'évaluation et garde-fous juge GPT-4.1, simplification du juge pre_call), sans nouvelle preuve runtime widget/citations — [étude](https://github.com/AlbanAndrieu/nabla-site-alban/blob/master/docs/support-chatbot-study.md), AlbanAndrieu/nabla-site-alban#339. OpenRAG/Docling/LiteLLM : accepter corpus privé, embeddings via workstation et clés applicatives LiteLLM ; éviter clé maître — [Runbook OpenRAG](runbooks/openrag-babou-ingestion-diagnostics.md)

**AISEC-02/03 (FastAPI #489)** : clés éphémères synthétiques séparées, politique budget/TPM/RPM proposée, même projet Langfuse pour traces/scores, provenance du modèle et contrôle négatif du quota à recetter ; aucune réactivation du logging privé. [Runbook](runbooks/workstation-offload-budget.md).

**05/12 ~23:35 LiteLLM [#520](https://github.com/AlbanAndrieu/nabla-compose/pull/520) DEPLOYED** (redémarré 23:14 sur le checkout TrueNAS `a5a7878f`) ; clé `openclaw-coder` ACCEPTED : budget 90 USD/7 j (dépense 10,28 USD), groupe `code`, `legal` et `uncensored` refusés (403), `coder-small` 200 ; coût des passes Claude ≈ 0,15 USD/passe, ≈ 31 USD/7 j sous le plafond de 50 USD ([#515](https://github.com/AlbanAndrieu/nabla-compose/pull/515) ACCEPTED). Clés openwebui, homarr-assistant et langfuse ([#533](https://github.com/AlbanAndrieu/nabla-compose/pull/533)), groupe `legal` d'Open WebUI et citations servies : NOT_VERIFIED.

## H13

### Archivé le 23/12/2026

** Dependency-Track 5.2.0 DEPLOYED (25/11), API 200/anonyme 401, Prometheus `up=1` et SBOM synthétique à trois composants reçu le 26/11 ; cela ne prouve pas l'acceptation d'une chaîne SBOM→findings. [#481](https://github.com/AlbanAndrieu/nabla-compose/pull/481) contrôle l'ACK DefectDojo par Test ID et Engagement ; [#485](https://github.com/AlbanAndrieu/nabla-compose/pull/485) inventorie la cryptographie et prépare ssh-audit/pqcscan/CBOMkit ; [#491](https://github.com/AlbanAndrieu/nabla-compose/pull/491) lie les reçus au SHA-256 Backstage V2 et exclut `CATALOG_DRIFT/ENTITY_UNBOUND`. **Tous trois fusionnés ; tests hors ligne réussis, scans réels et déduplication asynchrone NOT_VERIFIED.** Étapes : vérifier Dependency-Track et CycloneDX, Tests/Findings DefectDojo + réimport, pilote SSH/TLS segmenté autorisé, puis Amass/Cartography/Prowler selon périmètre (OASM différé après les profils TrueNAS H10, NO GO ressources du 11/12). Aucun scan réseau ou import auto depuis CI — [Recette](runbooks/ctem-dependency-track-acceptance.md), [CTEM privé](security/ctem-private-dashboard.md), [Crypto/PQC](security/homelab-crypto-agility-audit.md) **Big Bang H13 en préparation** : Sentry 26.11.0 + Snuba/Taskbroker/Relay couplés au ClickHouse dédié 26.8.36.3 (AVX2, SENTRY_TSDB=Snuba), Wazuh 4.14.11 ; aucun statut de réception élevé, sauvegardes DB/ingestion et smoke indépendants. **Wazuh POC Logstash/OpenSearch** : réplication `alerts.json` vers `opensearch-security` en laboratoire privé, profil non activé ; comparer événements et empreinte mémoire, ne pas retirer Wazuh Indexer/Dashboard avant GO/NO GO.

**Parité Bababou #307 (09/12)** : préflight HTTP fail-closed multi-cible avant Nuclei ; attribution ZAP privé par Replacer à 1 rps inchangé, HEAD/testssl déjà tagués et reçus privés pour scans non HTTP. Tests offline ajoutés ; scans réels, WAF/Traefik et L3 Workstation NOT_RUN — [recette](runbooks/external-security-posture.md).

**13/12 :** [#568](https://github.com/AlbanAndrieu/nabla-compose/pull/568), [#571](https://github.com/AlbanAndrieu/nabla-compose/pull/571), [#581](https://github.com/AlbanAndrieu/nabla-compose/pull/581), [#591](https://github.com/AlbanAndrieu/nabla-compose/pull/591) fusionnées. #571 rapporte 5 frontends hybrides sur 6 (un injoignable), JS incomplet (WAF/Access), CNAME pilote 0 sur 23 ; pas de couverture WAN globale. #591 refuse les cibles PQC manquantes/étrangères et lie le bundle au run. Jeton ZAP dédié, plan/apply et import réels NOT_RUN faute de preuve nouvelle. OASM différé après H10 (marges RAM/PG et compatibilité Redis insuffisantes).

**13/12 — convergence CLI approuvée** : [contrat canonique H13](security/scan-parity-contract.md#h13--cli-commune-approuvée-le-13122026), CodeQL/SARIF/HTTP et import unique ; adoption consommateurs et recette NOT_RUN.

## H16

### Archivé le 23/12/2026

**Cible 13/12 : ESO sur Talos, sans serveur HashiCorp Vault ni OpenBao ; Keycloak IdP OIDC conservé, Vaultwarden opérateur/bootstrap conservé.** Source de secrets applicatifs à valider ; ESO n'est pas un coffre ni une PKI. Chart/pin, RBAC/TLS/rotation et recette NOT_RUN. PKI/OIDC/Entra pilote, comptes et FIC Terraform `plan/apply` préparés, consentement Graph, state HCP et recette RBAC/revocation **non attestés** ; SPIRE Talos toujours planifié. [#494](https://github.com/AlbanAndrieu/nabla-compose/pull/494) fusionnée le 02/12 : image privée GHCR Keycloak pré-optimisée, SHA d'image épinglé, mais **déploiement et récupération après saturation IO control-plane NOT_VERIFIED**. Ne pas confondre build image et disponibilité Keycloak.

**05/12 Keycloak sur Talos DEPLOYED** (image `26.8.2-optimized@sha256:69033bda…`, 1/1) : realm `nabla` en code via keycloak-config-cli ([#509](https://github.com/AlbanAndrieu/nabla-compose/pull/509)), IdP GitHub actif et **connexion propriétaire ACCEPTED** (lien fédéré explicite, [#517](https://github.com/AlbanAndrieu/nabla-compose/pull/517)) ; console `master` seulement par port-forward (`KC_HOSTNAME_ADMIN`). IdP Entra **DEPLOYED

** le 05/12 : bootstrap `terraform/entra` appliqué depuis la workstation (10 ressources : apps CI plan/apply + identités fédérées GitHub, app `nabla-iam-keycloak-broker`), consentement Graph `Application.Read.All` (plan) et `Application.ReadWrite.OwnedBy` (apply), environnements GitHub protégés, plan CI sur `a5a7878f` sans écart ; secret broker dans Vaultwarden, IdP `entra` actif. Lien fédéré du propriétaire, signataire d'approbation et apply CI NOT_RUN. Continuer les recettes sans mutation ni rotation automatique Détection Keycloak : Sentinel ne voit que le côté Entra, événements du realm non expédiés ([options](#notes-h16--détection-keycloak-hors-entra)) — [Entra](security/entra-id-homelab-lab.md), [PKI/Postgres](security/postgresql-fips-tls13-vault-oauth-20261110.md)

## H17

### Archivé le 23/12/2026

** #599/#602 fusionnées le 13/12 (V1 retiré, lecteurs migrés vers V2/operator-inventory.json et garde Site) ; #636 documente la capture privée du 16/12 01:36Z : CONTRACT_PASS, 238 entityRef, catalogRevision sha256:00282361…, Sentry in_sync, Compose 5160b85f et Sample 39d82822 alors master, Site identique à Sample (TESTED). Ne pas rejouer le retrait V1 ni l'inventaire des lecteurs.

## H18

### Archivé le 23/12/2026

**13/12 :** #574/#581 fusionnées : 27 lignes privées (26 IP distinctes), deux entrées TrueNAS en conflit à réconcilier sur l'interface/bridge réel ; check HTTP 401 signalé avant correction, transport Basic/Digest et I/O commune CODED/TESTED Git, nouvelle réception NOT_RUN. Comparaison TSV NetBox/Scanopy/ntopng hors ligne disponible ; collecteurs natifs, import NetBox et jointure OWNER V2 non reçus. Aucun actif fictif ni MAC privée dans Git.

## H19

### Archivé le 23/12/2026

** (régression depuis le HTTP 200 du 04/12) ; cause non diagnostiquée (Core arrêté, en mise à jour ou en échec), aucune action sur la VM.

**04/12 : script adapté à TrueNAS 27.0.0-RC.1 et appliqué en réel (`9831b1af`)** — OVA 18.4 signée (cosign) importée dans un zvol neuf 64 Gio, VM `haos` RUNNING + autostart, 4 Gio, bridge br0, ancienne App `home-assistant` arrêtée sans suppression. **Runtime observé depuis l'hôte TrueNAS le 04/12 11:30Z** : DHCP `172.17.0.19` (ARP REACHABLE), Core HA `:8123` (aiohttp), observer `:4357` sert (Supervisor sain), `/onboarding.html` HTTP 200 ; propriétaire en cours d'onboarding. Restent ACCEPTED (propriétaire) : onboarding complet, sauvegardes neuves, recette après reboot, enregistrement Overkiz, sonde/ingress HAOS et jointure VM/NetBox (ancienne App déjà désactivée) — [Runbook HAOS](runbooks/homeassistant-os-fresh-install.md), [Étude HA](roadmap-homeassistant-integrations.md)

**Revue 05/12 :

** Le journal opérateur 05/12 confirme que l'ancienne App `home-assistant` est toujours STOPPED ; il ne fournit pas de nouvelle preuve d'onboarding, de sauvegarde restaurée ni de reboot HAOS.
