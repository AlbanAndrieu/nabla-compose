# Home Assistant — architecture et études EnOcean/Somfy (H18/H19)

> **Décision opérateur du 22 novembre 2026 : H18 P1, étude active en parallèle de H17/CTEM.**
> Mise à jour du 2 décembre : **HAOS en VM TrueNAS est la cible proposée**,
> sous réserve d'une recette de ressources, réseau, sauvegarde et radio.
> Conserver l'App native en production jusque-là. Aucun achat, appairage,
> changement de centrale, arrêt d'App ou déploiement VM effectué.

## 1. Choix de la plateforme avant migration H19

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

**Arbitrage proposé :**

- HAOS sur TrueNAS : meilleur compromis pour les fonctionnalités complètes, le NAS allumé en permanence, ZFS et l'USB déjà présent. Utiliser l'image QCOW2 officielle KVM x86-64, UEFI, VirtIO, un zvol dédié et une NIC sur le bridge existant `br0` **seulement après vérification**. Aucun changement de bridge en production pour un essai.
- Démarrage du pilote : 2 vCPU / 2 Gio de RAM (minimum officiel), disque initial 32 Gio ; cible 2 vCPU / 4 Gio, disque 64 Gio selon historique/usage et croissance. Budget à confirmer avec `diagnose-performance.sh --memory-peaks` et espace réellement disponible. L'App HA consommait environ 2,45 Gio au relevé du 27/11 : ne pas considérer la VM comme une économie RAM et ne pas superposer durablement les deux runtimes. Prévoir la réservation RAM ZFS/Apps et une fenêtre hors charge.
- HAOS sur workstation : alternative pour un pilote ponctuel sur libvirt, mais pas recommandée comme domotique permanente si le poste est éteint/rebooté ou chargé par Ollama/Devbox.
- Matériel HAOS dédié toujours allumé : meilleure indépendance lors d'une maintenance NAS, à envisager seulement si le budget ou la stabilité RAM/USB du NAS bloque. Aucun achat nécessaire pour décider.
- Talos/Kubernetes, Container dans une VM Linux ou Custom Compose : valides pour Core conteneurisé, mais ne fournissent pas l'expérience HAOS complète ; ne pas ajouter de couche ni de nouvelle dépendance Talos pour H18.

Sources : [HAOS autres systèmes](https://www.home-assistant.io/installation/alternative/),
[TrueNAS 26 VM](https://www.truenas.com/docs/scale/26/virtualmachines/managingvms/),
[périphériques VM](https://www.truenas.com/docs/scale/26/virtualmachines/addmanagevmdevices/),
[apps/intégrations HA](https://www.home-assistant.io/docs/apps-and-integrations/).
La version TrueNAS effective et la fiabilité du passthrough restent à vérifier.

## 2. Recette progressive, sans migration automatique

1. Depuis TrueNAS, effectuer les diagnostics existants en lecture seule :
   `sudo bash scripts/truenas/diagnose-homeassistant.sh` et
   `sudo bash scripts/truenas/diagnose-homeassistant-usb.sh` ;
   `sudo bash scripts/truenas/diagnose-performance.sh --memory-peaks`.
   Vérifier le propriétaire runtime, le bridge et les ressources, sans
   publier les numéros de série, les valeurs privées ni la configuration HA.
2. Sauvegarder HA depuis son interface (historique si disponible) et télécharger
   le fichier chiffré et la clé de récupération via canal privé. Capturer
   l'inventaire des intégrations, automatisations, scènes et entités ; exporter
   la sauvegarde du réseau ZHA. Contrôler une copie de `/mnt/cpool/ha` et la
   restauration du recorder PostgreSQL (base externe ou native à identifier,
   historique et media à préserver, ne pas supposer qu'ils sont dans le backup HA).
3. Préparer une recette VM versionnée en réutilisant le contrat `terraform/truenas`
   ou un script TrueNAS `--check`/`--apply` dédié. Vérifier la provenance et les éventuelles empreintes publiées
   de l'image HAOS officielle, le format QCOW2, le schéma VM/API, le zvol,
   l'UEFI et le bridge. Pilotage VM et import disque restent `NOT_RUN`.
4. Restaurer la sauvegarde dans une instance de test **isolée des équipements**,
   sans accès aux radios, sans commandes cloud, sans partage de recorder en
   écriture et sans exposition WAN. Tester l'authentification, les entités,
   dashboards, HAOS/Supervisor/apps, sauvegarde puis restauration. Tester la
   joignabilité PostgreSQL/TLS avec une copie de base et des droits minimaux.
5. Fenêtre de bascule après GO : sauvegarde fraîche, arrêt de l'App active avant
   transfert exclusif du Sonoff Zigbee vers la VM ; confirmer son identité et
   le chemin série stable dans HAOS. Ne pas réappairer ZHA si la restauration
   suffit ; garder l'App arrêtée, non supprimée. Brancher l'USB EnOcean séparé
   seulement après validation du matériel.
6. Après recette LAN : adapter le chemin d'ingress privé existant, maintenir
   Cloudflare Access et TLS/trusted proxies limités aux proxys effectifs, sans
   nouvelle route publique ; Gatus, FastAPI Sample et catalogue V2 conservent
   `entityRef=component:default/homeassistant` avec le nouveau provider/target
   **après** réception de la VM. Ne jamais déclarer deux instances actives pour
   la même entité. Vérifier redémarrage HAOS/NAS et accès aux sauvegardes.
7. Rollback : arrêter la VM et libérer l'USB ; restaurer uniquement l'App/source
   et ses données préservées, la configuration proxy/sonde précédente et le
   recorder approprié. Vérifier l'accès LAN, ZHA, historique et automatismes
   manuels ; ne pas restaurer destructivement un dataset partagé.

La procédure [backup/restauration HA](https://www.home-assistant.io/common-tasks/general/backups/)
permet de changer de type d'installation ; la [sauvegarde et migration ZHA](https://www.home-assistant.io/integrations/zha/#backups-and-migration)
préserve les données radio sous conditions. Essayer de réutiliser le même
coordinator et ne jamais faire fonctionner simultanément deux coordinators
ayant la même identité réseau.

Le script historique `migrate-homeassistant-to-compose.sh` reste utilisable
comme option de repli H19, pas comme étape obligatoire : ne pas lancer son
`--apply` pour le pilote HAOS. Aucune modification du Compose, catalogue,
identité, règles firewall, secrets ou scripts de déploiement dans cette étude.

## 3. H18 — EnOcean / Flexom : commence sur l'App native

- Relevé du 22/11 : Sonoff Zigbee 3.0 Dongle Plus V2 utilisé par ZHA, pas de
  clé EnOcean. Le candidat Compose utilise déjà un chemin `by-id` ; le passage
  USB du runtime actif reste à observer. Les diagnostics du 18/11 avaient
  signalé deux avertissements pour le chemin série non stable. Ne pas
  débrancher le dongle Zigbee.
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
  sans mode privilégié ni montage global de `/dev`. Ne pas activer
  simultanément EnOcean natif et NodOcean sur la même clé.
  Pas de mise à jour ou installation de composant tiers avant sauvegarde/test.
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

## 5. Critères d'acceptation et responsabilités

- H18 : inventaire matériel daté et expurgé, protocole/EEP/API de chaque
  équipement associé, refus motivé ou compatibilité démontrée ; lecture d'état
  d'un capteur et d'un volet avant pilote de commande autorisé. Aucune mutation
  de l'alarme. Matériel et coût seulement après validation.
- H19 : décision VM/Container à l'issue de la mesure RAM/stockage, sauvegarde
  HA/ZHA restaurable, pilote HAOS isolé, bascule puis rollback documentés ;
  aucune double instance en production, HAOS/Supervisor, radio et accès LAN
  réceptionnés, surveillance et catalogue convergents. Si prérequis impossibles,
  garder l'App native et l'étude radio H18 active.
- Preuves : SHA du checkout, versions HA/TrueNAS, vantage LAN, tests négatifs
  et observation après reboot ; `CODED` ≠ `DEPLOYED` ≠ `ACCEPTED`.
  Étude documentaire du 02/12 : **CODED / runtime NOT_VERIFIED**.
