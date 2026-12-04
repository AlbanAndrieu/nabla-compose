# Home Assistant — architecture et études EnOcean/Somfy (H18/H19)

> **Décision opérateur du 22 novembre 2026 : H18 P1, étude active en parallèle de H17/CTEM.**
> Mise à jour du 2 décembre : **décision opérateur : HAOS neuf en VM TrueNAS**, sans migration.
> L'App native sera arrêtée par le script de déploiement, sans effacer ses données.
> Aucun achat, appairage, arrêt d'App ou déploiement VM effectué à ce jour.

## 1. Choix de plateforme H19 (HAOS neuf)

Home Assistant maintient deux [modes d'installation](https://www.home-assistant.io/installation/) :
HAOS (recommandé par le projet) et Home Assistant Container. Les installations
Core Python et Supervised sur un OS tiers ne sont plus prises en charge
([annonce officielle](https://www.home-assistant.io/blog/2025/05/22/deprecating-core-and-supervised-installation-methods-and-32-bit-systems/)).
L'App native TrueNAS et la Custom App `apps/homeassistant/compose.yml` utilisent
Home Assistant Container, pas HAOS ni son Supervisor. Migrer de l'une à l'autre
ne donne pas accès aux apps (anciennement add-ons).

| Fonction | App native / Custom Compose | HAOS en VM |
| --- | --- | --- |
| Automatisations, dashboards, intégrations, ZHA, EnOcean, Overkiz | Oui | Oui |
| Supervisor, magasin d'apps et gestion intégrée des mises à jour | Non | Oui |
| MQTT, ESPHome, Z-Wave JS, Matter/Thread | Services séparés à gérer selon besoin | Apps possibles ; radios et réseau compatibles toujours nécessaires |
| Sauvegarde HA et restauration | Oui, données HA | Oui, inclut les apps HAOS ; DB externe séparée |
| Découverte mDNS/SSDP | Dépend du réseau Docker ; le bridge actuel limite le multicast | NIC bridgée sur le LAN ; vérifier multicast, IPv6/Thread, VLAN et filtrage |
| Matériel radio | Mapping device explicite | Passthrough USB exclusif à la VM |
| Exploitation et IaC | Compose épinglé, services complémentaires à maintenir | VM versionnée, mises à jour et sauvegardes HAOS gérées dans HA |

**Arbitrage validé le 02/12 :**

- HAOS sur TrueNAS : meilleur compromis pour les fonctionnalités complètes, le NAS allumé en permanence, ZFS et l'USB déjà présent. Utiliser l'image QCOW2 officielle KVM x86-64, UEFI, VirtIO, un zvol dédié et une NIC sur le bridge existant `br0` **seulement après vérification**. Aucun changement de bridge en production pour un essai.
- Configuration versionnée : 2 vCPU / 4 Gio, zvol réservé de 64 Gio ; HAOS exige au moins 2 vCPU et 2 Gio de RAM. Budget à confirmer avec `diagnose-performance.sh --memory-peaks` et espace réellement disponible. L'App HA consommait environ 2,45 Gio au relevé du 27/11 : ne pas considérer la VM comme une économie RAM et ne pas superposer durablement les deux runtimes. Prévoir la réservation RAM ZFS/Apps et une fenêtre hors charge.
- HAOS sur workstation : alternative pour un pilote ponctuel sur libvirt, mais pas recommandée comme domotique permanente si le poste est éteint/rebooté ou chargé par Ollama/Devbox.
- Matériel HAOS dédié toujours allumé : meilleure indépendance lors d'une maintenance NAS, à envisager seulement si le budget ou la stabilité RAM/USB du NAS bloque. Aucun achat nécessaire pour décider.
- Talos/Kubernetes, Container dans une VM Linux ou Custom Compose : valides pour Core conteneurisé, mais ne fournissent pas l'expérience HAOS complète ; ne pas ajouter de couche ni de nouvelle dépendance Talos pour H18.

Sources : [HAOS autres systèmes](https://www.home-assistant.io/installation/alternative/),
[TrueNAS 26 VM](https://www.truenas.com/docs/scale/26/virtualmachines/managingvms/),
[périphériques VM](https://www.truenas.com/docs/scale/26/virtualmachines/addmanagevmdevices/),
[apps/intégrations HA](https://www.home-assistant.io/docs/apps-and-integrations/).
La version TrueNAS effective et la fiabilité du passthrough restent à vérifier.

## 2. Installation neuve, sans migration H19

Utiliser le [runbook HAOS neuf](runbooks/homeassistant-os-fresh-install.md).
Le script versionné `scripts/truenas/deploy-homeassistant-os.py` vérifie
l'image HAOS 18.4 sur workstation (Cosign + SHA256), puis TrueNAS importe
l'OVA dans un zvol indépendant, crée la VM avec NIC VirtIO et arrête les
anciennes Apps uniquement quand le nouveau disque est prêt. L'apply requiert
une autorisation explicite. Aucun import ni restauration de l'ancienne config, ZHA, media
ou base PostgreSQL : onboarding neuf et recorder SQLite initial.
Ne plus utiliser `migrate-homeassistant-to-compose.sh` pour H19.
Les anciens fichiers et datasets restent intacts pour conservation.
Aucune reconfiguration Cloudflare, Gatus, FastAPI ou catalogue non observée.

## 3. H18 — EnOcean / Flexom : HAOS

- Relevé du 22/11 : Sonoff Zigbee 3.0 Dongle Plus V2 utilisé par ZHA, pas de
  clé EnOcean. Le candidat Compose utilise déjà un chemin `by-id` ; le passage
  USB du runtime HAOS reste à observer. Les diagnostics du 18/11 avaient
  signalé deux avertissements pour le chemin série non stable. Ne pas
  débrancher le dongle Zigbee.
- **Priorité opérateur du 02/12 : réutiliser Flexom avant achat.** Tester
  Overkiz (Bouygues Flexom cloud) et l’exposition des équipements EnOcean/io
  existants, sans appairage. Découverte LAN en lecture seule puis inventaire
  local uniquement si API et token constructeur documentés ; voir [runbook](runbooks/homeassistant-os-fresh-install.md).
  Aucun USB nécessaire si tous les équipements utiles sont exposés.
- Identifier la référence de la passerelle Flexom (Ubiant), des interrupteurs
  et relais, leur fréquence, leurs EEP (EnOcean Equipment Profiles) et le
  besoin éventuel de chiffrement/teach-in. L'USB300/ESP3 européen 868 MHz est
  candidat si la compatibilité est prouvée, pas un achat automatique.
- [EnOcean natif](https://www.home-assistant.io/integrations/enocean/) fonctionne
  dans les deux modes : support seulement de certains profils (capteurs,
  interrupteurs, variateurs), teach-in non implémenté. Tester un capteur sans
  modifier son appairage existant. Ne pas déduire le retour d'état ni la sécurité
  des télégrammes de la simple réception radio.
- [NodOcean for HA](https://github.com/eHomeLabs/NodOcean-for-HA) est une
  intégration tierce d'eHome Labs (licence MIT), candidate pour modules NodOn
  (relais, volets, fil pilote), [présentée par NodOn](https://nodon.fr/blogs/infos/nodocean-for-ha-les-produits-enocean-nodon-dans-home-assistant-sans-prise-de-tete).
  Vérifier la release compatible avec la version HA réellement installée,
  le code, la provenance, l'absence de fuite de données et la prise en charge
  EEP. Épingler la release et laisser désactivé le pont MQTT optionnel ;
  sur Container, limiter le mapping au périphérique identifié par `by-id`,
  sans mode privilégié ni montage global de `/dev` (historique Container).
  Sur HAOS, passthrough VM exclusif ; ne pas activer
  simultanément EnOcean natif et NodOcean sur la même clé.
  Pas de mise à jour ou installation de composant tiers avant sauvegarde/test.
- Budget relevé au 02/12 : USB300 868,3 MHz à 54,96 € TTC
  [chez Domadoo](https://www.domadoo.fr/fr/produits-compatibles-jeedom/2433-enocean-controleur-usb-enocean-usb300-3700527400273.html)
  (disponibilité à confirmer) ou 72,50 € TTC
  [My-Domotique](https://www.my-domotique.com/electronique/2368-enocean-controleur-usb-enocean-300-enousb300.html)
  (stock annoncé faible), hors port ; NodOcean gratuit MIT. Pas d'achat réalisé.
- Portée à vérifier au NAS (rallonge USB au besoin). Aucun actionneur de sécurité,
  serrure ou alarme ne doit dépendre d'un télégramme non authentifié. Le passage
  USB stable et le retour d'état restent `NOT_VERIFIED`.

## 4. H18 — Somfy : séparer les voies io, RTS et Protect

Inventorier d'abord le protocole et la référence de chaque moteur, modèle de
passerelle Flexom et centrale Somfy Protect ; pas de TaHoma relevée le 10/11.
Les volets étaient présumés io-homecontrol au relevé du 10/11 ; les références
restent à confirmer. Le compte Protect est distinct d'Overkiz. L'[intégration Overkiz](https://www.home-assistant.io/integrations/overkiz/)
propose Bouygues Flexom via cloud, mais ne liste pas Flexom parmi les passerelles
compatibles avec son API locale. Le diagnostic `sudo bash scripts/truenas/diagnose-homeassistant-overkiz.sh --host <IP-LAN>`
sur une passerelle autorisée, identifiée localement, contrôle le port et TLS ;
il ne prouve pas l'authentification API ni la compatibilité de chaque moteur.
`--discover` liste uniquement les candidats mDNS (pas de sélection automatique).
`--inventory` explicite, IPv4 privée confirmée, token local et TLS vérifié :
un HTTP 200 valide de l'inventaire établit la lecture locale, pas le support
du flow HA. Les résultats restent NOT_RUN jusqu'à exécution depuis le LAN.
Le script guest `scripts/homeassistant/check-haos-configuration.sh` vérifie
Core, OS, Supervisor et les comptes d'entités (sans valeurs/identifiants).
Onboarding, flow Overkiz et sauvegardes chiffrées restent des actions HAOS
locales ; aucun achat/réappairage par défaut.

| Équipement | Voie proposée | Limite / preuve manquante |
| --- | --- | --- |
| Volets io-homecontrol via Flexom | D'abord tester Overkiz sur passerelle existante, lecture seule | Compatibilité modèle API locale/cloud, retour d'état, accès compte |
| io si Flexom inexploitable | TaHoma Switch API locale / Developer Mode, ou passerelle io locale compatible | Vérifier références moteurs, transfert de clé io et retour d'état avant achat ou appairage ; limitation scénarios/climat API locale |
| Velux KLF 200 | Alternative locale si déjà disponible et maintenable | Modèle arrêté ; le KLF 150 de remplacement n'est pas compatible avec l'intégration HA actuelle ; ne pas acheter à l'aveugle ([documentation](https://www.home-assistant.io/integrations/velux/)) |
| RTS | TaHoma compatible ou émetteur RFXtrx / ESP approprié | RTS unidirectionnel, position estimée uniquement ; pas de réinitialisation moteur pour preuve de découverte |
| Somfy Protect Home Alarm / ONE | État/notification seulement, voie communautaire [SomfyProtect2MQTT](https://github.com/Minims/SomfyProtect2MQTT) à examiner | API tierce cloud rétro-ingénierée, pas prise en charge Overkiz ; MQTT privé et droits minimaux ; aucune commande arm/disarm au pilote |
| Protexiom/Protexial, si modèle confirmé | Étudier intégration locale communautaire | HTTP et limites sessions : revue de sécurité ; ne pas exposer ni configurer avant identification |

Pour les options locales, vérifier les flux strictement nécessaires (TaHoma
TCP 8443, KLF 200 TCP 51200 si déjà disponible) depuis HA uniquement.
Le réseau à plat derrière le R7000 depuis le retrait de pfSense (18/11) ne
justifie pas d'ouvrir de nouveaux accès WAN. Stocker les secrets dans
Vaultwarden, jamais dans Git ; fichiers de jetons facultatifs en mode 0600.
Pour RTS, vérifier les références 433,42 MHz et le projet
[ESPSomfy-RTS](https://github.com/rstrouse/ESPSomfy-RTS) avant de retenir
une solution ; protocole sans retour d'état réel. La
[liste Somfy historique de compatibilité TaHoma](https://www.somfy.fr/file.cfm/Liste_des_compatibilit%C3%A9s_TaHoma_juillet_2019.pdf?contentid=442583)
(mars 2023) doit être recoupée avec les références actuelles.

Le changement de plateforme ne rend pas compatible un moteur ou une alarme
non pris en charge. La découverte HomeKit/mDNS peut être meilleure sur VM bridgée,
mais reste à mesurer et ne justifie pas d'ouvrir le réseau IoT ni d'acheter un
Connectivity Kit. Préserver télécommandes/contrôle manuel et transfert de clé
io officiel ; aucune double coupure ou remise à zéro durant l'étude.

## 5. Matrice équipement / technologie (H18)

Hypothèses au 02/12, pas de références de plaques ni de recette directe :
ne pas transformer une marque en identification protocolaire.

| Équipement | Protocole à vérifier | Passerelle/intégration | Décision |
| --- | --- | --- | --- |
| Volets roulants Somfy | io présumé, RTS possible selon moteur | Flexom / Overkiz d'abord | Pour io retour d'état selon moteur ; RTS pas de retour fiable ; aucune remise à zéro |
| Interrupteurs éclairage | EnOcean probable sur installation Flexom | Flexom, puis USB300 si échec démontré | Interrupteur = émetteur ; identifier distinctement les relais/actionneurs |
| Relais éclairage | EnOcean si référence confirmée | Flexom ou NodOcean/ESP3 | Vérifier EEP, retour d'état, teach-in ; aucun achat immédiat |
| Thermostat/chauffage | UNKNOWN (EnOcean, Zigbee, io ou filaire possibles) | Identifier modèle, récepteur et API | Lecture température/consigne d'abord, pas de modification de régulation |
| Alarme Somfy | Protect si modèle envisagé confirmé ; Protexiom/Protexial possibles | Centrale indépendante | Inventaire manuel, pas de pont ni d'armement/désarmement HA ; notification seulement si lecture sûre |
| Sonoff Zigbee 3.0 existant | Zigbee 2,4 GHz | ZHA dans HAOS | Dongle identifié au relevé 22/11, périphériques exacts non recensés |
| USB300 EnOcean 868,3 MHz | ESP3/EnOcean | Intégration native ou NodOcean, une seule | Candidat non acheté, seulement si Flexom ne couvre pas les appareils utiles |

Sources : [Overkiz](https://www.home-assistant.io/integrations/overkiz/),
[EnOcean](https://www.home-assistant.io/integrations/enocean/),
[ZHA](https://www.home-assistant.io/integrations/zha/). Le registre HA
ne garantit ni l'exposition de tous les périphériques ni leur état live ;
un interrupteur radio peut ne pas avoir d'IP ni d'objet Device Registry.

## 6. Roadmap finale H18/H19 — inventaire réseau et IoT, sans nouvelle CMDB

**Choix : Backstage V2 = identité canonique des services ET ressources et
référentiel de consolidation ; NetBox = DCIM/IPAM, Scanopy = IP, ntopng =
flux, HAOS = IoT/radio**. Réutiliser les arêtes hostedBy, NetBox natif,
OpenTelemetry SemConv, labels Docker/K8s et CycloneDX déjà adoptés ; voir
[placement physique V2 et conventions](runbooks/catalog-v2-physical-inventory.md).
Les services déjà déclarés sont privilégiés ; ntopng/Pi-hole/Wazuh en
complément. Voir [runbook inventaire privé](runbooks/iot-network-inventory.md)
pour le modèle, API, rapprochement, protections et preuves CTEM. Pas de
migration HA ni de nouvelle exposition publique.

| Phase | Dépendance / action | Gate de réception | Statut 02/12 |
| --- | --- | --- | --- |
| 1 — HAOS H19 | Déployer VM neuve, bridge LAN, onboarding, anciennes Apps arrêtées | VM/Supervisor/Core, reboot, backup neuf chiffré restaurable | TESTED / NOT_RUN LAN |
| 2 — Flexom H18 | Identifier modèle/IP, diagnostic passif, flow Overkiz cloud | Lecture capteur/interrupteur et état volet, sans réappairage ; distinguer non-exposé/refus | TESTED diagnostic / NOT_RUN LAN |
| 3 — Inventaire réel | Export HAOS privé (dont Hue, Roborock, TV Tizen ; balance après identification), inventaire de TrueNAS/workstation/Freebox/R7000 et switches/AP ; lire Scanopy et ntopng existants | Nombre de dispositifs distincts et provenance, registre non exhaustif explicite | TESTED export HAOS + 4 Resource V2 (Freebox/R7000/Flexom/Sonoff) + audit graphe/reçus / NOT_RUN LAN |
| 4 — Référentiel | NetBox version/TLS/droits, API GET Scanopy/ntopng/NetBox, réutiliser DCIM/IPAM/types et identity-map V2 privé, diff privé | Plan déterministe ; aucune IP fictive, ambiguïtés isolées, aucun doublon | PARTIAL : 4 Resource intégrées ; GET et IDs non vérifiés |
| 5 — Pilote | Valider 1 actif IP + 1 actif radio non critique ; POST/PATCH ciblé | Rejouer sans changement métier, vérifier IDs/relations et rollback | PLANNED |
| 6 — Couverture / CTEM | Inventaire quotidien lecture seule, audit écarts et couverture ; Resource V2 et preuve de placement Docker/VM/workstation/TrueNAS, joindre CTEM H13/H17 | CIS 1/NIST ID.AM, métriques privées, aucun scan radio impossible | PARTIAL : jointure reçus Docker TESTED ; autres sources NOT_RUN |
| 7 — Extension conditionnelle | Acheter USB300 seulement si gap EnOcean, envisager io/RTS selon modèle ; Sonoff ZHA exclusif | Couverture prouvée avant coût, appairage et automatisation non critique ; alarme indépendante | BLOCKED conditionnel |

On peut rapprocher les actifs IP dès que NetBox/Scanopy sont sains, sans
attendre HAOS. Le pilote radio exige HAOS reçu. Aucun Hxx supplémentaire :
H18 porte l'inventaire IoT/réseau, H19 le runtime, H17 le catalogue et H13 les
constats CTEM. Étape 7 peut être sans objet si Flexom couvre les besoins.

### Extension du périmètre validée par l'opérateur

Inclure tous les actifs réseau et IoT : TrueNAS et matériel, workstation/GPU,
Freebox, routeur R7000, switches/AP, VMs HAOS/Talos, Philips Hue (Bridge et
ampoules), Roborock, balance connectée et TV Samsung Tizen, autres clients.
Modèle/numéro d'actif et interfaces à confirmer à partir des sources, pas
de donnée de santé, pièce, usage ou média. Le
[runbook H17/H18](runbooks/catalog-v2-physical-inventory.md) détaille les
modèles natifs de jointure, la bibliothèque NetBox, les preuves de placement
et le périmètre des données. D'abord corréler les hôtes TrueNAS/workstation
et les équipements IP ; ensuite les périphériques radio via HAOS.
Le catalogue V2 doit rendre les ressources physiques et impact par service
consultables en OWNER, sans publier un inventaire domestique.
Le catalogue inclut désormais les quatre Resource attestées, sans adresses
ni dépendances supposées. Le rapprochement des reçus Docker v1 par entityRef
et catalogRevision est testé ; capturer les vrais reçus puis valider les IDs
NetBox, la criticité et les placements VM/HAOS avant activation.

## 7. Critères d'acceptation et responsabilités

- H18 : inventaire matériel daté et expurgé, protocole/EEP/API de chaque
  équipement associé, refus motivé ou compatibilité démontrée ; lecture d'état
  d'un capteur et d'un volet avant pilote de commande autorisé. Aucune mutation
  de l'alarme. Matériel et coût seulement après validation.
- H19 : décision HAOS neuf validée ; vérifier RAM/ZFS, image signée, VM LAN,
  Supervisor/apps, anciennes Apps arrêtées, onboarding neuf et USB exclusif,
  sauvegardes nouvelles et réception après reboot. Aucun import de l'historique
  ni du recorder précédents. Catalogue/ingress convergent seulement après recette.
- Preuves : SHA du checkout, versions HA/TrueNAS, vantage LAN, tests négatifs
  et observation après reboot ; `CODED` ≠ `DEPLOYED` ≠ `ACCEPTED`.
  Installation, diagnostic et export versionnés du 02/12 : **TESTED en simulation / runtime NOT_VERIFIED**. Les mutations NetBox et la collecte réseau authentifiée restent planifiées.
