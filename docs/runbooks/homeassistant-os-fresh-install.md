# H19 — installation neuve HAOS sur TrueNAS 26

Décision du 02/12/2026 : **pas de migration**. Cible `haos` : 2 vCPU,
4096 MiB, UEFI (Secure Boot désactivé pour HAOS), VirtIO, bridge LAN existant
`br0`, DHCP, nouveau zvol `cpool/haos-disk0` (64 Gio réservés). VM créée
arrêtée, puis démarrée sans overcommit ; autostart après observation RUNNING.
Le service conserve l'identité Backstage existante après réception.
Le recorder part de zéro (SQLite HAOS par défaut). Ne jamais importer ni
monter `/mnt/cpool/ha`, les secrets, la base PostgreSQL ou un ancien backup
dans le nouveau HAOS. Les anciennes données et Apps sont conservées arrêtées.

## 1. Image signée — workstation (pas d'installation d'outils sur TrueNAS)

Depuis le checkout exact de la branche H18/H19, avec Python >=3.11, curl et
une version maintenue de Cosign déjà installés :

```bash
python3 scripts/truenas/deploy-homeassistant-os.py --prepare-image ./haos-18.4
```

La commande vérifie `SHA256SUMS.sigstore.json` contre l'identité exacte du
workflow release HAOS 18.4 (`build.yaml@refs/tags/18.4`, OIDC GitHub Actions)
puis la somme de l'asset OVA. Source :
[release 18.4](https://github.com/home-assistant/operating-system/releases/tag/18.4),
[workflow de signature](https://github.com/home-assistant/operating-system/blob/18.4/.github/workflows/build.yaml).
La release 18.5 est spécifique aux Raspberry Pi/Yellow ; la page
[installation officielle KVM](https://www.home-assistant.io/installation/alternative/)
pointe au 02/12 vers 18.4. Ne pas prendre `latest` aveuglément.

Copier **uniquement** `haos_ova-18.4.qcow2.xz` dans un emplacement NAS
autorisé (par exemple `/mnt/cpool/haos_ova-18.4.qcow2.xz`), et noter la
valeur SHA256 vérifiée via un canal de confiance. La copie du fichier et de
son hash seuls ne constitue pas une preuve de signature ; la vérifier sur
le poste. Ne pas désactiver Cosign ou TLS en cas d'erreur.

## 2. NAS — préflight et apply

Depuis le checkout versionné sur TrueNAS :

```bash
read -r -p 'SHA256 vérifié sur la workstation : ' HAOS_SHA256
HAOS_IMAGE=/mnt/cpool/haos_ova-18.4.qcow2.xz
sudo python3 scripts/truenas/deploy-homeassistant-os.py --check \
  --image "$HAOS_IMAGE" --sha256 "$HAOS_SHA256"
sudo env NABLA_RUNTIME_CHANGE_APPROVED=yes \
  python3 scripts/truenas/deploy-homeassistant-os.py --apply \
  --image "$HAOS_IMAGE" --sha256 "$HAOS_SHA256"
sudo python3 scripts/truenas/deploy-homeassistant-os.py --check
```

`--check` est read-only, indique aussi les états des deux anciennes Apps.
L'apply vérifie une copie privée de l'image avant toute écriture middleware.
Sur TrueNAS 26, `pool.dataset.create` puis le job `vm.device.convert`
importent l'image **uniquement dans le zvol créé au cours de cette exécution**.
Ensuite `vm.create` et `vm.device.create` attachent le disque et la NIC
avant l'arrêt des Apps `home-assistant`/`homeassistant` éventuellement
RUNNING. Le démarrage refuse moins de 6 Gio disponibles après leur arrêt.
Pas de `dd`, de destruction, de modification réseau ou d'overcommit.
Une autre VM, un zvol orphelin/préexistant ou une configuration incohérente
bloquent l'opération. Après une erreur, inspecter les jobs TrueNAS avant
de relancer : ne pas effacer un zvol, ne pas réimporter un disque utilisé.
En cas de timeout de conversion, le répertoire privé de staging est conservé.
Un apply sur une VM complète ne réimporte jamais l'image.

API vérifiée dans la branche TrueNAS 26.0.0-BETA.3, schémas
`api/v26_0_0/{vm,vm_device,pool_dataset}.py` et middleware
`plugins/vm/vm_devices.py`. Tester le schéma/runtime effectif sur le NAS ;
l'exécution distante reste NOT_RUN.

## 3. Première configuration et radios (aucun restore)

1. Ouvrir `http://homeassistant.local:8123` (ou l'adresse DHCP réelle de la
   VM). Choisir une **nouvelle installation**, compte administrateur unique,
   authentification forte, backups HAOS chiffrés et export vers stockage NAS
   privé ; ne pas choisir Restore backup.
2. D’abord tester Flexom selon § 3.1. Si nécessaire, examiner les clés existantes depuis le NAS par `lsusb` ; filtrer les
   valeurs VID:PID, jamais les numéros de série dans les preuves publiques.
   Pas de dongle EnOcean relevé au 22/11 ; Sonoff Zigbee existant. Ne pas
   attribuer automatiquement un périphérique non identifié.
3. Ajouter un USB exclusivement à la VM, après identification de son VID:PID
   unique (remplacer les exemples **par les vrais IDs relevés**) :

   ```bash
   sudo env NABLA_RUNTIME_CHANGE_APPROVED=yes \
     python3 scripts/truenas/deploy-homeassistant-os.py --park
   read -r -p 'VID:PID exact de la clé : ' HAOS_USB
   sudo python3 scripts/truenas/deploy-homeassistant-os.py --check --usb "$HAOS_USB"
   sudo env NABLA_RUNTIME_CHANGE_APPROVED=yes \
     python3 scripts/truenas/deploy-homeassistant-os.py --apply --usb "$HAOS_USB"
   ```

   Option `--usb` répétable pour deux clés distinctes ; vérification TrueNAS
   de l'unicité et des autres VM au départ, puis disponibilité après arrêt
   des Apps. Ne pas partager un dongle avec un autre processus/VM/HA.
   Après reboot VM et NAS, vérifier USB dans Paramètres > Système > Matériel.
4. Configurer ZHA si nécessaire (pas de restauration de l'ancien réseau
   demandée, donc réappairage éventuel uniquement avec accord et appareil
   identifié). Pour EnOcean, choisir **une** intégration par dongle :
   [NodOcean for HA](https://github.com/eHomeLabs/NodOcean-for-HA) (MIT)
   après revue de release et du support exact des produits ; ou
   [EnOcean natif](https://www.home-assistant.io/integrations/enocean/).
   H18 : lecture seule d'un capteur et d'un volet d'abord, alarme intacte.
5. Conserver les App anciennes STOPPED ; ne pas rejouer le runbook Compose
   ni une ancienne liste de restauration de services. Si nécessaire
   `--park` désactive autostart et arrête gracieusement la VM, sans redémarrer
   les Apps. Aucun rollback de données requis pour la décision actuelle.

### 3.1 Flexom d'abord : conserver les appairages (H18)

Après l'onboarding neuf, réutiliser la passerelle existante, sans achat ni
réinitialisation. Home Assistant propose
[Overkiz / Bouygues Flexom](https://www.home-assistant.io/integrations/overkiz/)
via cloud ; Flexom n'est pas listée parmi les passerelles supportées en local.
Le matériel radio intégré ne garantit pas que tous les équipements EnOcean
sont exposés dans l'API opérateur.

Depuis un poste autorisé sur le LAN de la passerelle (pas depuis Codex distant) :

```bash
bash scripts/truenas/diagnose-homeassistant-overkiz.sh --discover
read -r -p 'IPv4 privée confirmée de Flexom (baux DHCP du routeur) : ' FLEXOM_IP
bash scripts/truenas/diagnose-homeassistant-overkiz.sh --host "$FLEXOM_IP"
```

La découverte mDNS ne sélectionne aucun équipement automatiquement ; une
annonce absente n'établit pas une panne. Le second appel teste uniquement
l'adresse confirmée et les ports 80/443/8443, sans authentification. Une
réponse HTTP 200/401/403 donne `LOCAL_API_CANDIDATE`, pas une preuve
d'authentification ni de support Flexom. Un indice de certificat ne prouve
pas son authenticité. Aucun port Internet ne doit être ouvert.
Si, et seulement si, le constructeur permet de créer un token local pour ce
modèle, matérialiser celui-ci via Vaultwarden dans
`/mnt/cpool/secrets/runtime/homeassistant/overkiz.env` (root:root 0600,
`OVERKIZ_TOKEN`) ; configurer à part le CA constructeur vérifié et le nom du
certificat. Ajouter explicitement `--inventory` au second appel avec
`NABLA_OVERKIZ_CA_FILE` et `NABLA_OVERKIZ_TLS_NAME` configurés sur ce poste.
Seul un GET d'inventaire HTTP 200 sur TLS vérifié avec un corps JSON valide
donne `AUTHENTICATED_INVENTORY`. Le token n'est ni lu ni transmis par défaut.
Même cette preuve ne garantit pas que le flow HA local supporte Flexom.

**Dans HAOS :** Paramètres > Appareils et services > Ajouter une intégration >
Overkiz > Bouygues Flexom (cloud). Saisir les identifiants Flexom directement
dans HA, pas dans Git, une commande shell ou une conversation. Ne pas
sélectionner un autre opérateur sauf si le compte lui appartient réellement.
Pas d'édition de `.storage`, ni de flow API non documenté. Observer d'abord
un capteur EnOcean existant et l'état d'un volet io ; identifier les dispositifs
non exposés, sans les réappairer et sans action sur l'alarme. Si la connexion
échoue, distinguer compte refusé, service indisponible et modèle non pris
en charge avant d'envisager une autre passerelle.

Le nanoCUL FTDI/CC1101 ([ASIN B09PKDW9P4](https://www.amazon.fr/dp/B09PKDW9P4))
n'est pas l'équivalent d'un USB300 : interface CUL différente de l'ESP3 attendu
par EnOcean/NodOcean. Aucun achat pour ce pilote.

### 3.2 Contrôle reproductible de la configuration dans HAOS

Dans Paramètres > Apps, installer l'app officielle Terminal & SSH
(`core_ssh`) avec accès Web via Ingress ; ne pas publier de port SSH.
Voir [CLI HA](https://github.com/home-assistant/cli) et la
[documentation HAOS](https://www.home-assistant.io/common-tasks/os/).
Copier uniquement le script versionné
[scripts/homeassistant/check-haos-configuration.sh](../../scripts/homeassistant/check-haos-configuration.sh)
dans `/config/check-haos-configuration.sh` (via l'app File editor ou un
transfert privé autorisé ; pas de téléchargement suivi d'exécution aveugle).
Dans le terminal HAOS, pas sur l'hôte TrueNAS :

```bash
bash /config/check-haos-configuration.sh --check --validate-config
# Après l'ajout d'Overkiz :
bash /config/check-haos-configuration.sh --check --expect-overkiz
```

Le script vérifie OS/Supervisor/Core, santé/support Supervisor, validation
Core facultative, puis compte les entrées et entités actives des domaines
`overkiz`, `enocean`, `zha`, `mqtt`. Une entrée enregistrée n'est pas une
preuve de connexion ni de lecture radio. Aucune valeur ni ID d'entité ne
sort, aucune configuration n'est réécrite, aucun Core redémarré. Configurer
les sauvegardes chiffrées et vérifier leur restauration isolée dans HA avant
d'activer des automatisations ou des apps tierces. Pas de MQTT, HACS ou
NodOcean à installer tant qu'Overkiz n'a pas été évalué.

### 3.3 Inventaire réseau et IoT (H18)

Après configuration Flexom, exécuter le [collecteur HAOS privé](iot-network-inventory.md)
et rapprocher les périphériques radio avec les hôtes IP déjà observés dans
Scanopy et les actifs existants NetBox. Aucun import de l'ancien HA, aucune
création automatique d'actif ou de fausse IP.

## 4. Recette et intégration au catalogue

- `--check`, VM RUNNING, autostart, les deux anciens IDs STOPPED/ABSENT ;
  LAN réel, UI et Supervisor, état après reboot ; confirmer qu'aucune
  automatisation double n'est active et que le passage USB persiste.
- Réserver l'adresse DHCP sur le routeur après constat ; tester port 8123
  depuis LAN. Ne jamais exposer directement le port WAN ou une interface VNC.
- Une fois la cible joignable, basculer le tunnel/ingress **privé** existant
  et ses `trusted_proxies`, les sondes Gatus/FastAPI et la provenance
  Backstage V2 existante `component:default/homeassistant` en un lot
  coordonné H17. Ne pas déclarer une seconde identité ni inventer d'IP.
  Le catalogue actuel décrit encore l'observation de l'App native.
- Proxy inverse (tunnel `ha.albandrieu.com` → `172.17.0.19:8123` depuis le
  22/12) : sans `trusted_proxies`, HA répond 400 à toute requête portant
  `X-Forwarded-For`. Depuis HA 2026.8 ce réglage vit dans `.storage/http`
  (un bloc `http:` en YAML est ignoré) ; il est porté par le script versionné,
  root sur TrueNAS, avec l'id ou le nom libvirt courant de la VM
  (`virsh -c 'qemu+unix:///system?socket=/run/truenas_libvirt/libvirt-sock' list`) :

  ```bash
  ssh truenas 'sudo -n python3 - --domain <vm>' < scripts/truenas/set-haos-http-port.py          # check, code 1 si écart
  ssh truenas 'sudo -n python3 - --domain <vm> --apply' < scripts/truenas/set-haos-http-port.py  # arrête puis relance Core
  ```

  Recette : `https://ha.albandrieu.com/manifest.json` avec le jeton de service
  Cloudflare Access du moniteur (`nabla/prod/fastapisample`) répond 200.
- Configurer sauvegardes HAOS et intégrer le nouveau zvol à la politique ZFS
  après confirmation de l'ownership ; tester restauration vers une instance
  isolée. Aucun backup de l'ancienne base importé.
