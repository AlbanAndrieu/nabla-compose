# Conception — Workstation pour les calculs, TrueNAS pour les données

Étude du 26/12/2026, à valider avant implémentation. Références : [ADR CTEM](../../../docs/adr/0004-ctem.md), [H13](../receive-ctem-crypto-h13/tasks.md), [HP-10](../complete-deception-components/tasks.md), [H10](../receive-operational-profiles-h10/tasks.md), [H08](../review-platform-resources-h08/tasks.md). Les tâches de réception existantes restent canoniques.

## Choix par outil

Les 20 entrées de [l'article Clutch](https://clutch.co/resources/top-open-source-cybersecurity-tools) sont comparées aux capacités présentes ; ne pas déployer sur la seule foi d'un comparatif commercial.

| Outil | Décision proposée, emplacement |
| --- | --- |
| Zeek | P1 conditionnel HP-10 : métadonnées DNS/TLS/HTTP et connexions complémentaires à Suricata ; PCAP synthétique hors ligne puis interface miroir dédiée sur workstation si gain prouvé. |
| osquery | P1 : requêtes d'inventaire et forensics sur Ubuntu workstation et VM lab ; module Wazuh existant pour hôtes de confiance, export indépendant expurgé côté lab. |
| Wapiti | P1 pilote DAST : Job Talos limité au staging autorisé ; XML vers DefectDojo, comparaison à ZAP/Nuclei. Pas de service permanent. |
| OpenVAS/Greenbone | P2 : pilote GVM sur worker, PostgreSQL sur TrueNAS uniquement ; privilégier extension et séparation de privilèges, sinon cluster PG dédié borné sur TrueNAS. |
| Nmap, Wireshark | Ponctuels sur workstation : inventaire autorisé et analyse PCAP locale ; réutiliser Nmap/CTEM et Scanopy/NetBox, pas de nouveau serveur. |
| Snort/Suricata | Conserver Suricata ; pas de Snort redondant. |
| Metasploit | Uniquement VM lab éphémère, usage manuel autorisé et synthétique ; pas de scanner permanent ni de connexion au SI. |
| OWASP ZAP | Conserver le pipeline existant ZAP/Nuclei ; Wapiti doit prouver une couverture marginale. |
| Autopsy, Volatility | Forensics offline sur fixtures synthétiques sur SSD workstation ; pas de collecte de dumps du homelab ni nouveau service. |
| John the Ripper, Hashcat | Option de test de robustesse sur données synthétiques, manuel, isolé ; pas de secrets réels ni de GPU partagé avec LiteLLM sans arbitrage. |
| KeePassXC | Usage local facultatif ; conserver Vaultwarden et secrets runtime, pas de deuxième coffre serveur. |
| Wazuh, Graylog, ELK | Réutiliser Wazuh/Graylog/OpenSearch et la convergence H05/H13 ; pas de deuxième indexeur ELK. |
| Clair, Trivy | Trivy déjà présent (images/IaC/SBOM) ; Clair redondant. |
| Falco | Réutiliser le runtime K8s déjà reçu en H01 ; pas de capteur privilégié redondant. |
| OWASP Amass | Déplacer le calcul existant vers Job Talos ; garder la DB amass/pg_trgm/TLS verify-full sur TrueNAS (ADR CTEM). |
| Open ASM (OASM) | POC différé après H10 ; plateforme distincte d'Amass. Pas de Docker socket sur Talos. Évaluer bénéfice avant tout déploiement. |

## Architecture et capacité

- Worker workstation : namespace réservé scans, label/affinité **obligatoire** administrée par l'opérateur, taint/toleration si approprié, pas de fallback vers TrueNAS ou control-plane. Policies réseau deny-by-default (DNS, cibles autorisées, feeds, PostgreSQL, import seulement nécessaires), images versionnées/digests, secrets via mécanismes existants ; aucune route publique.
- Jobs courts (Amass, Wapiti, Nmap, Trivy, Nuclei, ZAP) sous scheduler CTEM existant, un seul scan lourd simultané pour l'ensemble (pas seulement `concurrencyPolicy: Forbid` par CronJob). Suspendus par défaut ; absence de worker = différer, ne pas migrer une charge vers TrueNAS. Ne supprimer le cron Amass TrueNAS qu'après réception du canari et rollback validé ; jamais deux producteurs concurrents.
- Budgets de départ indicatifs à recalibrer : Wapiti 0,25–1 CPU / 256 Mi–1 Gi ; Amass 0,5–2 CPU / 1–3 Gi ; Zeek 1–2 CPU / 1–2 Gi pour petite capture, mesurer perte et débit ; GVM pilote prévoir au moins 4 CPU/8 Gi et 60 Go de stockage disponibles pour la pile complète (recommandation [Greenbone](https://greenbone.github.io/docs/latest/22.4/container/), non une mesure réelle). Pas de GPU requis. Admission après mesure node allocatable, mémoire NAS, IOPS/p95 DB, espace NAS, capacité GPU réservée et charge devbox. Quotas, timeouts, limite de volume et cadence ; en cas de dépassement, suspendre/remettre en file, jamais déplacer sur NAS.
- TrueNAS : PostgreSQL, ZFS/CSI NFS existant, rapports privés et backups ; cache de travail scanner de préférence SSD local/emptyDir borné, feeds versionnés restaurables sur PVC/dataset dédié. Les sockets Unix restent dans un emptyDir local au pod, jamais NFS. Garage S3 si contrat supporté, bucket/identité séparés. Pas de nouvelle DB par défaut ni partage de données brutes avec le guest.
- Conserver preuves de provenance (run_id, entityRef, catalogRevision, SHA, UTC, version, verdict, scope) et import natif DefectDojo via pipeline existant. Ne pas convertir arbitrairement un XML en SARIF. Catalogue V2 : owner, placement, protocole/chemin de santé réellement vérifié, exposition interne et dernier reçu ; job absent n'est pas service DOWN. Gatus/Prometheus/FastAPI exposent santé, fraîcheur et résultat distinctement.

## Zeek et osquery

Zeek est passif ; la NIC d'une VM ou d'un pod ne voit pas tout le LAN. Voir [documentation Zeek sur TAP/SPAN](https://docs.zeek.org/en/v8.2.1/about/monitoring.html). Commencer sur PCAP de trafic synthétique du lab, analyser conn/dns/http/ssl et comparer à EVE Suricata. Si une lacune HP-10 est prouvée, miroir du bridge lab sur capteur workstation hors guest ; pour le LAN, TAP/SPAN d'un switch géré et NIC dédiée, sans présumer que Freebox fournit la fonction. Pas de promiscuous/hostNetwork/privileged global sur Talos. Mesurer pertes paquets et volume ; rétention minimale, pas de PCAP brut dans SI ou FastAPI. Export expurgé par collecteur indépendant après arrêt du run.

[Wazuh osquery wodle](https://documentation.wazuh.com/current/user-manual/reference/ossec-conf/wodle-osquery.html) sait gérer/lire osqueryd, pas de Fleet/MySQL supplémentaire. Sur Ubuntu workstation, requêtes planifiées à coût mesuré (processus, sockets, paquets, utilisateurs, changements de fichiers non sensibles), journaux de différences. Dans la VM deception, mêmes familles sur fixtures et export indépendant, **aucune connexion guest vers Wazuh**. Talos est immuable et un conteneur osquery ne fournit pas un inventaire hôte fiable sans privilèges/host mounts ; utiliser K8s API/Falco existants, pas d'apt ni d'agent privilégié de principe. Pas d'apt sur TrueNAS.

## Wapiti et Amass

Wapiti : [rapport XML natif DefectDojo](https://defectdojo.com/integrations/wapiti), scan type Wapiti Scan. Job sur staging explicitement autorisé, scope borné, pas d'authentification de production ou de modules risqués par défaut. Comparer couverture, faux positifs, coût et temps, import/réimport et déduplication ; conserver si résultats supplémentaires vérifiés. ZAP/Nuclei restent les références.

Amass : préférer image CLI de version revue et portage des scripts H13 vers Job. Même DB/rôle logique, TLS verify-full, dataset et format de preuve existants. Canari lecture/écriture et contrôle anti-concurrence avant désactivation de l'ancien cron. Amass actif seulement avec domaine approuvé ; pas de découverte connectée par la CI.

## Open ASM

[OASM README](https://github.com/oasm-platform/open-asm/blob/main/README.md), [guide développeur](https://github.com/oasm-platform/open-asm/blob/main/DEVELOPER_GUIDE.md), [contrat des agents](https://github.com/oasm-platform/open-asm/blob/main/AGENTS.md). OASM est une plateforme d'orchestration/agrégation, pas le binaire OWASP Amass. Compose amont : console, API, worker, migration, PostgreSQL 18+pgvector, Redis, GeoIP, stockage S3 RustFS. Worker lance les connecteurs avec Docker Engine et docker.sock (équivalent root). Talos utilise [containerd](https://docs.siderolabs.com/talos/v1.15/learn-more/components) ; ni socket hôte, ni proxy capable de lancer un conteneur arbitraire, ni DinD privilégié. POC après H10 dans VM Ubuntu jetable dédiée de la workstation, distincte du lab deception et du runtime de confiance ; egress contrôlé y compris connecteurs en mode direct. DB externe pgvector/rôle dédié sur TrueNAS seulement si paramètres/migrations validés, Redis isolé/ACL compatibles, Garage S3 seulement après test API/permissions/backup ; sinon POC bloqué. Alternative future : seulement si exécuteur Kubernetes natif et RBAC minimal explicitement supportés, sans socket. Mesurer si corrélation apporte plus que l'actuel CTEM/catalogue V2 avant engager capacité. Pas de nouveau scheduler ni service permanent.

## Greenbone/OpenVAS : PostgreSQL récent et Kubernetes

Le fichier historique [openvas/docker-compose-openvas.yml](../../../openvas/docker-compose-openvas.yml) n'est pas un déploiement accepté : Redis commenté, sockets/volumes locaux partagés y compris PGDATA avec gvmd, port PG publié sur gvmd. Ne pas réutiliser tel quel.

- [pg-gvm](https://github.com/greenbone/pg-gvm) est une extension C **dans le serveur PostgreSQL**, avec dépendances gvm-libs/libical/glib. [Greenbone pg-gvm release](https://github.com/greenbone/pg-gvm/releases) indique le passage de PG13 à PG17 (22.6.13) ; [PGDG](https://apt.postgresql.org/pub/repos/apt/pool/main/p/pg-gvm/) publie bien `postgresql-18-pg-gvm_22.6.18-1.pgdg13+2_amd64.deb` pour Debian 13 (10/11/2026). Preuve de disponibilité PG18, **pas** de compatibilité de la pile GVM entière. Le dépôt a une image client de backup PostgreSQL 18.6-trixie ; confirmer version/architecture du serveur réellement installé.
- Préférer un serveur physique TrueNAS et un seul cluster PG mutualisé, bases différentes (gvmd, amass, applications), rôles séparés et extension uniquement dans gvmd. Construire une image serveur épinglée compatible avec le packaging existant (extension/pg_config/ABI/dépendances du major exact ; si image postgres officielle compilée dans /usr/local, ne pas injecter aveuglément le paquet PGDG). Aucune installation apt sur TrueNAS. Vérifier `pg-gvm`, extensions requises par gvmd, migration, tests pgTAP, données de feed, sauvegarde/restauration, mises à jour mineures. TLS verify-full et pg_hba réseau restreint, connexions/statement_timeout adaptés.
- **Gate sécurité bloquante** : [INSTALL.md gvmd](https://github.com/greenbone/gvmd/blob/main/INSTALL.md) requiert un rôle dba SUPERUSER NOINHERIT accordé au compte gvmd. NOINHERIT n'empêche pas SET ROLE. Vérifier par test si migrations peuvent utiliser un compte admin temporaire et si gvmd fonctionne ensuite sans appartenance dba, sans CREATE ROLE ni accès aux bases/schémas voisins. Si impossible, mutualisation du cluster refusée ; petite instance PostgreSQL dédiée (major validé PG18 ou PG17) sur TrueNAS, dataset séparé, limites mémoire/connexions, pas de downgrade production. Ne jamais donner superuser partagé à GVM.
- K8s : pilote sur worker Talos (images officielles Greenbone épinglées ; [exemple de chart communautaire](https://github.com/fpm-git/Greenbone-Community-Edition-Helm) à auditer et adapter, pas de garantie fournisseur). Manager gvmd + GSA/gsad interne, scanner ospd-openvas/OpenVAS/Notus et Redis local socket-only éphémère, feeds init/sync contrôlés et dataset durable TrueNAS. Connexion DB distante via libpq TLS, cert/secret en volume, sans partager PGDATA ; valider démarrage, init/migrations, sock OSP/GMP et liveness/readiness. Capacités NET_RAW/NET_ADMIN uniquement si prouvées nécessaires dans namespace dédié autorisé ; pas de hostNetwork, hostPath sensible, blanket unconfined ni de socket Docker. GSA interne protégée, test négatif WAN. Un seul scanner en pilote, arrêt si worker indisponible. Reports GMP XML/CSV via [parseur DefectDojo](https://docs.defectdojo.com/supported_tools/parsers/file/openvas/) ; pas de connecteur payant requis. Feed frais et scan autorisé sur cible de test, réimport/dédoublonnage.
- Limiter pression NAS : quotas de connexion et mémoire au serveur si possible, mesurer p95 et I/O ZFS pendant import de feed, maintien des services critiques ; si budget non respecté, différer le pilote. Pas de migration ou nouveau cron sans révision explicite.

## Retour arrière

Désactiver Jobs/CronJob/manager, restaurer ancienne exécution Amass uniquement après vérification d'absence de concurrence et accès aux rapports, conserver snapshots et reçus privés. En cas d'échec PG, ne pas toucher au cluster partagé : isoler le POC, restaurer uniquement son volume et sa DB, vérifier accès aux services existants. Aucun apply implicite ; résultats NOT_RUN sans preuve.

## Première livraison (accord opérateur 26/12/2026)

[Socle et recette](../../../kubernetes/ctem-scanners/README.md) : namespace sans workload, quota local un Job/pod et zéro GPU, hostname taloswkws + label administratif obligatoire pour les candidats, deny-all. Le quota ne prétend pas couvrir les producteurs hors namespace : réception de la réservation CTEM commune obligatoire avant migration Amass. Le pilote Wapiti rend un Job suspendu et une règle egress précise, sans cible ni image réelle par défaut, stockage privé via claim préexistant Retain, deux modules légers, XML non importé. Pack osquery Ubuntu de comptages et projection Zeek UNQUALIFIED commencent HP-10 sans modifier le schéma d'export reçu ni publier de données brutes. Runtime, capacité, image, stockage, droits, politique et réimport restent NOT_RUN.
