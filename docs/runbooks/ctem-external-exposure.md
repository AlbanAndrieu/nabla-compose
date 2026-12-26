# Runbook CTEM — installation, exécution, réception

Décision : [ADR 0004](../adr/0004-ctem.md). Le workflow existant
`external-attack-surface.yml` est le point d'entrée outside-in. Toute
mesure requiert périmètre, date, révision, scanner et conclusion.
Aucune des opérations runtime décrites ci-dessous n'a été exécutée
dans cette contribution API-only.

## 1. Campagnes externes et intégration

Dans [External attack surface](https://github.com/AlbanAndrieu/nabla-compose/actions/workflows/external-attack-surface.yml),
après fusion et validation du workflow :
- `mail` : audit DNS natif et job indépendant checkdmarc 6.0.3 / Nuclei DNS (templates épinglés SPF et DMARC, DKIM uniquement sur sélecteurs renseignés) ; compléter la liste depuis les zones Cloudflare réellement possédées et confirmer les fournisseurs. Pas de découverte par dictionnaire de sélecteurs ni de données TXT publiées.

  Le collecteur privé de la preuve checkdmarc sélectionne le dernier
  run `master` planifié/manuel (jamais un succès ancien) ; il accepte
  désormais un workflow global en échec **uniquement si le job
  `Independent DNS mail policy evidence (checkdmarc and Nuclei)` est
  explicitement `completed/success` dans ce même run et si son artefact
  unique passe la validation JSON privée. Une violation SPF/DMARC peut donc
  rester rouge tout en produisant des données exploitables. Un job mail
  incomplet/échoué, un artefact absent ou un rapport périmé restent refusés.
- `nuclei` : HTTP borné, corpus YAML complet épinglé par SHA Git (`573b82acea30711be3ecfbbb472ec8ad7734c895`),
  vérification du nombre de templates avant scan et résultats minimisés ; les alias et IP
  directes nécessitent `confirm_wan=true`, une valeur `wan_ipv4` publique
  valide et une nouvelle confirmation de propriété. L'ancienne adresse
  pfSense n'est plus utilisée automatiquement. Les alias `@wan` restent
  exclus des campagnes hebdomadaires sans IP manuelle approuvée.
- `network` : Nmap sur une liste de ports connus, puis naabu 2.7.0
  (binaire vérifié par SHA-256) sur les 65 535 ports TCP du WAN, en
  connect scan à 150 paquets/s. `public-wan-ports.json` ne garde que les
  ports, cotés par service : base de données, Docker, Redis, SMB, RDP ou
  Ollama `critical` ; SSH, LDAPS, accès distant Freebox `high` ; port
  inconnu `medium` ; 80/443 attendus `info`. Sans WAN confirmé, le
  résultat est NOT_RUN_OR_INCOMPLETE ; les observations TLS de base et
  HEAD restent utiles.
- `exposure` (aussi hebdomadaire) :
  - retire.js 6.1.2 (lockfile `scripts/security/retire/`) sur les scripts
    chargés par les pages publiques revues. Une page qui redirige vers un
    autre hôte (login Cloudflare Access) est `REDIRECTED_OFF_HOST`, une
    réponse 429/403 du WAF reste une erreur d'outil : dans les deux cas la
    page n'est pas auditée, ce n'est pas un zéro. Une exception acceptée va
    dans `config/security/retire-exclusions.json` avec une date `until` et
    une raison ; expirée, elle n'est plus appliquée et apparaît en erreur.
  - CNAME orphelins : subfinder 2.17.0 (sources passives) liste les noms
    des 20 domaines, `check-dangling-cnames.py` signale une chaîne CNAME
    qui finit en NXDOMAIN, puis Nuclei `-tags takeover` reconnaît les
    services tiers réclamables. Dépôt public : le résumé et l'artefact ne
    portent que des comptes, le job échoue (`SUBDOMAIN_TAKEOVER_RISK`) si un
    compte est non nul. Les noms se récupèrent sur la workstation :

    ```bash
    subfinder -dL <(jq -r '.domains[].name' config/security/public-mail-domains.json) -silent > /tmp/names.txt
    python3 scripts/security/check-dangling-cnames.py /tmp/names.txt \
      --output /tmp/cname-counts.json --private-output ~/ctem-dangling-cnames.json
    ```
- `tls` : testssl.sh sur noms HTTPS publics connus, protocole, ciphers,
  préférences, certificat et forward secrecy. Pin de la branche stable 3.2
  au commit adf4dd45ed5a1a0e29097b747cbfc43d7b193821 ; mise à jour revue.
  Le JSON public ne conserve que IDs/sévérités, pas les données brutes.
  pqcscan 0.8.0 (SHA-256 vérifié, `config/security/crypto-tool-versions.json`)
  teste ensuite l'échange de clés post-quantique ou hybride
  (`X25519MLKEM768`) des mêmes frontends. `public-pqc-scan.json` ne garde
  ni IP ni texte d'erreur.
  L'étape « Rate TLS and post-quantum evidence » (`rate-public-crypto.py`)
  fusionne les deux preuves et classe chaque frontend ; le job échoue sur
  un `CRITICAL`.

  | Contrôle | Sévérité | Source |
  | --- | --- | --- |
  | `tls-legacy-protocol` (SSLv2/3, TLS 1.0/1.1 offerts) | CRITICAL | socle |
  | `tls-64bit-block-cipher` (3DES/IDEA) | CRITICAL | socle (SWEET32) |
  | `cert-weak-signature` (SHA-1/MD5), `cert-key-too-short` (RSA < 2048, DSA) | CRITICAL | socle |
  | `tls-no-pqc-kex` : aucun échange hybride ML-KEM | HIGH | avis ANSSI 18/12/2026 |
  | `cert-key-below-anssi` : clé < RSA-3072 ou < courbe 384 bits | MEDIUM | avis ANSSI |
  | `tls-group-below-anssi` : aucun groupe ≥ 384 bits ni hybride ML-KEM | MEDIUM | avis ANSSI |
  | `tls13-not-offered` : pas de TLS 1.3, donc pas d'hybridation possible | MEDIUM | avis ANSSI |
  | `tls-pqc-transitional` : `X25519MLKEM768`/`SecP256r1MLKEM768` seuls | INFO | accepté transitoirement |

  L'[avis ANSSI du 18/12/2026](https://cyber.gouv.fr/actualites/courbes-elliptiques-et-transition-post-quantique/)
  demande un échange de clés hybride post-quantique dès que possible sur
  les services exposés, des courbes d'au moins 384 bits et RSA d'au moins
  3072 bits ; seul `SecP384r1MLKEM1024` le satisfait pleinement (`pq-hybrid`).
  testssl 3.2 ne sonde pas les groupes ML-KEM : un hybride vu par pqcscan
  lève `tls-group-below-anssi`. Ces écarts restent HIGH/MEDIUM tant que le
  socle ne les impose pas.

  SSH (LAN, `run-lan-ssh-audit.py`) est noté contre
  `config/security/ssh-crypto-standards.txt` (BSI TR-02102-4 2026-01,
  ANSSI DAT-NT-007, RFC 9142, avis ANSSI 2026-12) : ce qu'un standard
  rejette est un constat (kex SHA-1, `ssh-rsa`, `ssh-dss`, `hmac-sha1`, MD5,
  64 bits et RC4 = CRITICAL ; CBC = MEDIUM), sans ML-KEM hybride
  (`mlkem768x25519-sha256`) = HIGH, `sntrup761` ne comptant plus ; kex ou
  clés d'hôte toutes sous 384 bits/RSA-3072 = MEDIUM. Les verdicts propres
  d'ssh-audit ne sont pas utilisés.
- `all` : déclenchement manuel groupé; pas un gate de chaque PR.

Conserver Nmap XML, rapports TLS et Nuclei complets dans un coffre local
chiffré quand une analyse détaillée est nécessaire. Pour un certificat
non validé, distinguer expiration, SAN/hostname, chaîne, timeout et
frontend CDN/origine. Comparer SSL Labs (soumission manuelle uniquement,
désactiver la publication du résultat), SSLyze et testssl; SSLCheck n'est
pas configuré sans identification de l'outil exact. La note A/A+ n'est
pas une preuve de conformité FIPS. Ne pas scanner l'origine d'un CDN
en déduisant une IP mutualisée d'une réponse DNS.

### Double perspective — TrueNAS LAN vs Amass actif extérieur

- **Depuis TrueNAS** : `run-ctem-amass-truenas.sh --run` interroge
  les domaines déclarés et historise les relations d'actifs dans le
  PostgreSQL commun `assetdb`. La résolution peut refléter le split DNS
  LAN ; ce constat **ne prouve pas** l'exposition publique.
- **Depuis GitHub Actions** : `External attack surface (homelab)`,
  `workflow_dispatch`, profil `discovery-active`,
  `confirm_active_discovery=true`. L'énumération Amass est **active**,
  `-rigid -p 80,443`, sans bruteforce et sans accès PostgreSQL
  TrueNAS. La base Amass externe est éphémère ; seuls les **compteurs**
  et l'horodatage, mode, périmètre, `vantage=external-github-hosted`
  et `catalogRevision` vont dans l'artifact
  `public-amass-summary-<run_id>` (rétention 7 jours). Le profil
  `discovery` reste passif et `all` ne lance pas d'actif par défaut.
- Comparer les **comptes** entre les deux observateurs, avec prudence :
  les environnements DNS, délais d'exécution et périmètres évoluent.
  Le dédoublonnage **nominatif** entre observations exige un transfert
  chiffré vers TrueNAS (à faire) : les noms externes ne sont pas publiés.
  Ni GitHub Actions ni les runners ne doivent accéder à `assetdb`
  en direct. Les fournisseurs CDN doivent autoriser la reconnaissance
  active sur leurs points de présence.

### Comparaison LAN/Internet — collecte privée de l'artefact externe

Après un profil GitHub Actions `discovery-active` **approuvé**, récupérer
son `run_id` depuis l'onglet Actions. Le nouveau client
`scripts/security/pull-ctem-amass-artifact.py` réutilise la GitHub App
existante, avec droit `Actions:read` sur `AlbanAndrieu/nabla-compose`.
Il refuse une run hors `master`, un événement non manuel, une exécution
échouée/incomplète ou âgée de plus de sept jours. Il vérifie le SHA de
provenance, l'identité `external-github-hosted`, `scan_mode=active`
et l'absence de liste nominative dans l'artefact. Il ne crée ni
token supplémentaire, ni route publique, ni connexion PostgreSQL depuis
GitHub.

```bash
cd /mnt/cpool/compose/nabla-compose
python3 scripts/security/pull-ctem-amass-artifact.py --check
# Remplacer 123456789 par l'ID de la run discovery-active approuvée
sudo env CTEM_EXTERNAL_AMASS_PULL_APPROVED=YES \
  python3 scripts/security/pull-ctem-amass-artifact.py --pull --run-id 123456789

# Les deux sources restent en local, avec permissions root 0600.
sudo python3 scripts/security/compare-ctem-amass-vantages.py \
  --internal /mnt/cpool/nabla-ops/reports/ctem/amass/summary-latest.json \
  --external /mnt/cpool/nabla-ops/reports/ctem/amass/external/amass-active-123456789.json \
  --output /mnt/cpool/nabla-ops/reports/ctem/amass/vantage-comparison-123456789.json
```

Le comparateur est **fail-closed** : versions, mode, scope exact,
révisions V2, statuts complets, horodatages frais et décalage
maximal de sept jours sont contrôlés avant toute conclusion.
Il émet `SAME_COUNTS_NOT_SAME_ASSETS` ou
`COUNT_DIFFERENCE_REVIEW` (pas `DOWN` ni une vulnérabilité).
Ces compteurs ne révèlent **pas** les FQDN présents dans un seul des
deux inventaires ; il faut un dispositif de transfert chiffré de
l'inventaire externe pour établir des différences nominatives.
**Ne jamais envoyer les données nominatives via un artifact public.**

Le JSON de comparaison, toujours privé 0600, se consulte avec :
`sudo jq '{status,rows,semantics}' /mnt/cpool/nabla-ops/reports/ctem/amass/vantage-comparison-123456789.json`.
Un dashboard exposé sur Traefik ou Cloudflare n'est pas créé.

### Publication contrôlée vers `/media/www` (workstation)

La racine `/mnt/cpool/nabla-ops/reports/ctem/amass` contient des FQDN et des
correspondances Backstage V2 privés : **elle ne doit pas être exportée
par NFS ni liée directement à Apache**. Le partage `/mnt/cpool/www`
est, lui, un export NFS déjà déclaré pour la workstation. Le code
`scripts/security/publish-ctem-web-summary.py` **ne copie jamais un
fichier privé**. Il reconstruit un JSON et un HTML *dépersonnalisés*
à partir de nombres, catégories de conformité et date seulement.

| Emplacement | Sensibilité | Exposition |
| --- | --- | --- |
| TrueNAS `/mnt/cpool/nabla-ops/reports/ctem/amass` | Secret interne (0600) | TrueNAS uniquement |
| TrueNAS `/mnt/cpool/www/reports/ctem` | Agrégats expurgés | Partage NFS `www` existant |
| Workstation `/media/www/reports/ctem` | Même export NFS, pas une deuxième copie | Lecture directe NFS |
| Workstation `/var/www/reports/ctem` | Copie locale validée | Apache `Alias /reports`, sous contrôle d'accès |

Le script refuse un scan incomplet, un mauvais mode/vantage, un
`catalogRevision` incohérent, une portée différente des domaines
canoniques, les sommes incohérentes et une source mondiale ou
symlinkée. Il écrit uniquement `amass-summary.json` et
`index.html` **sans FQDN, sans IP, sans `entityRef`**, jamais
`candidates-*.json`, `ctem-amass-*.html` ni les logs.
Le dossier `www` doit être un dataset ZFS *déjà monté* : aucun
fallback dans le système TrueNAS.

```bash
# Sur TrueNAS après premier scan actif réussi :
python3 scripts/security/publish-ctem-web-summary.py --check

# Publication des agrégats sur le partage NFS existant (opt-in)
sudo env CTEM_WEB_PUBLISH_APPROVED=YES \
  python3 scripts/security/publish-ctem-web-summary.py --apply
```

Pour la publication après la campagne hebdomadaire, ajouter
`NABLA_CRON_CTEM_WEB_ENABLED=true` à la tâche `scripts/cron.sh`
**déjà existante** ; ce flag reste désactivé par défaut et n'active
ni Amass ni le transfert de lui-même. Ne jamais ajouter le dossier
privé à `sharing.nfs` ou au DocumentRoot.

**Apache n'utilise pas le dossier NFS**. Le playbook
`ansible-workstation/playbooks/security-scans.yml` installe le
miroir *optionnel* `/opt/script/publish-ctem-web-mirror.py` ; cette
commande valide les clés JSON du fichier reçu puis régénère le HTML
local sur `/var/www/reports/ctem` :

```bash
# Sur la workstation, utilisateur ordinaire (pas sudo)
python3 /opt/script/publish-ctem-web-mirror.py --check
CTEM_WORKSTATION_MIRROR_APPROVED=YES \
  python3 /opt/script/publish-ctem-web-mirror.py --apply
```

Le module `nabla-lan-only.conf` de la PR workstation #39 sert
`http://<workstation>:8087/reports/ctem/` **uniquement au LAN** ;
un tunnel public ne doit pas obtenir accès sur la seule présence d'un
en-tête `Cf-Access-Jwt-Assertion`. Une vérification cryptographique
du jeton Access, ou un mécanisme équivalent, serait nécessaire pour
une publication hors LAN. Ne pas créer de timer supplémentaire avant
validation des ACL NFS et Apache.

**Réception Apache/NFS du 21/11 :** les deux `findmnt -T` fournis par
l'opérateur prouvent le montage NFSv4.2 `/media/www` sur
`nabla:/mnt/cpool/www`. Les liens symboliques des sites historiques
`/var/www/nabla-site-apache` et `/var/www/nabla-site-bababou`
continuent donc à dépendre du NFS. Cela ne démontre **pas** le déploiement
du miroir CTEM local : `apache2ctl -S` ne montre que les VirtualHosts
80 et 8082, sans listener 8087 visible. `getfacl` sur le
`public` historique révèle `group::rwx` pour `www-data` :
il faut réviser les droits d'écriture avant de considérer cette
racine comme une source web durcie. Le déploiement de l'Alias
`/reports`, du listener LAN 8087 et de la copie locale demeure
`NOT_VERIFIED`. Voir
[runbook commun workstation/TrueNAS](workstation-truenas-report-sharing-and-honeypot.md).

### CTEM Honeypot — source de preuves de trafic (21/11)

La découverte Amass inventorie les surfaces, tandis que le honeypot
observe les **requêtes effectives** depuis un autre point de mesure.
Ces deux catégories d'évidence ne doivent pas être fusionnées en
vulnérabilités ou en personnes identifiées.

- Service LAN `172.17.0.24:31090/healthz` = `ok` selon le propriétaire ;
  nom `login.albandrieu.com` non résolu après suppression du record A
  périmé. CNAME Tunnel attendu sous OpenTofu, non appliqué ici.
- Traefik `honeypot-public` (GET) /
  `honeypot-login-attempt` (POST), CrowdSec AppSec et quotas sont
  **CODED, NOT_DEPLOYED**. Le switch Tunnel reste false.
- Les tentatives `POST /login` reçoivent 403 côté Apache et
  aucun identifiant n'est stocké. Le scénario CrowdSec de 5 POST
  regroupés par IP est **versionné mais non monté** ; revue en
  simulation avant tout ban.
- `scripts/security/summarize-honeypot-traefik.py` fournit un
  compteur agrégé privé (méthode, chemin allowlisté, classe de
  réponse, visiteurs réseau distincts), **sans IP, User-Agent,
  query string, cookies, JWT, body ou FQDN découvert** ; seules
  les entrées Traefik du honeypot dont le pair TCP appartient au
  réseau cloudflared déclaré sont admises. `/healthz` ne compte pas.
  Ne pas confondre `unique_source_count` et personnes physiques.
- Conserver les logs bruts sous contrôle d'accès sur TrueNAS ; pas
  d'export nominatif vers la workstation `/reports`, GitHub,
  DefectDojo sans triage ou la page publique du site.

**Recette :** publier d'abord le CNAME avec l'App Tunnel direct,
valider HTTP 200 `/healthz` depuis l'extérieur, ensuite déployer
le routeur Traefik et tester source IP, TLS/SNI et AppSec sans
`-k`, puis seulement proposer la bascule.
[Procédure détaillée](../../apps/honeypot/README.md).

### Visualisation privée des actifs Amass

Le runner TrueNAS produit après scan **achevé** :

- `summary-<UTC>.json` et `summary-latest.json` : statut, agrégats
  par domaine, catégories de réconciliation, révision Backstage et vantage ;
- `candidates-<UTC>.json` : FQDN, statut, correspondance exacte
  `entityRef` (privé 0600) ;
- **`ctem-amass-<UTC>.html`** : tableau de bord autonome (couverture,
  statut V2, liste filtrable par recherche navigateur), HTML échappé,
  sans CDN, script tiers, télémétrie ou serveur HTTP.
  Ce fichier **doit rester local** et inaccessible depuis Internet.

Le fichier HTML n'est créé que si le scan est complet, si le rapport
`candidates` correspond au `summary` et si la révision V2 est
valide. Son contenu n'est **pas une analyse de vulnérabilités**.
On peut ouvrir une **copie privée** dans un navigateur de workstation
de confiance après un transfert SSH/SFTP authentifié :
ne pas exposer le dossier via Traefik, Cloudflare Tunnel, n8n ou nginx.
Les graphiques Amass natifs `viz` nécessitent en outre l'installation
de la CLI v5 et son accès contrôlé au graphe PostgreSQL ; aucun portail
Amass web public n'est créé.

### TrueNAS — Amass actif + PostgreSQL commun + Cron existant (21/11/2026)

**Décision opérateur :** exécuter Amass **actif** sur TrueNAS (DNS, TLS,
HTTP limités aux ports 80/443) ; réutiliser la **même instance PostgreSQL**
TrueNAS, le **cron horaire existant** (`scripts/cron.sh`) et le collecteur
DefectDojo existant. Aucun nouvel App Postgres/Neo4j, aucune interface WAN,
aucun `git clone` upstream sur l'appliance. Le projet officiel
[`amass-docker-compose`](https://github.com/owasp-amass/amass-docker-compose)
fournit une stack multi-services ; elle n'est pas installée telle quelle ici.

- Identités : `assetdb` (une **nouvelle base au sein du serveur PostgreSQL
  existant**, pas une seconde instance) et rôle strict `amass`. Extension
  `pg_trgm` uniquement dans cette base ; état applicatif Amass persistant.
- Sortie opérationnelle : `/mnt/cpool/nabla-ops/reports/ctem/amass` (répertoire root 0700,
  `candidates-<UTC>.json` privé 0600, `summary-<UTC>.json` et
  `summary-latest.json`, eux aussi privés) ; table
  `assetdb.ctem.scan_reports` pour reçus JSON **expurgés**, SHA-256 et révision
  V2, sans aucun hostname découvert.
- Publication : le cron horaire **envoie déjà un compte rendu par e-mail**
  à l'opérateur ; pour CTEM, uniquement `status`, compteur agrégé et erreur.
  Les détails sont consultables **localement**, jamais dans GitHub Actions,
  FastAPI public, n8n webhook public ni DefectDojo sans triage.
- Active boundary : domaines explicitement revus dans
  `config/security/public-mail-domains.json` ; `-active -rigid -p 80,443`,
  sans brute force, altération, plages IP, scanning WAN direct. **Amass actif
  peut contacter des infrastructures CDN/tiers** derrière un hostname :
  valider les autorisations et règles du fournisseur avant lancement. Le
  réseau Docker bridge n'est pas une politique d'egress.
- Secret PostgreSQL `root:root 0600` hors dépôt, jamais en argument CLI :
  `/mnt/cpool/secrets/runtime/ctem-amass/.env.secrets` avec
  `AMASS_DB_USER=amass`, `AMASS_DB_NAME=assetdb`,
  `AMASS_DB_HOST=172.17.0.24`, `AMASS_DB_PASSWORD=<secret>`.
  La configuration YAML éphémère d'Amass **ne contient aucun URI ni
  mot de passe**. La CLI v5 lit les variables `AMASS_DB_*` directement
  depuis l'environnement restreint du processus, comme prévu par
  [la documentation officielle](https://owasp-amass.github.io/docs/configuration/#environment-variables-for-engine-and-database).
  Le lanceur impose également `PGSSLMODE=verify-full` et
  `PGSSLROOTCERT=/pg-ca/ca.crt` (pilote PostgreSQL), à valider sur
  l'appliance avant d'accepter la connexion, le SAN et la CA du serveur.
  CA montée depuis `/mnt/cpool/secrets/runtime/postgres/tls/ca.crt`.
  Aucune valeur réelle de secret ne figure dans ce runbook.

Procédure après fusion, checkout propre et provisioning du secret via
Vaultwarden (pas d'installation `apt` sur TrueNAS) :

```bash
cd /mnt/cpool/compose/nabla-compose
sudo install -d -o root -g root -m 0700 /mnt/cpool/ctem/amass \
  /mnt/cpool/ctem/amass/bin
sudo python3 scripts/security/prepare-nabla-ops-reports.py --apply

# Le binaire v5.1.3 est vérifié par SHA-256. Son installateur l'exécute
# brièvement sur l'hôte ; variante stricte : préparer dans une VM amd64.
sudo bash scripts/security/install-pinned-amass.sh \
  /mnt/cpool/ctem/amass/bin/amass
sudo docker pull python:3.13-slim

# Vérifier d'abord le serveur Postgres existant (aucune mutation)
sudo bash scripts/truenas/bootstrap-ctem-amass-db.sh --check
# Muter uniquement le rôle/base Amass après revue et secret 0600
sudo env CTEM_AMASS_DB_APPROVED=YES \
  bash scripts/truenas/bootstrap-ctem-amass-db.sh --apply

sudo docker compose -f config/security/ctem/amass-job.compose.yml \
  --profile manual config --quiet
bash scripts/security/run-ctem-amass-truenas.sh --check

# PREMIER SMOKE actif approuvé ; sortie nominative jamais dans les logs
sudo env CTEM_AMASS_ACTIVE_APPROVED=YES CTEM_REPORT_STORE_APPROVED=YES \
  bash scripts/security/run-ctem-amass-truenas.sh --run

# Preuves : aucun candidat n'est imprimé
sudo ls -l /mnt/cpool/nabla-ops/reports/ctem/amass/
sudo jq '{scan_mode,status,counts,catalogReconciliation}' \
  /mnt/cpool/nabla-ops/reports/ctem/amass/summary-latest.json
```

**Cron intégré** : le job TrueNAS horaire existant (ID 6 dans le dernier
relevé documenté, à revérifier) continue d'appeler `scripts/cron.sh`.
Aucun second `cronjob.create`. La fonction `run_weekly_ctem_amass`
s'exécute uniquement **dimanche à 05:00** heure de l'appliance, si le
checkout `master` a été synchronisé et si
`NABLA_CRON_CTEM_AMASS_ENABLED=true`. Elle reste **opt-in** : pour
activer, ajouter cette variable à la tâche Cron horaire déjà enregistrée,
après un smoke concluant, et vérifier via `midclt call cronjob.query`.
La commande lance `sudo -n` ; les permissions sudoers réelles doivent
autoriser ce chemin précis, sinon `NOT_RUN` avec erreur explicite.
Le verrou `flock` empêche les chevauchements. Les résumés sont persistés
dans PostgreSQL (approval d'écriture bornée à ce flux) et le mail Cron.
Ne pas transformer l'absence de relevé en statut DOWN.

**Résultats externes/checkdmarc** : le workflow GitHub
`external-attack-surface.yml` utilise `checkdmarc==6.0.3`,
`-f json` pour le JSON natif temporaire (SPF, DMARC, MX, TLS-RPT,
MTA-STS, DNSSEC), puis `run-public-mail-deep.py` construit
`public-mail-deep.json`, uniquement les validations et politiques
autorisées. Cet artifact est conservé **7 jours** dans GitHub Actions.

**Nouveau collecteur GitHub App (CODED, non déployé)** :
`scripts/security/pull-ctem-mail-artifact.py` utilise l'installation
GitHub App déjà utilisée pour les imports DefectDojo, en permission
`Actions:read` sur `nabla-compose`. Il sélectionne **uniquement la
dernière** run `master` réussie du workflow
`external-attack-surface.yml` (schedule ou workflow_dispatch),
strictement âgée de 7 jours au maximum. Une run plus récente en échec
empêche de rejouer un succès ancien. Le fichier ZIP doit contenir
**exactement** `public-mail-deep.json` ; son contenu est vérifié avec
le même validateur de portée et de minimisation que l'insertion PostgreSQL.
Aucun token GitHub App n'est transmis au stockage externe de l'artifact.
`/mnt/cpool/nabla-ops/reports/ctem/amass/mail/` conserve le JSON brut *déjà
minimisé* en `root:root 0600`, dans un sous-répertoire 0700.
La base PostgreSQL partagée reçoit le reçu expurgé
`assetdb.ctem.scan_reports`, idempotent par SHA-256.

```bash
# Aucun réseau, token ou écriture en --check
python3 scripts/security/pull-ctem-mail-artifact.py --check

# Pull + vérification du dernier artifact autorisé, sans mutation PostgreSQL
sudo env CTEM_MAIL_PULL_APPROVED=YES \
  python3 scripts/security/pull-ctem-mail-artifact.py --pull

# Pull + dépôt privé + UPSERT dans PostgreSQL partagé
sudo env CTEM_MAIL_PULL_APPROVED=YES CTEM_REPORT_STORE_APPROVED=YES \
  python3 scripts/security/pull-ctem-mail-artifact.py --store
```

Le cron horaire **déjà existant** déclenche ce collecteur seulement le
**lundi à 08:00**, si `NABLA_CRON_CTEM_MAIL_ENABLED=true` est activé
dans sa propre configuration, après vérification du secret GitHub App,
des ACL root et du connecteur SQL. Le fichier GitHub reste soumis à
sa rétention de 7 jours ; la copie privée et le reçu PostgreSQL
persistent indépendamment. Le pipeline de collecte ne crée aucun
DefectDojo Test, ne réimporte aucun scan et ne publie rien sur le WAN.

En secours, un import interne manuel d'un fichier déjà récupéré est
préparé par :

```bash
python3 scripts/security/store-ctem-summary.py \
  --kind checkdmarc --input /chemin-prive/public-mail-deep.json --check
sudo env CTEM_REPORT_STORE_APPROVED=YES \
  python3 scripts/security/store-ctem-summary.py \
  --kind checkdmarc --input /chemin-prive/public-mail-deep.json --apply
```

Le validateur rejette les champs DNS non minimisés ; les rapports complets
ne sont **pas** téléversés vers un dépôt public. La récupération GitHub
App et son insertion PostgreSQL sont désormais **CODED**, mais leur
réception TrueNAS, le dernier artifact réel et le déclenchement Cron
restent **NOT_RUN**. L'intégration éventuelle à l'outbox de notifications
FastAPI/Slack est un travail distinct, non nécessaire à la persistance.

**DefectDojo** : il n'existe pas de parser `checkdmarc` natif prouvé dans
notre configuration actuelle. Une revue explicite du résultat expurgé
permet de préparer des *findings* SPF/DMARC via le format
`Generic Findings Import` (produit logique `ctem-mail`, engagement
privé **à identifier**, IDs de déduplication stables, `verified=false`).
Ce n'est ni une importation de tout l'inventaire Amass ni un import
automatique des rapports non concluants :

```bash
python3 scripts/security/project-ctem-mail-findings.py \
  --input /chemin-prive/public-mail-deep.json \
  --output /chemin-prive/ctem-mail-findings.json --reviewed

DEFECTDOJO_SERVICE_ID=ctem-mail \
DEFECTDOJO_SCAN_TYPE='Generic Findings Import' \
DEFECTDOJO_ENGAGEMENT_ID=<identifiant-existant> \
  bash scripts/security/import-scan-defectdojo.sh \
  --check /chemin-prive/ctem-mail-findings.json
# --apply uniquement après validation parser, RBAC, token et déduplication.
```

Pour les résultats **Nuclei**, le parser DefectDojo natif `Nuclei Scan`
est disponible, mais l'allowlist et les preuves ont leurs contraintes
propres. Les noms Amass et les échecs d'exécution restent des **observations**
Backstage/CTEM, et non des Findings DefectDojo.

**Statut** : CODED, CI ciblée à vérifier, installation TrueNAS/PG,
premier scan actif, collecte du rapport GitHub, import DefectDojo et
contrôles WAN : **NOT_RUN**.

### Amass — inventaire passif, pas un scanner de vulnérabilités

Le profil manuel `discovery` utilise Amass v5.1.3 (archive Linux amd64
vérifiée par SHA-256 publié dans la release). Le moteur v5 utilise
127.0.0.1:4000 : ne pas le lancer sur la workstation LiteLLM, ni partager
le réseau hôte TrueNAS. Le runner GitHub éphémère ou une VM dédiée suffit.
Aucun port entrant, aucun secret fournisseur, aucune connexion à Neo4j
Security. Le profil GitHub passif est limité aux apices du fichier
`config/security/public-mail-domains.json` (20 domaines déclarés au 21/11, à réviser avant active);
`-rigid` interdit d'élargir le scope, sans brute force ni mode actif.
Le job est borné; une interruption ou un export vide reste INCOMPLETE.

Pour récupérer les noms, exécuter sur une **VM de confiance dédiée** :

```bash
umask 077
mkdir -p "$HOME/ctem-private"
bash scripts/security/install-pinned-amass.sh "$HOME/ctem-private/amass"
python3 scripts/security/run-amass-inventory.py \
  --amass "$HOME/ctem-private/amass" \
  --output "$HOME/ctem-private/amass-summary.json" \
  --private-output "$HOME/ctem-private/amass-candidates.json"
```

Utiliser des noms de rapports datés pour les runs suivants (écriture
exclusive). GitHub ne reçoit que compteurs, version, scope et statut;
les candidats détaillés restent dans le coffre de la VM. Comparer chaque
nom aux zones DNS Cloudflare réellement contrôlées puis à Backstage.
Ni port scan de l'IP résolue d'un CDN, ni extension automatique de la
liste de cibles, ni mutation de catalogue. Accepter le premier run manuel
avant d'ajouter une cadence hebdomadaire et un transfert privé.

#### Préflight de conformité déclarative (sans Amass)

Avant un scan ou pour un contrôle PR hors LAN :

```bash
python3 -m unittest tests.test_ctem_catalog_policy -v
python3 scripts/security/audit-ctem-catalog-policy.py
# Option : rapport public agrégé, sans nom, fichier créé exclusivement
python3 scripts/security/audit-ctem-catalog-policy.py --output /tmp/ctem-policy-counts.json
# VM de confiance uniquement : détails privés 0600
# python3 scripts/security/audit-ctem-catalog-policy.py --private-output /chemin-prive/ctem-conflicts.json
```

Exit code `0` : **aucune contradiction LAN-only dans le périmètre déclaré**, pas une attestation d'absence de route WAN ; `3` : conflit déclaratif ou catalogue/scope invalide. Ce contrôle appelle uniquement la jointure V2 exacte de `run-amass-inventory.py`, sans démarrer Amass, DNS ou HTTP. Le JSON public ne contient ni hostname, ni `entityRef`, ni valeur de secret. Le rapport nominatif est refusé dans GitHub Actions. Les scripts `--output` refusent d'écraser les fichiers existants, choisir un nom neuf pour chaque exécution.

Historique : au début du 21/11, `ollama-gpu.albandrieu.com` était déclaré public dans les sources et le généré V2, contrairement à `LAN_ONLY_NAMES`. La PR #431 a corrigé la source `catalog/catalog-info.yaml`, nettoyé le catalogue de présentation et **régénéré les quatre artefacts V2** (révision du généré : `sha256:8b9cfdd8a14666e42dcdd764edb314bfde85012086ab8f92cb814087b6c5b339`). Le contrôle déclaratif est maintenant **bloquant dans la CI CTEM**. Cela ne prouve toujours pas l'absence de route WAN : effectuer séparément un inventaire Cloudflare DNS/Tunnel/Access et des sondes externes négatives avant réception.

#### Rapprochement avec Backstage V2

Le job Amass joint les noms découverts **en mémoire** aux hostnames exacts de
`catalog/generated/entities.json` (`x-nabla.exposure.hostnames`, `entityRef`,
`visibility`, `access.required`, et annotation `github.com/project-slug`).
Aucune expansion de wildcard, correspondance par préfixe ou déduction depuis
le nom du service. Un projet GitHub non renseigné reste inconnu ; le slug
déclaré peut être le dépôt de déploiement et non le code de l'application.

Le JSON public contient `catalogRevision`, compteurs par classification et
nombre de conflits LAN-only, jamais les noms candidats, les références
d'entité ou le graphe. L'export privé ajoute les correspondances et leur
intention (pas de backend, token ou corps HTTP). Une correspondance ambiguë,
un nom absent, un hostname LAN-only ou une intention non publique nécessite
une revue ; la découverte passive seule ne prouve pas une exposition.
La politique LAN-only réutilise `LAN_ONLY_NAMES` du contrôle HEAD existant,
et signale les déclarations publiques contradictoires même si Amass ne les
retrouve pas. Un catalogue invalide ou une découverte incomplète ne permet
pas de conclure à zéro écart. Aucun élargissement du scope ni import automatique.

La réception du catalogue reste distincte : régénérer les artefacts V2 à
partir des sources après les changements Ollama, vérifier leur cohérence
de révision et compléter les annotations GitHub manquantes à la source
lorsque l'attribution est établie. Ne pas modifier le JSON généré à la main.

**DefectDojo :** ne pas importer les noms Amass comme vulnérabilités.
Une exposition inattendue doit être vérifiée et triée, puis un finding
qualifié issu de Nuclei ou d'un contrôle d'exposition validé peut rejoindre
un Test stable du produit CTEM via le collecteur privé
`scripts/security/import-scan-defectdojo.sh`.
Le parseur, le mapping de produit/engagement et la déduplication doivent
être confirmés avant d'élargir l'allowlist. La policy de Compose n'autorise
pas encore Nuclei pour ce producteur; aucune exception globale ni import
automatique n'est ajouté. Préserver `close_old_findings=false` tant que
la couverture est partielle. L'inventaire et les écarts non confirmés
restent des observations Backstage/CTEM, pas des findings DefectDojo.

La présence de `/wp-login.php` et `/wp-admin/` dans les contrôles HEAD
est une détection de résidu : WordPress a été retiré du dépôt le 5/11
([historique](2026-11-04-probe-remediation.md)). Aucun WordPress actif
n'est présumé et aucune réinstallation n'est prévue.

### Messagerie

`config/security/public-mail-domains.json` recense désormais 20 domaines
issus du catalogue de zones, avec `mail_use` différencié (`sending`,
`unverified`, `no-mail`) et des sélecteurs DKIM renseignés quand connus.
Ce périmètre est une déclaration d'autorité, pas une vérification dynamique
de leur exposition ni un droit de sonder des IP CDN non détenues. Ajouter domaines d'envoi, domaines
de stationnement et sous-domaines de messagerie explicitement.
Vérifier les sélecteurs DKIM depuis chaque fournisseur, pas par liste
devinée. Pour contrôle approfondi, sur runner extérieur de confiance :

```bash
umask 077
python3 -m venv /tmp/ctem-mail
/tmp/ctem-mail/bin/pip install 'checkdmarc==6.0.3'
/tmp/ctem-mail/bin/checkdmarc albandrieu.com albanandrieu.com bababou.com \
  --skip-tls -f json -o /tmp/ctem-mail-private.json
```

Le rapport checkdmarc (SPF lookup limit, DMARC, MX/STARTTLS, MTA-STS,
TLS-RPT, DNSSEC selon version) peut comporter TXT et adresses : ne pas
publier son JSON brut. Nuclei DNS `spf-limit-lookup` et les détections SPF/DMARC sont des signaux
complémentaires, pas un substitut au validateur ni à DKIM. Collecter
`rua` avec parsedmarc dans un premier temps, puis définir p/sp=reject
après contrôle d'alignement. Aucun changement DNS mail automatique.

### LiteLLM et Ollama — LAN uniquement

Retrait des routes Cloudflare Ollama et Ollama GPU ; le bind TrueNAS
est limité à l'adresse LAN déclarée. Vérifier cette adresse après
changement de routeur. Examiner les routes, NAT, UPnP, Cloudflare,
workstation et règles Docker/Traefik; un bind LAN n'est pas une preuve
d'absence de redirection WAN. LiteLLM était déjà déclaré LAN-only.

Appliquer via le circuit Terraform Cloudflare existant, **plan avant apply**.
Si les deux CNAME sont déjà dans l'état `tunnel[...]`, supprimer les routes
doit produire leur destruction dans le plan. Sinon recueillir les IDs live
et suivre le workflow existant adopt/retire dans
[README Cloudflare](../../terraform/cloudflare/README.md). Ne pas importer
une deuxième fois un ID déjà dans l'état. Vérifier aussi les éventuelles
routes workstation indépendantes. Après apply, refaire les contrôles
HEAD publics; LAN et dépendances locales doivent continuer à fonctionner.
Régénérer les sorties Backstage/consommateurs depuis les sources après
coordination avec la PR #416; ne pas publier d'artefacts désynchronisés.

## 2. Cartography et Neo4j Security

Réutiliser `apps/neo4j/compose.yml` et `apps/cartography/compose.yml`;
Neo4j doit être authentifié, dataset persistant, uniquement LAN/intranet.
Les deux services étaient déclarés planned. Déployer Neo4j par le circuit
TrueNAS Apps versionné existant après contrôle du secret, des datasets,
de la mémoire et des ports. Vérifier que Neo4j répond et valider la connexion
avant de lancer la première ingestion.

Cartography est un **job one-shot**, pas un daemon à démarrer sans provider.
Une fois l'identité fournisseur dédiée lecture seule et les variables
`NEO4J_PASSWORD` / `GITHUB_CONFIG` matérialisées dans son fichier runtime
privé, utiliser depuis l'hôte autorisé :

```bash
cd /mnt/cpool/compose/nabla-compose
sudo docker compose -f apps/cartography/compose.yml --profile manual config --quiet
sudo docker compose -f apps/cartography/compose.yml --profile manual run --rm cartography \
  --selected-modules github --neo4j-uri bolt://neo4j-security:7687 \
  --neo4j-user neo4j --neo4j-password-env-var NEO4J_PASSWORD \
  --github-config-env-var GITHUB_CONFIG
```

Confirmer les options avec `--help` sur l'image réelle et l'identité GitHub
dédiée. Ne pas lancer tous les modules ni monter un kubeconfig admin.
Accepter seulement après une synchronisation terminée, graphe non vide,
scope vérifié et absence de secret dans les logs. Ajouter la cadence
ensuite; paramètres de GitHub selon [Cartography CLI](https://docs.cartography.dev/usage/cli.html).

## 3. Prowler — pilote Azure borné et privé

Ne pas redéployer l'ancien `compose.prowler.yml` (API/UI/MCP). Le job
`config/security/ctem/prowler.compose.yml` utilise une seule instance CLI
éphémère sur TrueNAS : 1 CPU, 1 Gio RAM, pas de ports, Docker socket,
base ou publication Cloud. La sortie OCSF native est conservée en privé.
Le pilote GitHub du dépôt FastAPI reste séparé (provider et engagement
distincts), sans double scan ni double import.

Avant réception, faire vérifier à l'opérateur l'identité dédiée en lecture
seule, le tenant personnel et l'abonnement exact, les consentements Graph
strictement nécessaires, sans rôle administrateur. Matérialiser les trois
champs `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_CLIENT_SECRET` depuis
Vaultwarden dans le fichier existant
`/mnt/cpool/secrets/runtime/prowler/.env.secrets` root:root 0600,
sans autre variable. Le format du pilote accepte des valeurs simples,
sans interpolation ni guillemets. Aucune identité CI plan/apply réutilisée.
Préparer le dossier privé root:root 0700 sur le dataset ZFS existant,
vérifier le digest du tag 5.50.0 après pull et l'approuver explicitement.
Ne pas créer de dataset ou changer ses ACL automatiquement.

```bash
python3 scripts/security/run-ctem-prowler-azure.py --check
# Sur TrueNAS uniquement après approbation du scope, du digest et du secret.
sudo env CTEM_PROWLER_AZURE_APPROVED=YES \
  python3 scripts/security/run-ctem-prowler-azure.py --run \
  --tenant-id "$REVIEWED_TENANT_ID" \
  --subscription-id "$REVIEWED_SUBSCRIPTION_ID" \
  --image-digest "$REVIEWED_PROWLER_DIGEST"
```

Le runner refuse le mode distant, l'absence de scope/digest, les chemins
non privés, le chevauchement de deux scans Prowler et une mémoire
`MemAvailable` inférieure à 3 Gio (1 Gio pour le job et 2 Gio de marge ;
seuil de pilote à ajuster sur mesures). Le conteneur ne tire aucune image
et dispose d'un répertoire de sortie neuf isolé (UID image 1000, parent
root 0700). Durée maximale 20 minutes, arrêt du seul conteneur du job
en cas de timeout. Aucune sortie brute dans le journal Cron.
Exit 3 de Prowler correspond à des checks FAIL, non à une erreur de
transport ; le rapport OCSF doit être non vide, cohérent avec le code de
sortie et les IDs de tenant/abonnement. Le reçu privé SHA-256 est
`OBSERVED_NOT_CERTIFIED`, `coverage_verified=false`, `findings=null`.
Il ne prouve ni couverture RBAC/Graph ni traitement DefectDojo.
En cas de refus, ne pas recycler un ancien résultat ; conserver les
fichiers du run non réceptionné en privé.

Après un premier rapport revu, vérifier la déduplication et le parser
DefectDojo pour OCSF Azure avant de brancher au cron TrueNAS existant
(opt-in, hors pic Amass et sauvegarde ; pas de second ordonnanceur).
Les permissions et le contexte Kubernetes/Talos ainsi que M365/Entra
restent distincts : aucun kubeconfig administrateur, pas de déploiement
Prowler Server. Seuls une preuve fraîche et un scope accepté permettent
de déclarer une couverture. L2/L3, runtime, Cron et import : NOT_RUN.

## 4. OASM — priorité à l'existant, non activé

**Décision opérateur 08/12 :** TrueNAS fonctionne 24 h/24 et garde le
stockage, les preuves et l'orchestration CTEM légère. La workstation
et son worker Talos constituent une capacité supplémentaire quand elle
est allumée, pas une dépendance vitale. Ni nouvel ordonnanceur ni
réinstallation d'Amass/Nuclei/Nmap/checkdmarc. OASM complète l'EASM si un
gain mesurable d'inventaire/corrélation est prouvé.

Le [Compose upstream épinglé](https://github.com/oasm-platform/oasm-docker/blob/56dc2c657743200363b65cf2168ae4f91d0a953c/docker-compose.yml)
démarre trois workers par défaut, chacun avec concurrence 10 et accès au
socket Docker. Il inclut PostgreSQL 18, Redis, RustFS, API, console,
migration et GeoIP. La [README upstream](https://github.com/oasm-platform/oasm-docker/blob/56dc2c657743200363b65cf2168ae4f91d0a953c/README.md)
documente les paramètres des backends et le risque des clés workers globales
qui donnent accès aux jobs/credentials. Les images flottantes, les valeurs
par défaut et le quick-start ne sont pas acceptables en production.

| Composant | Cible économe et condition |
| --- | --- |
| Backstage V2, Amass, DefectDojo, collecteurs GitHub | Inchangés, autorité canonique et continuité 24/7 ; OASM n'ajoute pas les mêmes scans automatiquement. |
| Core API + console OASM / GeoIP | Étudier TrueNAS privé, pas d'App permanente avant mesure mémoire/CPU/disque ; API console privée, pas d'accès WAN. |
| PostgreSQL | Réutiliser l'instance partagée (18.6 observée historiquement), base logique et rôle OASM dédiés ; vérifier extensions requises (dont pgvector selon version), migrations, TLS avec vérification CA/nom et restore avant toute création. |
| Redis / BullMQ | Instance actuelle plafonnée à 128 Mio, auth partagée et noeviction : réutilisation NON_VALIDÉE. Mesurer mémoire, confirmer ACL par identité et isolation des queues ; le parseur cache de la révision revue bloque actuellement cette mutualisation (voir §4.1). Un numéro de DB seul ne constitue pas une frontière. Si impossible, différer ou petit Redis isolé après arbitrage, pas de hausse du plafond implicite. |
| Stockage objet | Réutiliser Garage S3 si les sept noms de buckets fixes sont exclusifs et si les tests clé limitée / TLS / put-get-delete / presign / CORS / policy concluent (voir §4.1) ; vérifier l'isolation du proxy avant de retirer RustFS. |
| Worker permanent | Aucun socket Docker TrueNAS/Talos/workstation hôte. Si capacité mesurée, un moteur isolé dans une VM existante appropriée ou une VM de scan à budget approuvé ; jamais la VM OpenHands de confiance ou le même moteur de production. |
| Worker additionnel | Workstation lorsque disponible ; nœud Talos n'implique pas Docker Engine (containerd). Valider un mode worker compatible ou un moteur dédié isolé, sans Docker-in-Docker privilégié dans Talos ni montage socket hôte. |

Le fallback POC `config/security/ctem/oasm-isolated.override.yml`
reste destiné uniquement à un moteur Docker d'une VM de scan isolée.
Il réduit les répliques **3 → 1**, la concurrence **10 → 1**, borne
le worker à **1 CPU / 512 Mio** et conserve console/gRPC sur loopback.
Ce plafond ne couvre pas les connecteurs Docker enfants : limiter aussi
la VM/moteur et mesurer un connecteur à la fois. Ne pas déployer cette
stack complète sur TrueNAS ni multiplier les dépendances existantes.
Le second worker est optionnel, après preuve de capacité et d'une liaison
gRPC privée authentifiée/chiffrée, filtrée et protégée contre Join RPC
non autorisées. Ne pas publier le port 16276 sur le LAN ouvert ou le WAN.
Ne pas utiliser les fonctions IA/scan automatique d'OASM sur des cibles
non autorisées. Pas de clé OASM Cloud externe ni de partage des secrets
de production ; la clé locale de worker de portée globale doit être
isolée, et la recette d'absence d'export reste obligatoire.

**Recette GO/NO GO** (aucun déploiement effectué) : inventaire des
ressources réelles TrueNAS/workstation (mémoire disponible au pic,
CPU, disque, VM), puis compatibilité PG/Redis/Garage, coût réel du
contrôle et d'un seul connecteur, intégrité des sauvegardes/rollback,
scope autorisé, refus réseau et exposition, et preuve de continuité
lorsque la workstation est hors ligne. Si le budget n'est pas suffisant,
conserver les scans actuels et différer OASM (pas de statut DOWN).
Comparer les candidats au catalogue V2 ; seule une vulnérabilité
qualifiée et revue rejoint DefectDojo. Aucune nouvelle exposition,
activation Cron, modification de secrets ni scan réel dans ce lot.

### 4.1. Préflight de mutualisation (hors ligne)

Le contrat versionné `config/security/ctem/oasm-readiness.example.json`
ne contient que des champs de mesures/attestations initialement à `null`.
Copier le modèle dans un fichier **privé hors Git** et renseigner uniquement
les mesures/attestations vérifiées, issues du monitoring et de recettes
isolées déjà autorisées. Ni URL, identifiant, secret, contenu de scan ni
accès live dans ce préflight. `observed_at` est une date UTC de fin de
collecte (format `YYYY-MM-DDTHH:MM:SSZ`) ; ne pas rafraîchir cette date
sans revalider toutes les observations renseignées.

```bash
python3 scripts/security/prepare-ctem-oasm.py --check
# Sur un fichier expurgé fourni par l'opérateur, hors Git :
python3 scripts/security/prepare-ctem-oasm.py --plan "$OASM_READINESS_FILE"
```

Seuils initiaux conservateurs **proposés, non mesurés** : période >= 24 h
incluant le pic de sauvegarde (min MemAvailable 4 Gio, marge CPU 1 coeur,
10 Gio libres sur le dataset prévu), 50 connexions PG disponibles sous
charge (pool TypeORM upstream 30, plus authentification/migration et marge),
64 Mio de Redis libres sous charge, 2 Gio disponibles dans une VM de scan
isolée côté workstation. Ni réservation ni augmentation automatique du
budget. Une mesure manquante, périmée (> 48 h), future ou une recette
négative ne donne jamais un GO. Pas de dépendance à la workstation dans
le contrôle central ; son absence diffère uniquement le worker additionnel.
Le préflight retourne 2 en cas de blocage. Même `EVIDENCE_REVIEWABLE` ne
serait qu'un dossier à revoir, jamais une autorisation de déploiement.

**Compatibilité amont** : revue de sources
[Open-ASM d7c6091e](https://github.com/oasm-platform/open-asm/tree/d7c6091e081272ba3a22aa66d8d56326b76c096a)
et du Compose épinglé ci-dessus (aucun lien image/source attesté).

- Redis : [parseRedisUrl de TypeORM](https://github.com/oasm-platform/open-asm/blob/d7c6091e081272ba3a22aa66d8d56326b76c096a/core-api/src/database/database-config.ts)
  ne transmet ni le username ACL ni le schéma TLS contrairement à d'autres
  clients. Le gate bloque **inconditionnellement** cette révision pour
  la mutualisation, même si toutes les attestations sont positives.
  Revoir une version corrigée et ses clients (cache/auth/BullMQ/locks),
  puis tester les refus croisés. Pas de désactivation TLS/ACL, pas de
  mot de passe global, pas de fallback vers la DB Redis par défaut.
- Garage : [StorageService](https://github.com/oasm-platform/open-asm/blob/d7c6091e081272ba3a22aa66d8d56326b76c096a/core-api/src/modules/storage/storage.service.ts)
  crée sept buckets aux noms fixes (`system`, `screenshot`, `job-results`,
  `cached-static`, `reports`, `artifacts`, `default`), tente CORS
  et rend `system` et `cached-static` lisibles anonymement.
  Ne réutiliser aucun bucket existant d'une autre application. Exiger
  isolation des sept noms, clé dédiée limitée, comportement CORS/policy
  vérifié sur des buckets réservés, signature SigV4 (Host/chemin),
  refus des lectures non signées des autres buckets et absence d'accès
  anonyme hors du réseau de confiance. Si Garage ne le permet pas,
  différer ; ne pas donner les droits admin du cluster à OASM.
- Proxy console : le [nginx.conf épinglé](https://github.com/oasm-platform/oasm-docker/blob/56dc2c657743200363b65cf2168ae4f91d0a953c/nginx.conf)
  utilise `core-api:6277` alors que le Compose configure 6276 par défaut.
  L'override POC aligne PORT/healthcheck sur 6277, en préservant le port
  console loopback 6276. Le proxy S3 upstream cible `rustfs:9000` et
  impose ce Host sur /api/storage/ : pas de simple substitution du
  endpoint Garage, le TLS, le Host et le chemin signés doivent être
  adaptés puis testés avant tout Compose mutualisé.

Aucun Compose mutualisé activable n'est donc généré ; aucun nouveau
service, réseau, secret ou ordonnanceur n'est ajouté. Revue du code
et des images compatibles puis recette mesurée avant de modifier ce
contrat et de préparer le Compose du contrôle central. Le POC isolé
reste un fallback soumis à autorisation et à la capacité réelle de sa VM.

### 4.2. Préparer les mesures avec le monitoring existant (09/12)

Réutiliser le job `truenas_node` déjà déclaré dans Prometheus, ou son
historique remote-write Mimir si la rétention locale ne couvre pas 24 h.
Sur une workstation de confiance, choisir une fin UTC récente alignée
sur la minute et le **vrai point de montage ZFS** destiné au pilote
(vérifié localement, pas un répertoire supposé). Exemple :

```bash
umask 077
END=$(date -u +%Y-%m-%dT%H:%M:00Z)
# OASM_MOUNT doit désigner le dataset existant, vérifié par l'opérateur.
python3 scripts/security/oasm-capacity-evidence.py --queries \
  --mountpoint "$OASM_MOUNT" --end "$END"
```

Exécuter les quatre requêtes exactes imprimées via l'API Prometheus
`/api/v1/query_range` ou l'interface existante autorisée. Sauvegarder
les réponses JSON brutes en `memory.json`, `cpu.json`, `disk.json` et
`up.json` dans un dossier privé hors Git. Ne pas utiliser de token dans
les arguments ou exporter les séries sur GitHub. Le script ne contacte
aucun serveur ; l'opérateur doit garantir la provenance des exports et
leur correspondance exacte aux requêtes (les réponses API ne signent pas
la requête). Aucun fallback vers un autre hôte, dataset ou zéro fictif.

```bash
python3 scripts/security/oasm-capacity-evidence.py \
  --from-export "$PRIVATE_EXPORT_DIR" --mountpoint "$OASM_MOUNT" \
  --end "$END" > "$PRIVATE_NEW_READINESS_FILE"
python3 scripts/security/prepare-ctem-oasm.py --plan "$PRIVATE_NEW_READINESS_FILE"
```

Utiliser un nouveau fichier privé pour chaque tentative ; vérifier le
code de retour avant le préflight. Le contrat exige 1 441 points
alignés (24 h, pas 60 s), une série par réponse, le job/instance
attendus, le bon mountpoint, aucune alerte API et `up=1`. Les requêtes
imposent au moins trois échantillons par fenêtre d'une minute ; mémoire
et disque sont des minima observés, CPU une somme de taux idle moyens
sur une minute, pas une réserve garantie à chaque instant. Vérifier
que le nombre de séries CPU et le scrape réel sont cohérents ; des
échantillons non observés ou une provenance falsifiée restent possibles.
Ne pas interpréter ce filtrage comme une preuve exhaustive de charge.

Seuls quatre champs numériques TrueNAS et la date sont renseignés
dans un modèle vierge. Les attestations sauvegarde, charge existante,
PG, Redis, Garage et worker restent à null. Ne jamais rafraîchir les
anciennes attestations en recopiant leur date. Le verrou Redis upstream
et les autres gates restent inchangés ; aucun GO, pas de nouveau daemon.
Tests synthétiques hors ligne ; PromQL réel, récupération des séries,
qualité L2/L3 et réception runtime NOT_RUN.

## 5. Critères de clôture

Les comptes d'actifs, expositions divergence, findings actifs par gravité,
freshness, durée de résolution, couverture par type de scanner et échecs
de jobs doivent rester séparés. Implémenter l'adaptation FastAPI dans son
dépôt après versionnement du contrat et contrôles de visibilité. Importer
uniquement les formats compatibles via le collecteur privé DefectDojo
existant; ne pas élargir ses allowlists sans vérifier les parsers et la
déduplication. Backstage garde l'intention; OASM et Cartography enrichissent
avec observations, jamais avec une mutation automatique du catalogue.

Prochaines preuves: quality gate, plan Cloudflare, catalogue généré,
récupération des artefacts GitHub, Nmap/TLS/DMARC réels, sync Cartography,
scan Prowler et POC OASM sur infrastructure dédiée. Statut NOT_RUN tant
que ces observations ne sont pas enregistrées.
