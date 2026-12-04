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

## Arbitrage ressources et mutualisation TrueNAS / workstation (04/12)

Inventaire déclaratif, pas une mesure live : [Squid](../../apps/squid/compose.yml) (image 3.5.27-2 obsolète, LAN/intranet, logs tmpfs), [Suricata](../../apps/suricata/compose.yml) (1536 MiB, host/br0), [ntopng](../../apps/ntopng/compose.yml) (960 MiB, host), [Wazuh](../../apps/wazuh/compose.yml) (manager 1536 MiB, indexer 2 GiB, dashboard 384 MiB), [ClamAV](../../apps/clamav/compose.yml) (2 GiB, fenêtre nocturne), [Grafana](../../apps/grafana/compose.yml) (Grafana/Loki/Mimir/Tempo/Alloy déjà déclarés), [honeypot](../../apps/honeypot/compose.yml) (256 MiB). Limites Compose != RSS réel. Dernier relevé mémoire NAS 27/11 : ~5,5 GiB disponibles ; à actualiser avant tout ajout. OpenCTI est PLANNED/PENDING selon [architecture sécurité](../security-tooling-control-architecture.md), non une plateforme réceptionnée.

- Mutualiser sur TrueNAS uniquement le plan de supervision de confiance : Alloy/Loki/Grafana, Prometheus/Mimir, Gatus, Apprise, FastAPI OWNER/V2 ; import de petits événements expurgés après arrêt/validation du run par collecteur indépendant, sans identité NAS dans le guest, sans NFS, sans flux direct lab -> SI. Wazuh existant : corréler alertes exportées, pas d'enrôlement direct d'un guest non fiable au manager de production. Pas de deuxième indexer, Loki, Langfuse, Redis ou plateforme CTI permanente. OpenCTI différé ; Cyberbro uniquement IOC qualifiés et approuvés.
- Suricata existant voit br0 du NAS, pas automatiquement le bridge libvirt workstation. Réutiliser règles, schéma EVE JSON et dashboards ; pilote capture bornée sur bridge isolé via capteur de confiance, analyse locale hors ligne à la demande ; export résumé seulement, pas de miroir de paquets malveillants sur LAN ni PCAP bruts NAS. Reporter Zeek/ntopng supplémentaire jusqu'à preuve de lacune (DNS/TLS/flux, pertes). Ne pas modifier le capteur LAN existant.
- Ne pas réutiliser le Squid de production comme passerelle sandbox : série 3.5 non maintenue, connecté à intranet et pas de contrat DLP. Ouvrir un audit/migration Squid distinct, vers série supportée, après inventaire des consommateurs, ACL, logs et rollback. Pour le lab : INetSim + proxy HTTP(S) local à la VM d'instrumentation, sans upstream WAN ; aucun partage CA, cache ou DNS Pi-hole production. Pare-feu hyperviseur bloque également guest -> host ; réseau libvirt sans forward ne suffit pas à lui seul.
- Workstation : deux VM à la demande pour fixtures bénignes, sujet 2–4 GiB/2 vCPU et instrumentation 2–3 GiB/1–2 vCPU (estimations à mesurer, pas de réservation permanente). Récepteur de marqueurs synthétiques + auditd + INetSim ; OpenCanary optionnel dans instrumentation, Canarytokens complet différé jusqu'au besoin, avec Redis séparé local au lab si retenu. Aucun partage avec Redis/Vaultwarden/MinIO/LiteLLM/Ollama de production ; modèle de test petit et local ou API simulée. Langfuse et LiteLLM de production non accessibles depuis lab ; traces validées importables après coup, jamais d'appels externes ni secrets authentiques. Analyse statique ModelScan/YARA/Trivy en environnement de quarantaine jetable, ne pas soumettre les échantillons non fiables au ClamAV NAS qui monte les datasets ; réutiliser règles et savoir-faire, pas le daemon. CAPE et échantillons réellement malveillants sur hôte dédié, pas VM sur poste contenant secrets professionnels/personnels ni NAS.
- Budget POC : 4–7 GiB RAM / 3–4 vCPU à la demande, hors surcoût hyperviseur et inférence ; 0 nouveau daemon permanent NAS, cible indicative <= 256 MiB de delta mémoire de supervision et <= 100 MiB/jour de logs normalisés (à mesurer, quotas/rétention 14 j proposés). Préflight RAM disponible/pics, disque, CPU et contention Ollama ; abort si saturation, aucune promesse de capacité sans mesures. Détruire les VM/disques temporaires après run ; snapshots de base propres uniquement.

Recette complémentaire HP-02/HP-06/HP-10 : vérifier absence route LAN/WAN/host, accès direct IP/IPv6/DNS/UDP, proxy sans upstream, zéro secret partagé, alertes synthétiques attribuées au run ; mesurer CPU/RAM/disque/pertes de capteurs et delta NAS avant/après, importer uniquement schéma validé. HP-10 commence par INetSim et Suricata EVE hors ligne ; Zeek et Pipelock conditionnels. Aucun changement de priorité globale ni déploiement.

Références : [politique de sécurité Squid](https://github.com/squid-cache/squid/security/policy), [EVE JSON Suricata](https://docs.suricata.io/en/suricata-8.0.3/output/eve/eve-json-output.html), [libvirt firewall](https://libvirt.org/firewall.html), [Canarytokens Docker](https://github.com/thinkst/canarytokens-docker).

## Sources

- [ArtexPot](https://github.com/NebuSec/ArtexPot), [durcissement ARTEX](https://artex-cc.com/blog/when-the-target-fights-back/), [CSA](https://labs.cloudsecurityalliance.org/research/csa-research-note-artex-counter-exploitation-deception-20261/)
- [OpenCanary](https://github.com/thinkst/opencanary), [Canarytokens](https://github.com/thinkst/canarytokens-docker), [INetSim](https://www.inetsim.org/), [CAPE](https://capev2.readthedocs.io/en/latest/introduction/what.html)
- [Squid HTTPS](https://wiki.squid-cache.org/Features/HTTPS), [mitmproxy](https://docs.mitmproxy.org/stable/), [Zeek](https://docs.zeek.org/en/current/reference/zeekscript/log-files.html), [Falco](https://falco.org/docs/rules/controlling-rules/), [Pipelock](https://github.com/pipelab-org/pipelock), [ModelScan](https://github.com/protectai/modelscan)
- [ATT&CK Exfiltration TA0010](https://attack.mitre.org/tactics/TA0010/), [MITRE ATLAS](https://atlas.mitre.org/), [OWASP AI Agent Security](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html)
