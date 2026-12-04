# H04 — Deception Lab, honeytokens et contrôle d'exfiltration (04/12/2026)

Statut : PLANNED / NOT_VERIFIED. Décision documentaire uniquement ; aucun déploiement, DNS, tunnel, scan externe ou activation de contre-exploitation. Backlog canonique : [H04](../roadmap-portfolio.md#backlog-arbitrable). H13/H05/H17 sont consommateurs de preuves, sans modifier l'ordre des gates.

## Architecture et arbitrage

Conserver Project Honey Pot et son contrat actuel (URL, collecte, healthz, IP de confiance). Le routage Cloudflare/Traefik existant reste inchangé tant que sa recette WAN n'est pas acceptée. Après recette, étudier un second service passif derrière Traefik, sur chemins ou hostname distincts, sans redirection automatique des POST, duplication de corps, ni collecte de credentials. Ne pas chaîner les deux applications en série : indépendance des capteurs, healthchecks et kill switches. ArtexPot original réalise une contre-exploitation dans le client ; ne jamais l'exposer au public ni l'utiliser contre un système tiers. Évaluer sa licence et son code dans un laboratoire autorisé ; le pilote initial utilisera exclusivement des leurres inertes, sans exécution côté client, C2 ou callbacks externes. Le switch de backend initial devient un éventuel mécanisme de rollback, non l'objectif.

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

## Sous-roadmap H04 (priorités locales, non changement de l'ordre global)

| ID | Priorité | Livrable / gate | État |
| --- | --- | --- | --- |
| HP-01 | P0 | Audit licence, dépendances, comportement ArtexPot et threat model ; aucun hack-back public | PLANNED |
| HP-02 | P0 | VM et segment isolés ; tests négatifs egress/LAN, snapshots et kill switch | PLANNED |
| HP-03 | P0 | Leurre passif inerte, OpenCanary et honeytokens locaux ; fixtures synthétiques | PLANNED |
| HP-04 | P1 | Complément Traefik indépendant, routage explicite et rollback après recette H04 ; aucun apply implicite | PLANNED |
| HP-05 | P1 | CrowdSec simulation, corrélation sans bans automatiques | PLANNED |
| HP-06 | P1 | Gatus/Prometheus/Grafana, export minimal et Apprise | PLANNED |
| HP-07 | P1 | Catalogue V2 / FastAPI OWNER, jointure des reçus privés | PLANNED |
| HP-08 | P2 | OpenCTI/CTEM et mapping MITRE ATT&CK/ATLAS | PLANNED |
| HP-09 | P2 | Comparatif 30 jours des capteurs passifs après autorisation, mesure de coût et faux positifs | PLANNED |
| HP-10 | P0 | INetSim, pare-feu deny-all, Zeek ; proxy Squid ou mitmproxy et DLP sur marqueurs synthétiques | PLANNED |
| HP-11 | P1 | Auditd/Falco, ModelScan, YARA, tests agents MCP et LiteLLM/Langfuse isolés ; baseline et verdicts | PLANNED |
| HP-12 | P2 | Étude CAPE/hôte dédié et Pipelock après audit et budget | PLANNED |

## Sources

- [ArtexPot](https://github.com/NebuSec/ArtexPot), [durcissement ARTEX](https://artex-cc.com/blog/when-the-target-fights-back/), [CSA](https://labs.cloudsecurityalliance.org/research/csa-research-note-artex-counter-exploitation-deception-20261/)
- [OpenCanary](https://github.com/thinkst/opencanary), [Canarytokens](https://github.com/thinkst/canarytokens-docker), [INetSim](https://www.inetsim.org/), [CAPE](https://capev2.readthedocs.io/en/latest/introduction/what.html)
- [Squid HTTPS](https://wiki.squid-cache.org/Features/HTTPS), [mitmproxy](https://docs.mitmproxy.org/stable/), [Zeek](https://docs.zeek.org/en/current/reference/zeekscript/log-files.html), [Falco](https://falco.org/docs/rules/controlling-rules/), [Pipelock](https://github.com/pipelab-org/pipelock), [ModelScan](https://github.com/protectai/modelscan)
- [ATT&CK Exfiltration TA0010](https://attack.mitre.org/tactics/TA0010/), [MITRE ATLAS](https://atlas.mitre.org/), [OWASP AI Agent Security](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html)
