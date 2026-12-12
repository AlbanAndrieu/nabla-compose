# H18 — Inventaire privé réseau et IoT : NetBox + Scanopy + HAOS

Décision du 02/12/2026 : **réutiliser les outils existants**, pas de nouvelle
CMDB, pas d'achat radio ni de réappairage par défaut. Ce runbook est la recette
technique de l'[étude H18/H19](../roadmap-homeassistant-integrations.md).
Aucun inventaire réel n'a été lu ni écrit depuis Codex distant.
**Le catalogue Backstage V2 est le référentiel principal de consolidation**
(identités et relations), NetBox l'autorité native DCIM/IPAM. Voir
[conventions et placement physique V2](catalog-v2-physical-inventory.md).

## 1. Ownership et état des offres existantes

| Source | Fait vérifié dans le dépôt | Responsabilité |
| --- | --- | --- |
| [NetBox](../../apps/netbox/compose.yml) | App déclarée active, image `v4.7-5.1.1`, dernier RUNNING documenté le 21/11 ; HTTP LAN déclaré | Source de vérité des actifs matériels, VMs, interfaces, adresses et réseaux autorisés |
| [Scanopy](../../apps/scanopy/compose.yml) | Serveur et daemon épinglés `v0.19.5`, URL HTTPS interne, PostgreSQL partagé | Observations réseau (hôtes IP, MAC, topologie, services) ; jamais décision d'ownership |
| HAOS | VM fraîche préparée H19 ; runtime NOT_VERIFIED | Registre des dispositifs radio et passerelles, intégrations, observation domotique |
| [ntopng](../../apps/ntopng/compose.yml) / [Pi-hole](../../apps/pihole/compose.yml) | Configurations existantes | Flux et DNS observés, indices complémentaires ; pas une preuve d'identité durable |
| [Wazuh](../../apps/wazuh/compose.yml) | Déclaré dans le dépôt ; agents et couverture à vérifier | Observations des endpoints compatibles ; pas de déploiement d'agent sur interrupteur, passerelle ou HAOS |
| Backstage V2 / `x-nabla` | Déclaration et jointure H17 | Point d’entrée canonique des services **et ressources** liées, entityRef et placement ; pas un objet par entité HA |
| OCS Inventory NG | Seulement planifié dans l'[architecture sécurité](../security-tooling-control-architecture.md) | Différé : pas requis pour cet inventaire |

Un matériel présent dans Scanopy ne doit pas être créé dans NetBox sans
rapprochement, et le même objet ne doit pas être recréé par HAOS.

```mermaid
flowchart TD
    S[Scanopy: hôtes IP et topologie] --> R[Rapprochement privé et plan]
    H[HAOS: périphériques et passerelles radio] --> R
    O[Pi-hole / ntopng / baux DHCP: indices] -.-> R
    M[NetBox: actifs déjà référencés] --> R
    R --> V[Revue de l'opérateur]
    V --> N[NetBox: création ou mise à jour ciblée]
    N --> B[Backstage V2 H17: identités et placement]
    B --> C[CTEM H13: inventaire et exposition]
```

## 2. Modèle NetBox, sans inventer d'adresses

| Objet source | Représentation cible | Preuve préalable |
| --- | --- | --- |
| Freebox, R7000, switch, AP, passerelle Flexom ou centrale IP si confirmée | `dcim.device`, rôle et type exact, interfaces, IPAM si observée | MAC stable et site/segment concordants, modèle ; accepter DHCP |
| VM HAOS | `virtualization.virtualmachine`, interface et IP | VM/UUID TrueNAS, bridge et bail réels ; ne pas créer un doublon de l'App Home Assistant |
| Sonoff et USB300 uniquement si présent | Matériel physique ou composant de l'hôte selon rôle ; relation au NAS/VM ; passthrough exclusif | USB VID:PID **et** identité de l'instance vérifiée ; VID:PID seul non unique |
| Volet, thermostat, interrupteur, relais, capteur radio | `dcim.device` physique si modèle/identité confirmés ; pas d'IP fictive, pas de rack obligatoire | Périphérique HA unique ou inventaire manuel ; fabricant/modèle à confirmer avant création |
| Philips Hue Bridge/appareils, Roborock, balance, Samsung TV Tizen | Device IP ou non IP selon référence et preuve ; Tizen = OS | Intégration HA compatible, Scanopy/ntopng et inventaire matériel ; aucune donnée de poids, médias, pièce ou map aspirateur |
| Entités HA (position, température, batterie, etc.) | Pas d'objet NetBox pour chaque entité ; relation au périphérique existant | Aucun état domotique exporté |
| Alarme et ses détecteurs | Actifs physiques manuellement vérifiés, indépendants du pilotage HA | Modèle réel, pas de commande arm/disarm, pas de pont spéculatif |

Réutiliser les champs et relations **natifs** NetBox : Manufacturer,
DeviceType, Device, Role, Interface, MAC, IPAM, VM/Device, Module, Site,
et Device Type Library pour les modèles exacts. Lier le NetBox ID à
l'entityRef canonique dans la projection privée de l'identity-map V2.
Les custom fields initialement envisagés sont différés : seulement si
la jointure native ne suffit pas, et documentés comme conventions locales.
Ne pas ajouter d'adresse postale, pièces d'habitation, firmware supposé
ou CVE déduite d'un champ imprécis.

Identité : ID local NetBox existant en priorité, lien manuel validé
Scanopy/HA, puis clé source stable. L'identifiant `ha:<scope>:<id>` est
propre à une installation HA ; il n'est pas l'identité physique universelle.
Après une réinstallation, ne jamais créer un deuxième actif sur seul nouvel
ID ou seul nom. Un MAC aléatoire, IP DHCP, IP partagée, VID:PID ou modèle seul
ne suffit pas. Ambiguïté => revue, pas de fusion automatique. Les observations
périmées restent STALE/NOT_VERIFIED ; aucun DELETE ou déclassement automatique
sur absence d'observation.

## 3. Premier collecteur HAOS (offline TESTED)

Une fois l'onboarding terminé et Overkiz ajouté, dans HAOS Terminal & SSH
(uniquement accès Web via Ingress), copier
[`export-haos-iot-inventory.sh`](../../scripts/homeassistant/export-haos-iot-inventory.sh)
dans `/config`. Utiliser un scope stable par installation, non nominatif :

```bash
bash /config/export-haos-iot-inventory.sh --scope haos-fresh --check
# Option explicite : nouveau fichier privé mode 0600, jamais écrasé.
bash /config/export-haos-iot-inventory.sh --scope haos-fresh \
  --output "/config/iot-inventory-$(date -u +%Y%m%dT%H%M%SZ).json"
```

Le contrôle lit localement les registres HA en lecture seule et affiche
uniquement des compteurs. L'export est une projection à schéma versionné
des périphériques associés à ZHA, EnOcean natif, Overkiz, MQTT, Hue,
Roborock et Samsung Smart TV :
clé opaque HA, relation `via_device_id`, domaines d'intégration,
fabricant/modèle/firmware lorsqu'ils existent. Ne contient ni tokens, ni
données de connexion, ni noms d'entités/pièces, ni MAC/radio ID/numéro de
série ni états. Le scope ne doit pas contenir un nom ni une adresse.
Pour une balance connectée, confirmer la référence et le domaine réel
dans HA, puis ajouter l'option --domain avec le domaine confirmé (répétable) ;
aucune mesure de poids/état, ni information de santé. Ne pas choisir un
domaine au hasard. Hue/Roborock/Samsung TV gardent protocole inconnu tant
que le modèle et la connectivité ne sont pas établis.
Le fichier reste **privé**, transporté uniquement par voie d'administration
autorisée ; stockage protégé sur NAS, pas Git, pas rapports publics.

Limites : format interne `.storage` non garanti stable (validation, refus
si schéma invalide) ; périphériques sans Device Registry et intégrations
non sélectionnées (dont NodOcean tant que son domaine n'est pas validé)
requièrent une revue manuelle. Overkiz/MQTT ne déterminent pas le protocole
radio ; classer `unknown` jusqu'à preuve. Pas de preuve de fonctionnement
ni de disponibilité live. Ne pas importer automatiquement le manifeste :
toutes les lignes restent `REVIEW_REQUIRED`.

## 4. Contrat API du pilote (à implémenter après preuves LAN)

- NetBox : [REST API](https://netbox.readthedocs.io/en/stable/integrations/rest-api/),
  [Device](https://netbox.readthedocs.io/en/stable/models/dcim/device/),
  [custom fields](https://netbox.readthedocs.io/en/feature/customization/custom-fields/).
  Lire `/api/dcim/devices/`, `/api/virtualization/virtual-machines/`,
  `/api/ipam/ip-addresses/`, interfaces/prefixes et `/api/extras/custom-fields/`.
  Vérifier la version exacte, les champs et les droits dans la documentation
  OpenAPI de l'instance. L'image déclarée n'établit pas le patch réel ;
  vérifier notamment le correctif des tokens créés en arrière-plan dans les
  [notes 4.7](https://netbox.readthedocs.io/en/feature/release-notes/version-4.7/)
  avant émission de jeton. L'HTTP LAN actuellement déclaré **ne convient pas
  à un token** : d'abord HTTPS privé avec CA vérifiée, sans nouvelle route
  publique (H04/H09), ou transport privé authentifié équivalent.
- Scanopy : [API](https://scanopy.net/docs/api/), `GET /api/v1/hosts`
  (filtrer le site, pagination), récupérer les services/interfaces via les
  routes exposées par la version effectivement installée. Les docs courantes
  décrivent 0.20.x, l'API pré-1.0 peut changer ; ne pas coder les écritures
  d'après une version différente. Réutiliser le scan planifié existant, ne
  pas déclencher de scan actif supplémentaire ou couvrir un réseau tiers.
- Jetons lecture seule distincts par outil/site ; écriture NetBox séparée,
  limitée aux objets du site/lot approuvés et aux champs gérés. Contrat
  Vaultwarden et cache `root:root 0600` sous
  `/mnt/cpool/secrets/runtime/<service>/` ; aucun token dans argv, Git,
  logs ou réponses. TLS vérifié, aucun redirect/proxy implicite, timeouts,
  pagination/caps anti-boucle, refus 401/403/429/schéma inattendu ;
  `DENIED` n'est pas `DOWN`.
- Plan déterministe `CREATE_CANDIDATE`, `UPDATE_CANDIDATE`, `MATCHED`,
  `REVIEW_REQUIRED`, `STALE`. Comparer les identités avant mutation,
  suggérer uniquement les champs observés et conserver les champs owner.
  Dry-run par défaut. Après approbation explicite du diff et sauvegarde
  vérifiée : POST/PATCH ciblés, un actif pilote IP et un actif radio non
  critique ; second passage = zéro changement métier. Conserver IDs NetBox
  et pré-images privées pour rollback du lot ; aucun DELETE automatisé.
- Éviter la double attribution de VM, gateway et dispositifs. Ajouter une
  planification quotidienne **lecture seule** après recette, seule écriture
  sur liste approuvée ; ne pas automatiser l'alarme, le chauffage ou les
  volets. L'exécution du collecteur réseau et des mutations NetBox reste
  NOT_RUN à ce jour.

## 5. Alignement CTEM

- [CIS Controls v8.1, Control 1](https://www.cisecurity.org/controls/cis-controls-navigator) :
  inventaire maintenu y compris IoT (1.1), anomalies d'actifs (1.2),
  découverte active (1.3), corroboration DHCP/passive (1.4/1.5).
- [NIST CSF 2.0](https://csrc.nist.gov/projects/cybersecurity-framework/filters) :
  ID.AM-01 (hardware/IoT), ID.AM-02 (services), ID.AM-03 (communications),
  ID.AM-05 (criticité), ID.AM-08 (cycle de vie).
- H13 : distinguer IP managée, radio non directement scannable et gateway ;
  corréler preuves CTEM au NetBox ID et, s'il existe, à l'entityRef
  Backstage V2. Pas de scans SSH/TLS/Nuclei sur une cible radio sans IP,
  ni de commande sur équipements domotiques. Les écarts d'inventaire
  sont des anomalies à examiner, pas automatiquement des vulnérabilités.
- KPI privés : actifs approuvés / actifs distincts revus, provenance fraîche,
  protocoles inconnus, doublons/ambiguïtés en attente et écart découvertes
  réseau/IoT. Objectif recette : pilote 2/2 rapproché, zéro doublon, zéro
  mutation non autorisée ; couverture complète à mesurer par périmètre et
  jamais annoncée avant inventaire réel.

La séquence et les gates restent dans [H18/H19](../roadmap-homeassistant-integrations.md)
et le [portefeuille](../roadmap-portfolio.md).


## 6. Réservations R7000 — rapprochement des sources (11/12/2026)

Le relevé propriétaire contient 27 lignes (4 Talos IaC et 23 lignes
privées), mais 26 IP distinctes : deux MAC sont déclarées sur la même IP
TrueNAS. Conserver les deux lignes privées et les placer en revue, sans
choisir la MAC de la carte physique ou du bridge sur la seule base du
nom. Vérifier les interfaces et la MAC du bridge depuis TrueNAS avant
de modifier la réservation. Les 25 autres lignes restent contrôlables.
Une réservation ne prouve ni disponibilité, ni statut actif.

Le script existant `scripts/talos/r7000-dhcp-reservations.py` accepte
désormais `reconcile` (hors ligne). Pour chaque outil, l'opérateur prépare
une copie **normalisée** TSV propriétaire 0600, en-tête `name<TAB>ip<TAB>mac`,
avec une clé locale unique par ligne, et les IP/MAC constatées sur le LAN.
Ce format intermédiaire n'est pas présenté comme un export natif NetBox,
Scanopy ou ntopng. Ne pas fournir une IP ou une MAC supposée.

```bash
umask 077
python3 scripts/talos/r7000-dhcp-reservations.py reconcile \
  --netbox "$HOME/.config/nabla/netbox-observed.tsv" \
  --scanopy "$HOME/.config/nabla/scanopy-observed.tsv" \
  --ntopng "$HOME/.config/nabla/ntopng-observed.tsv" \
  --output "$HOME/.config/nabla/r7000-reconciliation.json"
```

Omettre toute source indisponible : NOT_RUN. PAIR_MATCH signifie uniquement
couple IP/MAC concordant ; NOT_OBSERVED ne signifie pas DOWN.
REVIEW_REQUIRED bloque la validation des lignes ambiguës, y compris si
une source observe la même MAC sur une autre IP. Aucun POST/PATCH/DELETE,
aucune connexion ni token requis par le rapprochement. Le rapport reste
privé, non écrasable, sans publication GitHub. Les exports doivent être
datés, revus par l'opérateur et restreints au LAN ; le TSV v1 ne prouve
pas leur fraîcheur ou leur provenance. Le retour 0 du rapprochement
signifie seulement absence de conflit détecté, pas réception des sources.

NetBox reste l'autorité DCIM/IPAM : revoir les Device/VM et interfaces
existantes avant toute création (HAOS est une VM, TrueNAS peut avoir
plusieurs interfaces). Scanopy conserve ses découvertes, ntopng ses
observations de trafic sur br0 ; pas de création fictive d'hôtes dans
ces outils, pas de nouveau scan. Le catalogue Backstage V2 reste canonique
pour les identités et relations ; jointure par ID natif et entityRef
approuvés, jamais par ressemblance de nom. Le collecteur API, les IDs,
le rapprochement OWNER V2 et les mutations NetBox restent NOT_RUN.


## 7. Transport et preuves communes

Le check R7000 utilise les handlers Basic/Digest standard de Python,
sur l'URL LAN exacte déclarée, sans proxy système ni redirection, avec
taille de réponse bornée. HTTP 401 reste UNVERIFIED : un firmware
utilisant un formulaire/session propriétaire peut nécessiter un autre
adaptateur. HTTP local reste non chiffré, jamais utilisable via WAN.
Ne pas transmettre le mot de passe à une URL alternative. La réception
sur le firmware réel reste NOT_RUN.

Les preuves R7000, Traefik et CTEM utilisent désormais les primitives
`nabla_ops.private_io` : lecture propriétaire bornée sans lien, écriture
exclusive 0600 et publication du fichier complet. Le répertoire parent
doit rester sous contrôle opérateur ; les validations métier restent
dans les adaptateurs. Aucun nouveau daemon. Voir
[mutualisation OSS](../architecture/opensource-reuse.md).
