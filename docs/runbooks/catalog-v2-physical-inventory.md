# H17/H18 — Catalogue V2, inventaire physique et placement des services

Décision opérateur du 02/12/2026 : **Backstage V2 est le point d'entrée
canonique de l'inventaire consolidé et des dépendances**, jusqu'aux actifs
physiques. NetBox reste l'autorité native DCIM/IPAM ; Scanopy, ntopng, HAOS
et les API de runtime fournissent des observations. Pas de second catalogue,
de nouvelle CMDB ou de nouvelle nomenclature. H18 porte le périmètre,
H17 la convergence des consommateurs et H13 les preuves CTEM.

## 1. Conventions et normes existantes

| Référence | Usage retenu |
| --- | --- |
| [Backstage Catalog](https://backstage.io/docs/features/software-catalog/descriptor-format/) et [relations](https://backstage.io/docs/features/software-catalog/well-known-relations/) | Resource pour équipements/VM/plateformes, Component pour services, System/ownership existants, entityRef complet canonique ; dependsOn natif. hostedBy est un raffinement **Nabla déjà existant**, pas une relation standard Backstage ; ne pas créer un nouvel équivalent. |
| [NetBox DCIM](https://netbox.readthedocs.io/en/stable/models/dcim/device/), [virtualisation](https://netbox.readthedocs.io/en/stable/models/virtualization/virtualmachine/) et [Device Type Library](https://github.com/netbox-community/devicetype-library) | Manufacturer, DeviceType, Device, DeviceRole, Site, Interface, Module, VM, IP Address, MAC, VLAN, Cable, Cluster si pertinent. Templates communautaires YAML : importer seulement une référence exacte confirmée, sans nomenclature constructeur parallèle. |
| [OpenTelemetry Service](https://opentelemetry.io/docs/specs/semconv/resource/service/), [Host](https://opentelemetry.io/docs/specs/semconv/resource/host/), [Container](https://opentelemetry.io/docs/specs/semconv/resource/container/), [Kubernetes](https://opentelemetry.io/docs/specs/semconv/resource/k8s/) | Identité runtime avec service.name, service.namespace, service.instance.id, host.id, host.name, container.id, k8s.cluster.uid, k8s.node.uid, k8s.pod.uid, deployment.environment.name si collectés. Respecter versions/stabilité SemConv ; ne pas appeler un MAC host.id ou un hôte une instance de service. |
| [Docker Compose labels](https://docs.docker.com/reference/compose-file/services/#labels), [Kubernetes labels recommandés](https://kubernetes.io/docs/concepts/overview/working-with-objects/common-labels/), [Backstage Kubernetes](https://backstage.io/docs/features/kubernetes/configuration/) | Labels com.docker.compose.project, com.docker.compose.service + com.albandrieu.nabla.entity-ref existant ; app.kubernetes.io/name, app.kubernetes.io/instance, backstage.io/kubernetes-id lorsque utilisé. Vérifier Pod.spec.nodeName, UID puis VM/hôte réels : label seul ≠ observation d'exécution. |
| [CycloneDX 1.7](https://cyclonedx.org/docs/1.7/json/) | Réutiliser homelab.cdx.json, bom-ref unique dans le BOM ; types device, firmware, operating-system, container, platform selon pertinence. Composants/firmwares/SBOM pour H13 ; pas de CPE, PURL, version ou CVE inventée. Dépendance BOM ≠ graphe matériel live. |
| [IETF RFC 8345](https://datatracker.ietf.org/doc/html/rfc8345) | Modèle standard de topologie réseau (nodes, links, termination points), correspondance avec interfaces/liens NetBox lorsque confirmés (LLDP, câblage, API routeur). Pas de serveur YANG/NETCONF nécessaire. |
| [NIST CSF 2.0](https://csrc.nist.gov/projects/cybersecurity-framework/filters), [CIS Controls v8.1 Control 1](https://www.cisecurity.org/controls/cis-controls-navigator) | ID.AM-01/02/03/05/08 ; CIS 1.1 inventaire incluant IoT, 1.2 actifs non autorisés, 1.3 découverte, 1.4 DHCP, 1.5 découverte passive. Contrôles/preuves, pas un format CMDB ni une déclaration de conformité. |

spec.type Backstage et DeviceRole NetBox sont librement définissables :
réutiliser les types locaux et les modèles réels de la bibliothèque, sans
prétendre qu'une liste de rôles locale est normalisée. Les conventions ont
des usages complémentaires. Cartography/Neo4j pourra consommer la projection
existante pour les requêtes d'impact, sans devenir une autre autorité.
Pas de nouveau plugin tant qu'un manque réel n'a pas été démontré.

## 2. État de la déclaration V2 et limites

Artefacts versionnés au 02/12 : 226 entités, 27 Resource, 144 liaisons
natives Compose, 153 arêtes hostedBy. Resource truenas, workstation,
docker, talos, kubernetes déjà présentes : ne pas les recréer. Freebox, R7000, Flexom et Sonoff Zigbee sont maintenant représentés une
seule fois comme Resource V2 dans catalog/catalog-info.yaml. Les quatre
ont operational-state: planned pour **l'intégration et la recette** :
existence documentée, mais identité NetBox, état runtime et BIA non validés.
Ne pas leur attribuer une criticité, une IP, une dépendance ou un modèle
fabricant fictifs. pfSense historique est préservé. Les nœuds sans lien
explicite restent non résolus.

| Resource native | Provenance documentée | Reste à vérifier |
| --- | --- | --- |
| resource:default/freebox | [DNS/ingress](../dns-ingress-ownership.md), relevés 25/11 et 01/12 | DeviceType, ID NetBox, API locale, rôle réel |
| resource:default/r7000 | [DNS/ingress](../dns-ingress-ownership.md), relais DHCP/DNS actuel | DeviceType, ID NetBox, interfaces, VLAN, BIA |
| resource:default/flexom | [Étude H18](../roadmap-homeassistant-integrations.md), passerelle existante confirmée | modèle, ID NetBox, inventaire Overkiz |
| resource:default/sonoff-zigbee | [Étude H18](../roadmap-homeassistant-integrations.md), relevé ZHA 22/11 | USB et affectation HAOS vérifiés |

Types Resource locaux (firewall-router, iot-gateway, radio-coordinator),
pas de nouvelle norme ni nouvelle identité pour les actifs déjà présents.
Les quatre projections V2 sont régénérées ; aucun lien hostedBy ajouté
sans preuve et aucun changement de Compose/topologie legacy.

Audit lecture seule du graphe existant, sans nouveau schéma :

```bash
python3 scripts/quality/audit-catalog-placement.py \
  --host truenas=resource:default/truenas \
  --host workstation=resource:default/workstation --list
```

L'audit vérifie la même catalogRevision sur entities.json, identity-map.json
et operator-inventory.json, les liaisons Compose, les endpoints/evidence,
et la transitivité uniquement via hostedBy ; refus cycles/ID inconnus.
L'association terminal-node/Resource est explicitement revue, pas une preuve
d'identité matérielle. **143/144 liaisons Compose déclarées atteignent
TrueNAS** ; 0 vers workstation, mais 2 nœuds opératoires sans liaison Compose
(capacité GPU et LiteLLM externe). Cela ne prouve ni présence ni absence de
services sur la workstation. 82 entités sans liaison Compose incluent
ressources/services externes, pas 82 incidents. Déclaration seulement.

Distinguer **intent Git**, **placement observé** (instance, host/VM/hyperviseur,
source, horodatage, révision déployée) et rapprochement/ambiguïtés dans les
preuves privées existantes. Un service accessible par proxy ou IP peut
s'exécuter ailleurs. Un flux ntopng ou dependsOn n'est pas hostedBy.

### 2.1 Première intégration des reçus existants — TESTED hors ligne

Réutiliser le collecteur natif
[scripts/truenas/collect-service-resource-evidence.py](../../scripts/truenas/collect-service-resource-evidence.py).
Son format existant nabla-service-resources/v1 porte la révision du
catalogue, source_host, date UTC, observations Docker et mesures CPU/RAM/
GPU/ZFS. Il refuse désormais deux projections V2 de révisions différentes,
un label entityRef inconnu même si le fallback Compose est valide et les
conflits entre label explicite et identité Compose. Aucun nouveau format.

Exécuter séparément sur chaque hôte autorisé avec **le checkout réellement
déployé**, Docker context/socket local revu (ni DOCKER_HOST ni contexte
distant), même catalogRevision, horloge synchronisée. Ne pas démarrer la
workstation pour le test. Créer un répertoire privé 0700 sur chaque hôte,
et un fichier neuf 0600. Exemple TrueNAS :

```bash
umask 077
mkdir -p -m 700 "$HOME/.local/state/nabla-catalog"
python3 scripts/truenas/collect-service-resource-evidence.py \
  --check --host truenas \
  --output "$HOME/.local/state/nabla-catalog/truenas.json"
```

Même commande sur workstation avec --host workstation et un nom distinct.
Transférer hors Git par canal privé autorisé (conserver mode 0600).
Puis la jointure suivante, dans les 30 minutes :

```bash
python3 scripts/quality/audit-catalog-placement.py \
  --host truenas=resource:default/truenas \
  --host workstation=resource:default/workstation \
  --receipt "$HOME/.local/state/nabla-catalog/truenas.json" \
  --receipt "$HOME/.local/state/nabla-catalog/workstation.json" --list
```

Un seul reçu est acceptable si l'autre hôte est indisponible. Le résultat
n'affiche que les refs et Resource, pas les noms/IDs de conteneurs ni les
mesures privées. MATCH = observé sur hôte déclaré ; DIFFERENT_HOST =
observation sur un autre hôte (à examiner, pas forcément une erreur) ;
UNDECLARED = placement non déclaré ; multi-host = plusieurs hôtes observés.
Un conteneur non observé, un rapport absent, ou une couverture partielle
ne signifie jamais DOWN. La couverture native est déclarée par le collecteur,
pas une garantie d'exhaustivité. Le rapprochement refuse fichiers non privés,
liens symboliques, révision divergente, source hôte inconnue/dupliquée,
horodatage futur/périmé ou non UTC, collision d'identité, Docker non vérifié.
Les reçus ne sont pas signés : la provenance et le mapping terminal/Device
restent à valider par l'opérateur. Aucun changement de déclaration automatique.
Le collecteur et l'audit n'établissent ni la présence physique du dongle ou
de la passerelle, ni le placement d'une VM ou d'un Pod.

Prochaine étape : réutiliser les interfaces existantes de NetBox, Scanopy
et ntopng (dont scripts/ntopng/control.sh et
scripts/litellm/ntopng-readonly-tools.json) pour obtenir les IDs source par
GET autorisés. Ne pas inventer d'ID ni consommer les flux comme placement.
La jonction privée NetBox/VM/HAOS n'est pas encore implémentée.


```mermaid
flowchart TD
    NB[NetBox: Device / VM / IPAM] --> J[Identités approuvées]
    SC[Scanopy: hôtes et topologie] --> J
    NT[ntopng: flux observés] --> J
    HA[HAOS: périphériques / gateways] --> J
    TN[TrueNAS / Docker / Talos / workstation: placement] --> J
    J --> V[Backstage V2: Resource, Component, entityRef]
    V --> R[OWNER: hostedBy déclaré et preuve runtime]
    R --> C[H13 CTEM: actifs et impact]
```

## 2bis. Machines virtuelles (17/12/2026)

Chaque VM TrueNAS est une `Resource` de `spec.type: virtual-machine` :
`resource:default/taloscp01`, `taloswk01`, `taloswk02` et `haos`. Le catalogue
porte l'identité, `hostedBy truenas`, `albandrieu.com/lan-address`,
`albandrieu.com/network` (pont) et la liaison runtime
`x-nabla.topology.runtime.provider: truenas-vm` (instance = nom `vm.query`).

La **capacité** (vCPU, RAM, disque) n'est pas recopiée : son autorité est la
source déclarative citée en `evidence` (`terraform/truenas/talos-vms.tofu`,
`scripts/truenas/deploy-homeassistant-os.py`) et l'observation `vm.query`.
Prochaine étape : étendre `collect-service-resource-evidence.py` à `vm.query`
pour projeter la capacité observée par `entityRef`, sans saisie manuelle.

## 3. Périmètre matériel déclaré par l'opérateur (détails à confirmer)

| Actif / famille | Première source d'observation | NetBox / projection V2 |
| --- | --- | --- |
| TrueNAS et matériel | middleware lecture seule, système/disques/PCI/RAM identifiés, Scanopy | Device existant/à vérifier, DeviceType réel, modules si pertinents, interface/IP ; Resource TrueNAS existante |
| Workstation et GPU | inventaire système/Ansible, Prometheus, Docker/CLI locale autorisée, Scanopy | Device + CPU/GPU/RAM/disques ; Resource workstation existante ; identifier Ollama/Devbox réels |
| Freebox, routeur Netgear R7000, switches, AP, autres LAN | baux DHCP du routeur actuel, Scanopy, LLDP/SNMPv3 si disponible/autorisé, ntopng | Device, Interface, VLAN, IPAM, Cable si vérifié ; Resource V2 nouvelle seulement si identité réelle confirmée |
| HAOS et VM Talos | middleware TrueNAS vm.query, vm.device.query, HAOS CLI, K8s API si actif | VirtualMachine liée au Device hôte via champ NetBox natif ; UUID + namespace hyperviseur, Resource V2 par VM gérée si nécessaire |
| NIC, stockage, Sonoff USB, éventuel USB300 | inventaire matériel vérifié / association VM | composant/module d'un Device ou Device indépendant selon réalité, sans IP fictive |
| Flexom et périphériques EnOcean/io/RTS | Overkiz et HAOS, identité physique confirmée, Scanopy pour passerelle | Device radio ou passerelle, pas d'IP pour feuilles non IP ; alarme indépendante |
| Philips Hue : Bridge, ampoules, accessoires | [Hue](https://www.home-assistant.io/integrations/hue/) + Scanopy/ntopng pour Bridge ; Zigbee derrière Bridge si modèle confirmé | Séparer Bridge IP des dispositifs radio ; éviter doublon ZHA et réappairage |
| Roborock | [intégration officielle](https://www.home-assistant.io/integrations/roborock/) selon modèle, Scanopy/ntopng | Device IP si observé ; local/cloud selon modèle ; pas de carte ou de commande |
| TV Samsung — Tizen | [Samsung Smart TV](https://www.home-assistant.io/integrations/samsungtv/) si modèle compatible, Scanopy/ntopng | Device IP ; Tizen = OS/firmware, non un protocole ; sans historique média |
| Balance connectée | marque/référence à identifier ; intégration HA selon BLE/Wi-Fi/cloud | Device seulement ; aucune mesure de poids, santé, compte/profil ; pas d'IP fictive |
| Autres clients (PC, téléphones, imprimantes, IoT, répéteurs) | Scanopy, ntopng, DHCP/Pi-hole, revue manuelle | Dédupliquer et approuver au cas par cas ; MAC aléatoire ≠ identité durable |

Pas d'enregistrement de services cloud comme hébergés sur NAS sans preuve
(ex. FastAPI Sample cloud vs TrueNAS). Pas d'objet pour chaque mesure/entité
HA, ni de noms de pièces, santé, présence, alarmes, médias ou données
familiales. Aucun scan intempestif, aucun appairage imposé.

## 4. Rapprocher par clés natives et périmètre source

1. **Backstage** : réutiliser entityRef complet, pas l'affichage ni le
   suffixe seul. Nouvelle Resource pour actif validé seulement ; conserver
   owner/System/labels, aucun changement de boot order basé sur une
   observation. Lien NetBox natif Backstage en périmètre privé.
2. **NetBox** : clé = instance + type d'objet (dcim.device,
   virtualization.virtualmachine…) + ID API. MAC, IP DHCP, hostname et
   numéro de série corroborés, pas clés globales. Rapprocher existant avant
   POST ; VM → Device natif ; pas de Device pour chaque conteneur éphémère.
   Réutiliser sourceType/sourceId/entityRef/evidence de identity-map.json :
   étendre sa **projection OWNER privée** après revue consommateurs H17,
   pas un nouveau schéma public. Les custom fields précédemment proposés
   sont différés : seulement si la jointure native ne suffit pas, et
   documentés comme locaux, jamais comme un standard.
3. **Runtime** : Docker read-only inspect sur NAS avec labels natifs +
   label V2 existant, sans Env, secrets ni montage socket ; VM middleware
   et Device approuvé ; Pod assigné à Node via UID + VM confirmée.
   OTel service instance/host ID = observations contextualisées, pas
   identités physiques universelles. Workstation : inventorier services
   réels sans démarrer poste/workloads ; cloud : provider/instance attestés
   séparément. N'ajouter les chaînes actives qu'après preuve, notamment HAOS
   et Ollama ; préserver les identités de services.
4. **Scanopy** (v0.19.5 déclaré) : [API](https://scanopy.net/docs/api/)
   GET hôtes ; clé source = instance/site/ID, MAC/IP/VLAN et preuve datée.
   Réutiliser la découverte planifiée, pas de nouveau scan.
5. **ntopng** : [API REST v2 officielle](https://www.ntop.org/guides/ntopng/api/rest/)
   hôtes/interfaces/flux ; vérifier version/édition/droits effectifs.
   Le Compose capture br0 en host mode : un switch sans mirroring peut
   masquer les flux d'autres appareils. Absence d'hôte/flux ≠ DOWN.
   Exporter seulement preuve et métadonnées agrégées nécessaires ; pas de
   PCAP, contenu, DNS privé ou flux détaillé public. Pas d'activation SPAN,
   SNMP ou nouveaux scans pour cette étude.
6. **HAOS** : [collecteur privé](iot-network-inventory.md), domaines
   hue, roborock, samsungtv ajoutés aux précédents. Option --domain pour
   domaine exact de la balance validé ; aucune mesure ni inférence de
   protocole depuis l'intégration. Pas de copie des registres bruts, ni
   d'enregistrement sans revue.

Preuve : identifiant natif dans son périmètre, association approuvée au full
entityRef, observation horodatée, source et révision ; utiliser les
conventions d'évidence H17, pas un nouveau format. Stopper sur ambiguïté,
version/droits incohérents, donnée périmée ou ressource inconnue. Un même
actif vu par plusieurs sources garde une seule identité NetBox/V2. Aucun
DELETE/déclassement sur absence ou veille, aucune auto-fusion approximative.

## 5. Recette et protections

Séquence opérateur dans [H18/H19](../roadmap-homeassistant-integrations.md)
et [H17](h17-catalog-runtime-acceptance.md), pas de nouveau Hxx. Démarrer par
API privées HTTPS vérifiées NetBox/Scanopy/ntopng et les deux hôtes physiques ;
ensuite HAOS/Flexom et autres actifs. Une fois les preuves reçues, étendre
les liaisons V2 puis consolider FastAPI OWNER et Site : public agrégé,
détails et liens privés ; préserver deny anonyme H17 et révision cohérente.
NetBox déclaré LAN HTTP reste bloqué pour API authentifiée tant que transport
privé vérifié absent, sans nouvelle exposition.

- Device/VM corrects avec ID NetBox, modèles/types confirmés et provenance ;
  aucun doublon entre Scanopy, DHCP, ntopng, HAOS et registres physiques.
- Prouver **Compose → Docker → TrueNAS**, **service workstation → workstation**,
  **HAOS → VM → TrueNAS**, puis **Pod → Node → VM → hôte**, sans supposer
  que Talos disabled tourne.
- Après recette H19, component:default/homeassistant garde son ref, placement
  HAOS remplace celui de l'App legacy arrêtée ; même principe pour workloads
  déplacés, readback après reboot ; aucune mutation alarme, chauffage, TV
  ou aspirateur.
- Rejouer le plan : zéro changement métier non demandé, zéro faux IP,
  zéro fusion de deux actifs. Tester refus TLS/droits/source ambiguë,
  restaurer le lot pilote. KPI : assets rapprochés / actifs distincts revus,
  provenance fraîche, placements physiques observés / services de ce
  périmètre, ambiguïtés et sources manquantes. Ne pas compter les entités
  HA ou containers comme matériels.
- H13 : contrôles NIST/CIS/CTEM liés à entityRef et ID NetBox approuvés,
  périmètre scannable ; ne pas inventer CPE/firmware, vulnérabilité ou
  impact en cas de donnée manquante.

**4 Resource ajoutées, audit déclaratif, corrélation des reçus natifs et
export HAOS TESTED hors ligne** ; aucun reçu réel reçu/exécuté. API live,
identités NetBox, placement physique vérifié, mutations NetBox, projection
OWNER et corrélation des consommateurs = PLANNED/NOT_RUN.
