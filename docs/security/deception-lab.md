# H04 — Deception Lab, honeytokens et contrôle d'exfiltration (04/12/2026)

Statut : lab PLANNED / NOT_VERIFIED ; protection des profils PARTIAL. Décision documentaire uniquement ; aucun déploiement, DNS, tunnel, scan externe ou activation de contre-exploitation. Backlog canonique : [H04](../roadmap-portfolio.md#backlog-arbitrable). H13/H05/H17 sont consommateurs de preuves, sans modifier l'ordre des gates.

## Architecture et arbitrage

Conserver Project Honey Pot et son contrat actuel (URL, collecte, healthz, IP de confiance). Le routage Cloudflare/Traefik existant reste inchangé tant que sa recette WAN n'est pas acceptée. Après recette, étudier un second service passif derrière Traefik, sur chemins ou hostname distincts, sans redirection automatique des POST, duplication de corps, ni collecte de credentials. Ne pas chaîner les deux applications en série : indépendance des capteurs, healthchecks et kill switches. ArtexPot original réalise une contre-exploitation dans le client ; ne jamais l'exposer au public ni l'utiliser contre un système tiers. Évaluer sa licence et son code dans un laboratoire autorisé ; le pilote initial utilisera exclusivement des leurres inertes, sans exécution côté client, C2 ou callbacks externes. Le switch de backend initial devient un éventuel mécanisme de rollback, non l'objectif.

### Allowlist de composants inertes

Revue HP-01 du 24/12/2026. Seuls ces composants peuvent signer une preuve : le [contrat d'événements](../../config/security/deception/evidence.schema.json) refuse tout autre nom.

| Capteur | Rôle inerte | Condition |
| --- | --- | --- |
| `suricata` | Règles de laboratoire sur capture hors ligne | Jamais en IPS ni dans le jeu de règles de production |
| `auditd` | Lecture d'un fichier sentinelle dans la VM | Contenu synthétique |
| `canary-receiver` | Récepteur local de jetons synthétiques | Aucune résolution ni route externe |
| `lab-proxy` | Observation HTTP(S) des marqueurs synthétiques | Sans upstream, CA limitée au lab |
| `hypervisor-firewall` | Compteurs de refus, indépendants de l'invité | Seule preuve recevable de l'isolation |
| `opencanary` | Services simulés | Seulement après une lacune démontrée (tâche 1.2) |

INetSim et dnsmasq répondent aux requêtes du lab mais ne sont pas des capteurs.

### Menaces retenues et réponses

| Menace | Réponse exigée |
| --- | --- |
| L'invité falsifie ou gonfle une preuve | Collecte après arrêt, hors de l'invité ; vocabulaire fermé, compteurs bornés, compteurs de l'hyperviseur comme contrôle |
| Une preuve transporte des données privées | Aucun champ libre dans le contrat ; un champ inconnu fait refuser tout le fichier |
| Absence de signal prise pour une innocuité | Témoin propre et pertes de capteur obligatoires ; sinon `UNQUALIFIED`, jamais zéro |
| Le lab devient un point de passage vers le SI | Aucune route depuis l'invité ; dépôt manuel d'un fichier privé par l'opérateur |
| Riposte contre un tiers | ArtexPot actif et toute contre-exploitation exclus du lot ; l'étude de sa licence et de son code reste séparée et n'est pas planifiée |

### Options reportées

Décision par défaut du 24/12/2026, réversible : ces options ne servent pas à la recette initiale. Aucun échantillon réel avant leur réouverture, qui demande une décision du propriétaire.

| Option | Rouvrir si |
| --- | --- |
| CTI avancée, OpenCTI (HP-08) | Des indicateurs qualifiés du lab n'ont pas de place dans DefectDojo ou Loki |
| Mesure passive de 30 jours (HP-09) | La recette WAN H04 est acceptée et le coût mesuré |
| CAPE, hôte dédié, Pipelock (HP-12) | Un échantillon réel doit être étudié, avec un hôte physique séparé et un budget |

### Contrat de preuve et import

- La workstation produit un fichier par run, après arrêt : agrégats, provenance (SHA du dépôt, empreinte de la capture privée), révision du catalogue, contrôles et pertes de capteur.
- `scripts/security/import-deception-evidence.py --check` puis `--import … --store …`, sur un hôte de confiance : aucun réseau, reçu privé `0600`, rejeu sans effet, `runId` réutilisé refusé.
- Le reçu (`$defs/receipt`) est ce que lit FastAPI OWNER. `QUALIFIED` signifie que les contrôles déclarés sont passés, **pas** que le lab est accepté.
- Correspondance avec `eve-summary.jq` de la workstation : `uriAlerts` → `lure-request`, `bodyAlerts` → `marker-transfer`, toutes deux `observed`.
- Limite : les empreintes détectent une altération accidentelle, pas un opérateur malveillant. Une signature demanderait une clé dédiée, à décider avec la recette.

## Laboratoire privé

- Préférer un hôte dédié pour échantillons réellement malveillants ; pilote synthétique dans des VM KVM/libvirt jetables sur workstation après mesure des ressources et validation de l'isolation. Pas de cohabitation avec Devbox/OpenClaw de confiance, pas de HOME partagé, GPU passthrough, USB/YubiKey, presse-papiers, NFS, Docker socket, tokens cloud, accès NAS ou LAN. Talos de production exclu.
- Segment victime/leurres et segment instrumentation ; pare-feu hyperviseur indépendant, aucune route WAN, IPv4/IPv6, DNS, UDP/QUIC, accès direct IP, proxy et réseau management contrôlés. Pas de NAT vers Internet. INetSim pour DNS/HTTP simulés, récepteur local de test ; proxy de laboratoire accessible uniquement au segment autorisé. Administration hors bande ; snapshots à restaurer après chaque run. Kill switch hyperviseur.
- Imports hors exécution : manifeste SHA-256, provenance, scans YARA/ClamAV/Trivy et ModelScan selon format ; privilégier safetensors, sans code distant ni désérialisation non nécessaire. Tests statiques et comportementaux séparés. CAPE à étudier en phase ultérieure, sur hôte dédié.
- Trois sujets : artefact modèle (format/chargeur), modèle en inférence (sorties et décisions), agent/skill/script/programme (processus, fichiers, outils et réseau). Un LLM mal orienté n'est pas forcément un binaire malveillant. Baseline propre et scénario autorisé ; pas de verdict basé sur un seul signal.

## Leurre et détection

OpenCanary pour services simulés ; Canarytokens auto-hébergé et tokens uniques par run/asset pour callbacks DNS/HTTP internes ; aucun vrai secret ni identité cloud utilisable. Faux .env, kubeconfig, configuration Git, token API, document synthétique, endpoint MCP/LLM et API de stockage simulés. Fichiers sentinelles audités par auditd/Falco ; observabilité réseau Zeek (conn/dns/tls), Suricata en option, métriques du pare-feu. Les tokens statiques ne prouvent pas la lecture : distinguer accès fichier, utilisation token et tentative de transfert. Récepteur local, contenu synthétique uniquement.

Squid : proxy explicite/ACL et destinations journalisées, pas DLP à lui seul ; CONNECT ne révèle pas le corps TLS sans inspection. mitmproxy : HTTP(S) et contenu synthétique dans les VM de laboratoire, CA éphémère limitée au lab ; ne pas désactiver la validation TLS. Pipelock (candidat expérimental à auditer) : médiation HTTP/MCP et DLP des flux effectivement médiés. INetSim ne doit pas servir de passerelle Internet. Bloquer les chemins directs au pare-feu ; détection non exhaustive (chiffrement, encodages, protocoles inconnus). LiteLLM/Langfuse dédiés ou simulés, contrôle pré-exécution des outils et sorties, jamais de prompts sensibles envoyés à un fournisseur externe. Falco dans le guest peut être altéré : preuves réseau et hyperviseur indépendantes.

## Recette et intégrations

Tests hors ligne avec fixtures bénignes : lecture sentinelle ; usage token contre récepteur local ; POST avec marqueur synthétique ; tentative DNS/HTTPS/IP direct/IPv6/UDP vers destination interdite ; appel outil MCP hors périmètre ; contrôle négatif sans marqueur ; arrêt d'urgence et restauration. Vérifier zéro paquet hors lab, pas d'accès NAS/LAN, alerte attribuée au run, faux positifs, latence, pertes de logs et CPU/RAM. Distinguer blocked/observed/attempted/simulated-delivery ; absence d'alerte != preuve d'innocuité. Aucun vrai transfert externe pour la recette.

Exporter uniquement événements normalisés et expurgés (run_id, entityRef, catalogRevision, timestamp, artifact_sha256, sensor, action, verdict, technique_id). Pas de raw logs, secrets, IP visiteurs, contenu de fichiers, prompts ou échantillons dans Git/public. Export par collecteur indépendant après arrêt/validation, pas de route depuis le guest vers les SI. Prometheus/Grafana/Gatus, Apprise/Slack agrégé, FastAPI OWNER/CTEM et Backstage V2 ; OpenCTI uniquement indicateurs qualifiés, pas de création automatique de finding DefectDojo. CrowdSec simulation d'abord ; aucun ban sur simple GET ou score agentique.


## Matrice de réception sécurité — 04/12

Décision de sortie de revue : **BLOCKED**, même pour une VM bénigne sur TrueNAS. L'état arrêté d'une App et le verrou logiciel ne constituent pas une séparation de confiance. Pour les échantillons réellement malveillants, seule l'étude d'un hôte physiquement dédié est poursuivie (TP-09/HP-12) ; aucun malware inconnu, hack-back ou réseau public dans ce pilote. Revue source sur master `0eff7787` et garde incrémentale : [TP-03](../runbooks/truenas-operational-profiles.md#troisième-incrément--réconciliation-et-garde-deception-0412).

| Garantie cumulative | Preuves exigées (privées, sur version réellement installée) | État |
| --- | --- | --- |
| Sélection fermée (TP-02/03) | DECEPTION exclusif et refusé par planner, pas de chemin apply ; état manquant après enrôlement, invalide ou verrou exclusif tenu => refus. 14 tests de contrats ciblés (dont ces cas et cron) | TESTED offline, runtime NOT_RUN |
| Aucun redémarrage parasite (TP-03/07) | Inventaire acteur par acteur : jobs middleware, timers/cron OS, Doco-CD, cron horaire non-root (sync/convergence/reload), jobs de sauvegarde/réplication et alertes, deploy/recovery directs, HAOS/Talos VM autostart, Docker restart policies, secrets installer et accès API/SSH. Comparer commandes installées, empreintes et bundle ; fermer voies directes et préserver vrai kill switch hors bande. L'ARM doit rester disponible ; DISARM (`kill-switch.py`) peut réactiver Apps et supprimer la table nftables, à encadrer séparément avant activation. Un acteur non classé bloque ; [audit cron offline](../runbooks/truenas-operational-profiles.md#quatrième-incrément--inventaire-des-crons-et-delta-de-profil-0512) ne prouve ni installation de la garde ni absence de jobs en cours | PARTIAL — 10/17 contrats cron avec garde précoce dans le code ; audits cron et VM/container autostart offline TESTED ; 8 CLI Python protégées, inventaire exhaustif et recette NOT_RUN |
| Persistance / défaillance (TP-03/07) | Identité et montage réel du pool, marqueur indépendant persistant à travers reboot et rollback de boot environment, writer atomique sous verrou exclusif, absence de fail-open si état/pool perdu. Interruption à chaque étape, reboot pendant TRANSITION/FAILED_SAFE ; aucune réactivation automatique | PARTIAL — deny latch, contention et writer atomique (interruption, perte d'état ou de marqueur) TESTED sur fixture ; persistance réelle du marqueur et recette NOT_RUN |
| Données/identités (TP-06) | Cartographie dataset/zvol, snapshots/clones, réplications, sauvegardes, fichiers .env, copies de clés, ACL/exports SMB/NFS/iSCSI, credentials de boot et caches de production. Vérifier racines chiffrées et clés indépendantes, données privées inaccessibles au guest, pas de montage, périphérique/passthrough, token, socket, agent ou identité de production ; restaurer depuis copie de confiance hors lab. Ne pas verrouiller de dataset de production à l'aveugle | NOT_RUN |
| Réseau (HP-02/HP-10) | Segments dédiés, politique hyperviseur indépendante deny-all IPv4/IPv6 ; aucun NAT/forward/bridge LAN, accès host/management, DNS production ou proxy avec upstream. Tests négatifs synthétiques sur cibles factices locales, preuve capteur indépendant de zéro paquet hors lab. Contrôler après reboot et changements VM/firewall ; aucun envoi réel extérieur | NOT_RUN |
| Continuité et ressources (TP-01/04/07) | Inventaire V2 + app.query + VM + jobs + shares frais, arrêt/démarrage exact et budget mesuré ; DNS, stockage, HAOS, radio et alarme hors frontière lab, gestion hors bande, rollback répété en fixture. Aucun arrêt de fonction critique ni App inconnue par défaut | NOT_RUN |
| Observabilité / export (HP-03/06/07/10) | Honeytokens et données uniquement synthétiques, capteur indépendant et kill switch, refus d'export brut, schéma/quotas/attribution, aucune route guest vers SI/Cloud, accès OWNER uniquement ; réception après arrêt et contrôle négatif sans marqueur | NOT_RUN |
| Sortie / incident (TP-07) | Arrêt indépendant et preuve d'absence de processus/flux résiduels ; recyclage des VM lab, vérification intégrité depuis environnement de confiance, restauration vérifiée et déverrouillage manuel. En cas d'incertitude conserver FAILED_SAFE ; pas de réveil global | NOT_RUN |

### Recette avant demande d'activation

1. Sur workstation autorisée, inventorier en lecture seule et selon [mode d'exécution](../agent-execution-modes.md) : observer Sample privé puis `app.query`, `vm.query`, `cronjob.query`, inventaire datasets/exports/auto-start et politique réseau hors bande. Produire uniquement métadonnées et états expurgés ; ne jamais exporter configurations brutes pouvant contenir des credentials.
2. Relier les preuves à la révision catalogue/opérateur, au SHA effectivement déployé, à la version TrueNAS/hyperviseur, à l'horodatage UTC, à un run unique, à une provenance indépendante du guest et au plan de transition/rollback approuvé. Vérifier fraîcheur, refus et couverture exhaustive ; une absence ou un résultat ambigu est NOT_VERIFIED, non PASS.
3. Avant de créer le marqueur ou d'activer des profils gérés, mettre en service un chemin de transition et de récupération versionné, tester l'état perdu et les boot environments, les verrous, les restaurations et la continuité dans un environnement jetable. Ne pas désactiver le kill switch de sécurité existant ni convertir son chemin privilégié en dérogation de démarrage.
4. Recette réseau et DLP uniquement avec fixtures bénignes, hors SI et sans destinations tierces. Pas de scans, de trafic ou d'exécution non fiable depuis le NAS. Toute preuve manquante ou dérive interdit l'activation ; approbation opérateur séparée sur le périmètre et la version exacts.

Les statuts `CODED`/`TESTED` ne sont pas des attestations d'isolation. La PR n'installe aucun composant, ne lance aucune VM et ne modifie aucun firewall, accès, secret ou dataset.

## Réconciliation H04 — référence historique des HP (priorités locales)

Les lignes ci-dessous sont le périmètre historique du 04/12, pas un deuxième backlog. Résidus et critères de sortie migrés dans [composants DECEPTION](../../openspec/changes/complete-deception-components/tasks.md), [profil DECEPTION](../../openspec/changes/complete-deception-profile/tasks.md) et [AI Security Lab](../../openspec/changes/add-ai-security-lab/tasks.md) ; HP-02/03/06/10/11 côté workstation et HP-07/TP-08 côté FastAPI dans leurs OpenSpec respectifs. Le PASS HP-02 du 05/12 est historique ; nouvelle révision non reçue. HP-04/05 WAN et HP-08/09/12 ne sont pas requis pour la simulation initiale et restent dans le périmètre historique/conditionnel, sans prétendre qu'ils sont acceptés.

| ID | Priorité | Livrable / gate | État |
| --- | --- | --- | --- |
| HP-01 | P0 | Audit licence, dépendances, comportement ArtexPot et threat model ; aucun hack-back public | Threat model et allowlist revus le 24/12 ; ArtexPot écarté, étude de licence non planifiée |
| HP-02 | P0 | VM et segment isolés ; tests négatifs egress/LAN, snapshots et kill switch | PLANNED |
| HP-03 | P0 | Leurre passif inerte, OpenCanary et honeytokens locaux ; fixtures synthétiques | PLANNED |
| HP-04 | P1 | Complément Traefik indépendant, routage explicite et rollback après recette H04 ; aucun apply implicite | PLANNED |
| HP-05 | P1 | CrowdSec simulation, corrélation sans bans automatiques | PLANNED |
| HP-06 | P1 | Gatus/Prometheus/Grafana, export minimal et Apprise | Contrat et importeur CODED/TESTED le 24/12 ; supervision PLANNED |
| HP-07 | P1 | Catalogue V2 / FastAPI OWNER, jointure des reçus privés | PLANNED |
| HP-08 | P2 | OpenCTI/CTEM et mapping MITRE ATT&CK/ATLAS | Reporté le 24/12 |
| HP-09 | P2 | Comparatif 30 jours des capteurs passifs après autorisation, mesure de coût et faux positifs | Reporté le 24/12 |
| HP-10 | P0 | INetSim, pare-feu deny-all, Zeek ; proxy Squid ou mitmproxy et DLP sur marqueurs synthétiques | PLANNED |
| HP-11 | P1 | Auditd/Falco, ModelScan, YARA, tests agents MCP et LiteLLM/Langfuse isolés ; baseline et verdicts | PLANNED |
| HP-12 | P2 | Étude CAPE/hôte dédié et Pipelock après audit et budget | Reporté le 24/12 |

## Arbitrage ressources et mutualisation TrueNAS / workstation (04/12)

Inventaire déclaratif, pas une mesure live : [Squid](../../apps/squid/compose.yml) (image 3.5.27-2 obsolète, LAN/intranet, logs tmpfs), [Suricata](../../apps/suricata/compose.yml) (1536 MiB, host/br0), [ntopng](../../apps/ntopng/compose.yml) (960 MiB, host), [Wazuh](../../apps/wazuh/compose.yml) (manager 1536 MiB, indexer 2 GiB, dashboard 384 MiB), [ClamAV](../../apps/clamav/compose.yml) (2 GiB, fenêtre nocturne), [Grafana](../../apps/grafana/compose.yml) (Grafana/Loki/Mimir/Tempo/Alloy déjà déclarés), [honeypot](../../apps/honeypot/compose.yml) (256 MiB). Limites Compose != RSS réel. Dernier relevé mémoire NAS 27/11 : ~5,5 GiB disponibles ; à actualiser avant tout ajout. OpenCTI est PLANNED/PENDING selon [architecture sécurité](../security-tooling-control-architecture.md), non une plateforme réceptionnée.

- Mutualiser sur TrueNAS uniquement le plan de supervision de confiance : Alloy/Loki/Grafana, Prometheus/Mimir, Gatus, Apprise, FastAPI OWNER/V2 ; import de petits événements expurgés après arrêt/validation du run par collecteur indépendant, sans identité NAS dans le guest, sans NFS, sans flux direct lab -> SI. Wazuh existant : corréler alertes exportées, pas d'enrôlement direct d'un guest non fiable au manager de production. Pas de deuxième indexer, Loki, Langfuse, Redis ou plateforme CTI permanente. OpenCTI différé ; Cyberbro uniquement IOC qualifiés et approuvés.
- Suricata existant voit br0 du NAS, pas automatiquement le bridge libvirt workstation. Réutiliser règles, schéma EVE JSON et dashboards ; pilote capture bornée sur bridge isolé via capteur de confiance, analyse locale hors ligne à la demande ; export résumé seulement, pas de miroir de paquets malveillants sur LAN ni PCAP bruts NAS. Reporter Zeek/ntopng supplémentaire jusqu'à preuve de lacune (DNS/TLS/flux, pertes). Ne pas modifier le capteur LAN existant.
- Ne pas réutiliser le Squid de production comme passerelle sandbox : série 3.5 non maintenue, connecté à intranet et pas de contrat DLP. Ouvrir un audit/migration Squid distinct, vers série supportée, après inventaire des consommateurs, ACL, logs et rollback. Pour le lab : INetSim + proxy HTTP(S) local à la VM d'instrumentation, sans upstream WAN ; aucun partage CA, cache ou DNS Pi-hole production. Pare-feu hyperviseur bloque également guest -> host ; réseau libvirt sans forward ne suffit pas à lui seul.
- Workstation : deux VM à la demande pour fixtures bénignes, sujet 2–4 GiB/2 vCPU et instrumentation 2–3 GiB/1–2 vCPU (estimations à mesurer, pas de réservation permanente). Récepteur de marqueurs synthétiques + auditd + INetSim ; OpenCanary optionnel dans instrumentation, Canarytokens complet différé jusqu'au besoin, avec Redis séparé local au lab si retenu. Aucun partage avec Redis/Vaultwarden/MinIO/LiteLLM/Ollama de production ; modèle de test petit et local ou API simulée. Langfuse et LiteLLM de production non accessibles depuis lab ; traces validées importables après coup, jamais d'appels externes ni secrets authentiques. Analyse statique ModelScan/YARA/Trivy en environnement de quarantaine jetable, ne pas soumettre les échantillons non fiables au ClamAV NAS qui monte les datasets ; réutiliser règles et savoir-faire, pas le daemon. CAPE et échantillons réellement malveillants sur hôte dédié, pas VM sur poste contenant secrets professionnels/personnels ni NAS.
- Budget POC : 4–7 GiB RAM / 3–4 vCPU à la demande, hors surcoût hyperviseur et inférence ; 0 nouveau daemon permanent NAS, cible indicative <= 256 MiB de delta mémoire de supervision et <= 100 MiB/jour de logs normalisés (à mesurer, quotas/rétention 14 j proposés). Préflight RAM disponible/pics, disque, CPU et contention Ollama ; abort si saturation, aucune promesse de capacité sans mesures. Détruire les VM/disques temporaires après run ; snapshots de base propres uniquement.

Recette complémentaire HP-02/HP-06/HP-10 : vérifier absence route LAN/WAN/host, accès direct IP/IPv6/DNS/UDP, proxy sans upstream, zéro secret partagé, alertes synthétiques attribuées au run ; mesurer CPU/RAM/disque/pertes de capteurs et delta NAS avant/après, importer uniquement schéma validé. HP-10 commence par INetSim et Suricata EVE hors ligne ; Zeek et Pipelock conditionnels. Aucun changement de priorité globale ni déploiement.

Références : [politique de sécurité Squid](https://github.com/squid-cache/squid/security/policy), [EVE JSON Suricata](https://docs.suricata.io/en/suricata-8.0.3/output/eve/eve-json-output.html), [libvirt firewall](https://libvirt.org/firewall.html), [Canarytokens Docker](https://github.com/thinkst/canarytokens-docker).

**Relais opérateur 05/12 :** [procédure read-only TP/HP](../runbooks/truenas-operational-profiles.md#cinquième-incrément--remise-à-lagent-connecté-0512). Aucun changement du verdict BLOCKED : la couverture source ne démontre pas les barrières du runtime.

## Sources

- [ArtexPot](https://github.com/NebuSec/ArtexPot), [durcissement ARTEX](https://artex-cc.com/blog/when-the-target-fights-back/), [CSA](https://labs.cloudsecurityalliance.org/research/csa-research-note-artex-counter-exploitation-deception-20261/)
- [OpenCanary](https://github.com/thinkst/opencanary), [Canarytokens](https://github.com/thinkst/canarytokens-docker), [INetSim](https://www.inetsim.org/), [CAPE](https://capev2.readthedocs.io/en/latest/introduction/what.html)
- [Squid HTTPS](https://wiki.squid-cache.org/Features/HTTPS), [mitmproxy](https://docs.mitmproxy.org/stable/), [Zeek](https://docs.zeek.org/en/current/reference/zeekscript/log-files.html), [Falco](https://falco.org/docs/rules/controlling-rules/), [Pipelock](https://github.com/pipelab-org/pipelock), [ModelScan](https://github.com/protectai/modelscan)
- [ATT&CK Exfiltration TA0010](https://attack.mitre.org/tactics/TA0010/), [MITRE ATLAS](https://atlas.mitre.org/), [OWASP AI Agent Security](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html)

## Incrément sécurité G4 / HP-02 / TP-06 — 05/12 (après #512)

L'audit connecté [#512](https://github.com/AlbanAndrieu/nabla-compose/pull/512)
a recensé les deux Apps arrêtées avec montage socket RW. Décision propriétaire :
retirer **l'App TrueNAS OpenHands** (pas le candidat Talos H11), conserver les
snapshots/données ; Dockhand devient un observateur avec façade GET/HEAD à
liste exacte devant le Docker Socket Proxy partagé, sans socket direct et sans
accès direct au réseau proxy. Les `GET /containers/{id}/json`, archives, logs,
exports, événements et écritures ne sont pas autorisés. Ne pas élargir pour
rétablir les boutons de gestion. Voir [Dockhand](../../apps/dockhand/README.md).
Le retrait et la nouvelle configuration sont CODED, la réception locale reste
NOT_RUN. La façade n'est pas une barrière contre un guest malveillant et le
proxy partagé n'est pas une frontière DECEPTION. Aucun composant lab ne doit
avoir accès au socket, direct ou via un proxy (même en lecture seule).

Le contrôle hors ligne `audit-operational-profile-autostart.py` accepte désormais
une projection privée optionnelle `--boundaries-json` (contrat et exemple dans
[la recette complémentaire](../runbooks/deception-boundary-review.md)). Il
refuse les identités discordantes, les champs inconnus ou les types ambigus ;
signale accès socket direct, privilèges, namespaces host, montages, devices,
capabilities ajoutées et no-new-privileges absent/inconnu. La concordance des
identifiants ne prouve ni exhaustivité de la collecte, ni authenticité, ni
absence de voies indirectes (montage parent, API réseau, etc.). Les reçus
restent privés ; seuls les compteurs/verdicts agrégés sortent du homelab.

| Garantie | Incrément | Réception |
| --- | --- | --- |
| G4 — socket | Retrait OpenHands TrueNAS, Dockhand sans socket, proxy sans nouvelle permission ; garde TP-03 sur déploiement proxy et retrait App | NOT_RUN runtime ; G4 homelab reste non accepté (Traefik/Portracker, autres consommateurs et voies indirectes à inventorier) |
| G5 — privilèges | Projections strictes et revue de flags/namespaces | NOT_RUN runtime ; une analyse statique des Compose ne prouve pas la politique installée |
| G8 — arrêt d'urgence | Le kill switch général existant ne vaut pas recette du périmètre lab | NOT_RUN lab |
| G1–3, G6–7, G9–10 | Aucun lab déployé ; tests négatifs indépendants et preuves du stockage, identité, reboot et continuité toujours exigés | NOT_RUN/UNKNOWN |

**DECEPTION BLOCKED.** Aucun apply, aucun marqueur d'enrôlement installé,
aucune activation ou nouvelle exposition. Les tests de la façade utilisent
uniquement une fixture HTTP inerte, jamais une requête d'écriture sur Docker.

## 25/12 — Réutilisation des capteurs et intégration à la sécurité

H04 reste **BLOCKED** par H10 : pas d'installation ni de connexion du lab au SI.
Le chemin autorisé est : capteurs inertes → collecteur indépendant après arrêt
→ contrat d'évidence expurgée → FastAPI OWNER et SIEM existant. Les signaux Keycloak
de production (H16) restent sur leur propre périmètre : ils ne deviennent pas des
preuves de compromission du lab. Aucun token réel ni identité Keycloak de production
dans les leurres.

| Projet OSS | Couverture | Décision |
| --- | --- | --- |
| [HoneyWire](https://github.com/andreicscs/HoneyWire) | AGPL-3.0, hub/node, leurres réseau, ICMP, scan, file canaries | Étudier seulement si un manque d'orchestration distribué est démontré ; doublons avec Suricata, OpenCanary et FIM. Le threat model du projet signale l'absence de vérification cryptographique des signatures de manifests. |
| [OpenCanary](https://github.com/thinkst/opencanary) | BSD-3-Clause, leurres réseau multiprotocoles légers | Premier choix si HP-03 prouve la lacune, en complément des capteurs existants. |
| [Canarytokens](https://github.com/thinkst/canarytokens) | Jetons/leurres à rappel, auto-hébergeable | Deuxième choix, uniquement récepteur synthétique isolé et sans rappel public. |
| [T-Pot](https://github.com/telekom-security/tpotce) | Plateforme honeypots avec propre chaîne Elastic, lourde | Écarté : duplication du SIEM et coût mémoire. |
| [Honeytrap](https://github.com/honeytrap/honeytrap) | Framework de capteurs et leurres réseau | Alternative si lacune multiprotocole avérée ; vérifier maintenance et isolation, exclure proxy vers la production. |
| [Koney](https://github.com/dynatrace-oss/koney) | Leurres et détection eBPF pour Kubernetes | Étude ultérieure dans cluster dédié sans privilège ou secret de production ; chevauchement Falco. |

Ne pas installer HoneyWire en parallèle : préférer le contrat H04 déjà testé,
Suricata/Falco/auditd existants, OpenCanary et Canarytokens si nécessaire. Pour
réouvrir la décision HoneyWire : vérification de signatures des manifests,
images épinglées, aucun Docker socket hôte, aucun secret réel, egress fermé,
limites mémoire/logs, test du collecteur et comparaison du rappel/faux positifs.
Le hub n'est pas une nouvelle autorité de confiance du SI.
