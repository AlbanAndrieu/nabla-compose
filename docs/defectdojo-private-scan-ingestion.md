# DefectDojo — ingestion privée de scans sans exposition Internet

## Ingestion sélective Site Alban depuis GitHub Actions (`master`)

**Préparé, non activé** — suivi [Site Alban #236](https://github.com/AlbanAndrieu/nabla-site-alban/pull/236)
et [Compose #263](https://github.com/AlbanAndrieu/nabla-compose/pull/263).

Un runner GitHub-hosted ne doit pas appeler
`defectdojo.int.albandrieu.com` directement et n'a pas de token
d'import. Le collecteur `scripts/security/pull-site-alban-security-report.py`
tourne côté TrueNAS : il télécharge uniquement les artefacts de
**workflows nommés précisément**, dont la run a réussi sur `master`.
L'identité GitHub ne doit avoir que **Actions:read** sur Site Alban, sans
droit de commit ni secret DefectDojo.

**Modes (exemples sans effet runtime)** :

```bash
python3 scripts/security/pull-site-alban-security-report.py --kind trivy --run-id 123
python3 scripts/security/pull-site-alban-security-report.py --kind nuclei --run-id 123
python3 scripts/security/pull-site-alban-security-report.py --kind zap --run-id 123
```

Le mode par défaut fait un **contrôle de configuration sans réseau ni
lecture de jeton**. Une fois l'accès au réseau TrueNAS et au dépôt GitHub
explicitement autorisé, ajouter `--pull` prépare un fichier filtré dans
`/mnt/cpool/defectdojo/imports/site-alban` sous permissions root-only :

- **Trivy** : seul le JSON de vulnérabilités `HIGH/CRITICAL` est conservé.
  Les licences, misconfigurations et le SBOM sont exclus de l'import
  automatique.
- **Nuclei** : seules les lignes `high/critical`, ciblant les hôtes
  HTTPS de Site Alban déjà autorisés par le validateur, sont préparées.
- **ZAP production** : seules les alertes `riskcode=3` sont préparées.
  Le parser installé doit s'appeler **`ZAP Scan`**.
- Aucun CodeQL, Semgrep, GitGuardian, BetterLeaks, artifact PR,
  événement non-`master`, run échouée ou archive expirée ne doit
  être accepté par ce parcours.

Le collecteur **n'importe jamais** dans DefectDojo. Une personne
autorisée vérifie le fichier, le scanner, le produit/engagement,
puis passe séparément à
`scripts/security/import-scan-defectdojo.sh --check`.
L'import `--apply` exige encore root, approbation explicite et jeton
dédié dans le coffre. Le `--check` de l'importeur valide la policy
`config/security/defectdojo-allowed-imports.json`.

**Confidentialité** : les artifacts de scans attachés à un dépôt GitHub
public peuvent être consultables par d'autres acteurs autorisés sur
le dépôt; ne pas y stocker de captures HTTP authentifiées, tokens,
headers, captures de chemins internes ou résultats confidentiels.
Pour les rapports complets DAST, faire les scans et leur import
directement dans le homelab, ou chiffrer les artefacts avant upload et
ne garder la clé de déchiffrement que sur TrueNAS. Le collecteur
actuel ne déchiffre pas encore de tels rapports; **ne pas lui attribuer
une conformité de confidentialité non prouvée**.

**Règle de clôture** : `GH_TOKEN` lecture seule depuis le fichier privé,
provenance workflow/master/SHA vérifiée, taille plafonnée, ZIP contrôlé,
fichier root-only, parser DefectDojo vérifié, import/reimport testé dans
un engagement dédié, déduplication et absence de fuite confirmées,
puis seulement planification éventuelle sous contrôle et alertes.


> **Préparation uniquement.** Le service DefectDojo est déclaré dans
> `apps/defectdojo/compose.yml` sur `172.17.0.24:31085`. Ce port est
> une liaison LAN/host TrueNAS, **pas** un endpoint Internet nécessaire
> à l'import ; vérifier son ACL réelle. Aucun tunnel, DNS ou API publique
> n'est créé par ce runbook.


## Site Alban — import optionnel du XML ZAP natif depuis TrueNAS (26/11/2026)

**Pourquoi :** le rapport GitHub expurgé ne fournit que les IDs de règles HIGH et
l'origine publique. Il ne contient ni URL/paramètre affecté, ni preuve HTTP,
ni alertes LOW/MEDIUM. DefectDojo OSS sait importer un **XML ZAP natif**
via le parseur `ZAP Scan` ; ces champs permettent de localiser et qualifier
les vulnérabilités. Le circuit natif est **distinct** du collecteur GitHub et
ne l'autorise pas à télécharger des artefacts bruts.

**Contrat du profil `private-native` :** entrée exclusivement dans
`/mnt/cpool/defectdojo/private-zap/site-alban/*.xml`, répertoire
`root:root 0700`, fichier `root:root 0600`, chemin canonique sans lien
symbolique, XML sans DTD/entités, borné à 10 Mo, hôtes HTTPS Site Alban,
identifiants de règles numériques et niveaux de risque 0–3. Les URL et
requêtes/réponses **peuvent contenir des cookies, jetons ou données
personnelles** : une revue et une suppression des secrets sont requises
avant import. Ne jamais les téléverser dans GitHub, PR, SARIF ou logs.

Préparation sur TrueNAS (aucun scan exécuté par ce changement) :

```bash
sudo install -d -m 0700 -o root -g root /mnt/cpool/defectdojo/private-zap/site-alban
# Produire séparément un rapport XML natif avec OWASP ZAP -x report.xml,
# en réutilisant le hook 1 req/s et le périmètre HTTPS Site Alban ;
# installer ensuite le rapport vérifié sous root:root 0600 dans cette inbox.
export DEFECTDOJO_SERVICE_ID=nabla-site-alban
export DEFECTDOJO_SCAN_TYPE='ZAP Scan'
export DEFECTDOJO_ENGAGEMENT_ID=<ENGAGEMENT_EXISTANT>
export DEFECTDOJO_ZAP_IMPORT_PROFILE=private-native

sudo -E bash scripts/security/import-scan-defectdojo.sh --check \
  /mnt/cpool/defectdojo/private-zap/site-alban/report.xml
```

**Import explicitement approuvé**, uniquement sur TrueNAS après revue du
rapport, de la portée et des champs sensibles :

```bash
sudo -E env DEFECTDOJO_IMPORT_APPROVED=YES \
  DEFECTDOJO_PRIVATE_ZAP_APPROVED=YES \
  DEFECTDOJO_SERVICE_ID=nabla-site-alban \
  DEFECTDOJO_SCAN_TYPE='ZAP Scan' \
  DEFECTDOJO_ZAP_IMPORT_PROFILE=private-native \
  DEFECTDOJO_ENGAGEMENT_ID=<ENGAGEMENT_EXISTANT> \
  bash scripts/security/import-scan-defectdojo.sh --apply \
  /mnt/cpool/defectdojo/private-zap/site-alban/report.xml
```

Pour ce profil natif, l'import utilise le point d'entrée existant
`https://defectdojo.int.albandrieu.com/api/v2/reimport-scan/`, avec SNI
privé et vérification TLS, au lieu du transport HTTP de l'importeur
minimal. Si la CA privée ou ce point d'entrée n'est pas disponible,
le transfert doit échouer ; aucun contournement `-k` n'est autorisé.

Le mode normal `minimal` reste le défaut et refuse toujours les requêtes
HTTP brutes. Le profil natif n'importe **pas** automatiquement et ne change
ni le réseau ni les permissions DefectDojo. La réponse HTTP de l'API
n'atteste pas la création des findings : vérifier le résultat du parseur,
les endpoints, la déduplication et la fermeture des findings dans l'UI
privée. **État : CODED / NOT_RUN / NOT_IMPORTED.**

### Chaîne native complète ZAP → TrueNAS → DefectDojo (26/11/2026)

La commande d'orchestration est
`scripts/security/run-site-alban-zap-private.py`.
Contrairement au collecteur GitHub, **aucun finding ni preuve HTTP n'est
expurgé dans cette chaîne privée**. Le scan conserve sous
`/mnt/cpool/defectdojo/private-zap/site-alban/runs/<run_id>/` :

- `report-full.xml` (**traditional-xml-plus**, requêtes et réponses), document importé dans DefectDojo ;
- `report-full.json` et `report-full.html` (données HTTP détaillées) ;
- `report.xml`, `report.json`, `report.html` et `report.md` (sorties standards ZAP) ;
- `console.log`, `manifest.json` et les empreintes SHA-256, le reçu d'import
  `defectdojo-response.json` et les réponses de suivi du Test.

Les rapports survivent aux erreurs ZAP, HTTP et DefectDojo. Aucun purgeur
automatique n'est installé. Le wrapper accepte les scans avec avertissements
ou règles FAIL (codes ZAP 0, 1 ou 2) si **tous** les rapports sont produits ;
les erreurs de scanner, fichiers absents ou XML invalides sont archivés
avec l'état `INCOMPLETE`/`INVALID_XML` sans import.

Exécution manuelle sur **TrueNAS** après déploiement du checkout :

```bash
cd /mnt/cpool/compose/nabla-compose
python3 scripts/security/run-site-alban-zap-private.py --check

# Remplacer 123 par le vrai engagement déjà existant dans DefectDojo.
# Le fichier d'authentification DefectDojo reste privé :
# /mnt/cpool/secrets/runtime/defectdojo/import-token
sudo env NABLA_ZAP_PRIVATE_SCAN_APPROVED=YES \
  NABLA_ZAP_PRIVATE_AUTO_IMPORT=YES \
  DEFECTDOJO_ENGAGEMENT_ID=123 \
  python3 scripts/security/run-site-alban-zap-private.py --run

# Si l'import a échoué, préserver le scan et le retransmettre sans rescanner :
sudo env NABLA_ZAP_PRIVATE_AUTO_IMPORT=YES \
  DEFECTDOJO_ENGAGEMENT_ID=123 \
  python3 scripts/security/run-site-alban-zap-private.py --retry-import <RUN_ID>

# Si l'API a renvoyé un import asynchrone : revérifier sans nouveau POST :
sudo python3 scripts/security/run-site-alban-zap-private.py --verify-import <RUN_ID>
```

Pour un site protégé par Vercel, fournir
`NABLA_ZAP_VERCEL_BYPASS_FILE` pointant vers un fichier privé
`0600` contenant le token Automation Bypass. Le token ne doit pas
figurer dans la ligne de commande, les rapports publics ni dans Git.

**Planification sans deuxième Cron** : le Cron horaire existant
`scripts/cron.sh` lance ce scan le **samedi à 06:00 (heure de TrueNAS)**
uniquement si `NABLA_CRON_ZAP_PRIVATE_ENABLED=true` et
`NABLA_CRON_ZAP_PRIVATE_ENGAGEMENT_ID=<ID>` sont présents dans son
environnement. Le job active l'import natif automatique après archivage.
Ne pas activer cette option avant déploiement, installation du token
DefectDojo et vérification Docker.

**Sémantique du résultat** : l'importeur garde le corps complet de la
réponse API dans l'archive privée, avec le Test ID. Le runner exige
soit un résultat synchrone avec statistiques, soit un Test asynchrone
ayant atteint `Processed` via `GET /api/v2/tests/{id}/`. Si le traitement
reste en cours, il marque `PENDING` : un HTTP `2xx` n'est pas un
faux `CONFIRMED`. On peut reprendre la vérification sans rescanner.

**Statut : code préparé dans Compose #451, non exécuté sur TrueNAS.**
La CI hors ligne ne valide ni la disponibilité Docker, ni la résolution
TLS privée, ni le parseur DefectDojo de l'instance réelle.

## Workstation — Lynis et OpenSCAP (`workstation-host`, 29/11/2026)

**Producteur** : `ansible-workstation` exporte le dernier Lynis et le dernier
OpenSCAP de la workstation avec `/opt/script/export-defectdojo-findings.py`
(fichier `Generic Findings Import`, 0600). Le validateur n'accepte **que** ce
contrat : enveloppe `Nabla workstation host scans` / `Workstation Host Scan`,
six champs par constat, titre `(Lynis|OpenSCAP) <id>: <texte>`, identifiant
`workstation-sha256(outil|id|texte)` recalculé, sévérité Lynis Medium/Low et
OpenSCAP High/Medium/Low/Info, `active=true`, `verified=false`, aucune adresse
IP ni e-mail, aucun doublon. Tout autre parseur est refusé pour ce producteur.

**DefectDojo (créé le 29/11)** : produit `workstation-host` (id 2, type
`Nabla homelab`), engagement `Workstation host scans` (id 2, déduplication par
engagement). DefectDojo 3.4 OSS n'a plus d'API des membres ni de rôles
effectifs : l'accès passe par `Product.authorized_users`. L'utilisateur du
jeton d'import `nabla-import` y a été ajouté pour ce seul produit (Django
`manage.py shell` dans `defectdojo-uwsgi`). La clé `DEFECTDOJO_APIKEY` de
`nabla/prod/defectdojo` était périmée (401/403) ; resynchronisée le 29/11 sur
le jeton admin courant (`api-token-auth` renvoie le jeton existant, rien n'est
roté), elle répond 200.

```bash
# Workstation : produire puis copier le fichier vers TrueNAS (0600)
python3 /opt/script/export-defectdojo-findings.py --output ~/workstation-host.json
# TrueNAS, après revue du fichier :
export DEFECTDOJO_SERVICE_ID=workstation-host DEFECTDOJO_SCAN_TYPE='Generic Findings Import' DEFECTDOJO_ENGAGEMENT_ID=2
sudo -E bash scripts/security/import-scan-defectdojo.sh --check /chemin/absolu/workstation-host.json
sudo -E env DEFECTDOJO_IMPORT_APPROVED=YES bash scripts/security/import-scan-defectdojo.sh --apply /chemin/absolu/workstation-host.json
```

État : validateur `TESTED` (contrat + vrai export du 29/11, 130 constats,
`--check` OK) ; import `NOT_RUN` tant que la PR n'est pas fusionnée et déployée.

## CTEM — checkdmarc JSON normalisé et import contrôlé (21/11/2026)

Le workflow GitHub `external-attack-surface.yml` exécute
`checkdmarc==6.0.3` avec `-f json` et produit un fichier natif
**temporaire** ; `scripts/security/run-public-mail-deep.py`
réduit ensuite SPF/DMARC/MTA-STS/TLS-RPT/DNSSEC dans
`public-mail-deep.json` (artifact GitHub 7 jours). Ce JSON minimisé
est une **preuve de posture**, pas un format de scan DefectDojo.

Le script `scripts/security/store-ctem-summary.py` peut insérer ce
résumé dans `assetdb.ctem.scan_reports` sur **l'instance PostgreSQL
partagée**. Le collecteur `pull-ctem-mail-artifact.py` utilise la GitHub
App existante (Actions:read), contrôle la dernière run `master`,
l'archive unique et la conformité du JSON, puis archive le rapport
expurgé en privé. Son déclenchement est **CODED**, mais nécessite
`NABLA_CRON_CTEM_MAIL_ENABLED=true` dans le cron horaire TrueNAS ;
aucune réception runtime n'a été effectuée. Les champs DNS
bruts sont refusés, et l'écriture est idempotente (SHA-256).

Seules les anomalies SPF/DMARC **revues** peuvent être projetées en
`Generic Findings Import` (identifiants stables, sévérité Medium,
`verified=false`) par
`scripts/security/project-ctem-mail-findings.py --reviewed`.
L'allowlist de `validate-defectdojo-report.py` n'autorise ce format
que pour le producteur `ctem-mail` et les trois apices possédés.
Un résultat incomplet, périmé, ambigu ou sans anomalie n'est pas
importé. `import-scan-defectdojo.sh` réutilise le **TLS/SNI privé**
existant pour ce profil, `close_old_findings=false`, et exige
l'approbation `DEFECTDOJO_IMPORT_APPROVED=YES` pour `--apply`.
L'engagement `ctem-mail` et ses permissions doivent être vérifiés
dans DefectDojo avant tout import ; rien n'a été envoyé au runtime.

Un inventaire Amass, des compteurs d'erreur et des changements de
résolution DNS ne sont jamais convertis en vulnérabilités. Des findings
Nuclei confirmés peuvent suivre le parser `Nuclei Scan` et une
allowlist dédiée, indépendamment de cette filière mail.
[Runbook CTEM](runbooks/ctem-external-exposure.md).

## Architecture

```text
Build/CI interne / scanner Syft + Trivy (sans socket Docker brut)
  | 1. SBOM CycloneDX/SPDX (inventaire, non vulnérabilité)
  | 2. Rapport SCA Trivy/Grype (findings candidats)
  v
Job importateur à privilèges minimaux sur TrueNAS / réseau intranet
  POST /api/v2/reimport-scan/ (Authorization: Token ...)
  → http://172.17.0.24:31085 (TrueNAS host) → DefectDojo existant
  → PostgreSQL/Redis internes
  ↛ Cloudflare Access / Tunnel / Internet / navigateur public
```

### Pourquoi cela ne nécessite pas DefectDojo public

L'API DefectDojo est une API HTTP disponible **dans le réseau privé**.
Le producteur de scans doit pouvoir joindre l'IP/port de DefectDojo
depuis ce même réseau. L'API n'a pas besoin d'être accessible à Vercel
ou GitHub Actions hébergés pour que TrueNAS ou un runner interne fasse
l'import. Les scans restent privés, tout comme l'UI et la base.

Si des runners GitHub hébergés doivent importer plus tard, les options
sont (par ordre de préférence) un runner **self-hosted isolé et protégé**
dans le homelab, un tunnel privé de sortie/overlay zero-trust à contrôle
fort, puis éventuellement l'hostname `defectdojo-ci` sous Cloudflare
Access réservé exclusivement aux identités de service. Ne jamais
ouvrir directement le port 31085 sur le WAN.

**Attention :** le port actuel du Compose est HTTP, non chiffré.
Limiter l'ingestion à l'hôte TrueNAS ou un réseau isolé ; pour traverser
le LAN ou un autre domaine de confiance, ajouter TLS interne avec
vérification du certificat et ACL. Le script préparé cible délibérément
l'origine interne existante, mais ce n'est pas une validation de son
état réseau ni de son chiffrement.

## API et secrets

La documentation officielle recommande le **réimport** :
`/api/v2/reimport-scan/` réutilise le Test compatible et limite les
doublons. L'import `/api/v2/import-scan/` crée plutôt des Tests nouveaux.
Avant d'utiliser `reimport-scan`, vérifier les noms des scanners et les
permissions dans l'OpenAPI de l'instance :
`http://172.17.0.24:31085/api/v2/oa3/swagger-ui/`.

Créer dans DefectDojo une identité *ingestion* spécifique avec droits
seulement sur le produit et l'engagement retenus. Garder une identité
distincte **lecture seule** pour le futur reporting CTID.

Placer le jeton dans
`/mnt/cpool/secrets/runtime/defectdojo/import-token`
en `root:root 0600`. Il est passé à curl par fichier de configuration
temporaire `0600` et jamais affiché. Le script ne journalise pas les
corps HTTP ni les contenus des rapports et refuse les fichiers >10 Mo.

### Préflight reproductible

```bash
cd /mnt/cpool/compose/nabla-compose
# Utiliser un rapport JSON déjà produit par Trivy sur un périmètre autorisé.
DEFECTDOJO_SERVICE_ID=postgresql \
DEFECTDOJO_ENGAGEMENT_ID=123 \
DEFECTDOJO_SCAN_TYPE='Trivy Scan' \
bash scripts/security/import-scan-defectdojo.sh --check /chemin/prive/rapport-trivy.json
```

L'ID `123` est un **exemple**, pas l'ID de ton DefectDojo. Les
variables doivent reprendre un engagement réel de l'instance. Le
préflight n'ouvre aucune connexion réseau et ne lit aucun jeton.

### Import explicite, après acceptation

```bash
sudo -E env DEFECTDOJO_IMPORT_APPROVED=YES \
  DEFECTDOJO_SERVICE_ID=postgresql \
  DEFECTDOJO_ENGAGEMENT_ID=<ID_REEL> \
  DEFECTDOJO_SCAN_TYPE='Trivy Scan' \
  bash scripts/security/import-scan-defectdojo.sh --apply /chemin/prive/rapport-trivy.json
```

Le script impose `auto_create_context=false`,
`close_old_findings=false`, `verified=false` et une identité de Test
stable par service/type de scan. **L'HTTP 200/201/202 indique réception,
pas forcément ingestion terminée** : vérifier l'état de traitement,
le nombre de findings, la déduplication et les erreurs de parser via
l'interface/API privée.

Une nomenclature Syft seule peut créer des entrées Info, mais ne
constitue pas un scan de vulnérabilités ; confirmer le parser compatible
(CycloneDX, Syft, Trivy ou Grype) avant import. L'API spécialisée
`sbom-import` pour Assets/Locations est une fonctionnalité décrite
dans DefectDojo Pro : ne pas la présumer sur OSS.

## Obligations de sécurité, tests et retour arrière

- Aucune publication publique brute de findings, de CVE de service
  identifiée, d'IP, de version installée, de clés, d'URLs internes.
- Ne pas lancer de scan actif agressif depuis GitHub Actions ; stocker
  scans, SBOM et archives dans un dataset privé avec TTL, ACL et backup.
- Ne jamais faire de `close_old_findings=true` ou
  `auto_create_context=true` sans validation explicite.
- Vérifier le compte/produit/engagement, le parser, la provenance image
  digest + purl/CPE + version, le mapping aux service IDs canoniques.
- Export CTID futur : agrégat minimal revu, daté, authentifié côté
  ingestion serveur. Aucun proxy public générique de l'API DefectDojo.
- Rollback : désactiver le job d'import, révoquer le token sans toucher
  aux données déjà ingérées ; traiter manuellement les doublons.
- Aucun scan réel ni token généré dans cette PR.

**Acceptation ultérieure** : preuve d'un scan SCA sur un service non
critique, import privé, vérification du statut final et déduplication,
mesures de visibilité nulle depuis Internet. Remettre l'automatisation
périodique après cette acceptance.

Sources :
- https://docs.defectdojo.com/automation/api/api-v2-docs/
- https://docs.defectdojo.com/import_data/import_scan_files/api_pipeline_modelling/
- https://docs.defectdojo.com/supported_tools/parsers/


## Lien avec FreshRSS : réseau et segmentation

La publication RSS du site est **indépendante** du pipeline DefectDojo.
Les appels Google Reader passent par les seuls comptes FreshRSS publics ;
**aucune** donnée SBOM ni finding DefectDojo ne doit être placée dans
ces abonnements. Les jobs Syft/Trivy et l'importeur `reimport-scan`
restent dans le domaine interne TrueNAS/runner privé : un token d'ingestion
DefectDojo n'autorise **pas** le serveur Next.js, FreshRSS ou un agent MCP
à lire les résultats. L'authentification du futur reporting doit être
séparée (jeton read-only, minimisation, revue des exports) avant toute
mise en ligne.


### Contrat d'import effectif (18/10/2026) — TrueNAS LAN uniquement

Le script `scripts/security/import-scan-defectdojo.sh` pointe actuellement sur
`http://172.17.0.24:31085/api/v2/reimport-scan/`, conformément au bind
déclaré dans `apps/defectdojo/compose.yml`. Cela **remplace l'ancien
contrat loopback** du 12 octobre (qui n'est plus applicable à ce script).
Le script impose le checkout canonique sur TrueNAS, la présence effective de
`172.17.0.24` sur l'hôte, `root:root 0600` sur le token privé,
`curl --noproxy '*'`, zéro redirection et une confirmation explicite.
L'accès LAN HTTP reste une frontière de confiance à auditer : le contrat
n'implique **pas** que TLS externe, pfSense NAT ou ACL soient validés.

Cible plus stricte : importateur dédié sur réseau Docker privé, ou publication
locale loopback réelle et prouvée par `docker inspect` / `ss`, suivie
d'une modification atomique de Compose + importeur + tests. Ne pas substituer
127.0.0.1 tant que le socket n'y est pas réellement écouté. Un runner distant
ou Kubernetes exige un chemin privé avec TLS vérifié, identité dédiée et RBAC.

Le rapport `scan-repo-trivy.py` ne traite **que les fichiers versionnés au
commit HEAD** via une archive Git extraite avec filtre d'extraction sécurisé.
Les fichiers `.env` ignorés, documents privés et autres états non versionnés
ne sont pas scannés ni copiés dans l'artefact. Ce périmètre de SCA ne remplace
pas l'audit de configuration runtime, image OCI ou le SAST CodeQL.

## Contrat réel des artefacts Site Alban — réconciliation du 19 octobre 2026

Le collecteur est **préparé mais non activé** : aucune installation de la
GitHub App, aucun Cron ni import réel n'est prouvé par ces commits.

| Source (workflow `master`) | ZIP et fichier GitHub | Fichier dans l'inbox TrueNAS | Import |
| --- | --- | --- | --- |
| `Supply Chain Security (Trivy)` | `trivy-master-<sha>` / `trivy-security.json` | `site-alban-<run>-trivy.json` : uniquement CVE npm lockfile High/Critical | `Trivy Scan`, JSON |
| `Nuclei public DAST (Site Alban)` | `nuclei-public-<run>` / `nuclei.jsonl` (racine du ZIP : `upload-artifact` retire `nuclei-results/`) ; projection réduite à la source dans Site #236 | `site-alban-<run>-nuclei.json` : JSONL minimal, URL limitée à l'origine HTTPS | `Nuclei Scan`, JSONL |
| `Production DAST` | `zap-production-report` / `report_json.json` | `site-alban-<run>-zap.xml` : conversion locale privée **JSON → XML** avec seuls plugin ID, titre, sévérité 3 et origine HTTPS | `ZAP Scan`, XML |

**Point de compatibilité important** : le parser OSS `ZAP Scan`
accepte le rapport **XML** de ZAP, pas le JSON de `action-baseline`.
Le collecteur transforme ce JSON dans l'inbox privée et l'importeur envoie
`application/xml`. Ne pas changer `scan_type` pour masquer une erreur
de format. Sans test effectif de la version DefectDojo installée, ce
contrat n'est **pas** une preuve d'ingestion réussie.

Le poll recherche chaque workflow par **fichier identifié** et branche
`master` avec dix dernières exécutions sans filtre `status=success`.
La dernière exécution échouée, annulée ou incomplète ne doit **jamais**
laisser importer un succès plus ancien. Un run absent vaut `NOT_OBSERVED`,
pas `PASS`.

Les rapports minimisés excluent requêtes/réponses HTTP, cookies, tokens,
paramètres d'URL, détails de topologie, licences et SBOM. Trivy ne fournit
dans ce parcours que des vulnérabilités de `package-lock.json`. Aucun
rapport vide ou sans finding admissible ne doit être importé.

**Gate de confidentialité ZAP non levée** : l'action GitHub ZAP de Site
Alban téléverse actuellement son propre rapport brut. La conversion
dans TrueNAS ne rend **pas rétroactivement privé** cet artefact GitHub ;
celui-ci peut inclure des requêtes/authentifications de scan. Avant de
rendre ZAP automatique, remplacer ce dépôt brut par une sortie
pré-expurgée ou lancer ce scan dans l'environnement privé. Vérifier la
version du parser OSS sur l'instance et l'absence d'en-tête de bypass.
Ce point reste ouvert, sans changer la fréquence des scans.

## Collecteur unique des artefacts GitHub Actions

Un seul collecteur déclaratif dans `nabla-compose` :
`scripts/security/poll-defectdojo-gh-artifacts.py`. Aucun runner GitHub,
collecteur par application, webhook entrant, Tunnel public ni conteneur
additionnel. Les rapports sont produits **une seule fois** par leurs
workflows existants, récupérés via l'API GitHub `Actions:read` et
importés séparément depuis le LAN. Le collecteur reste **pull** et ne
s'exécute que sur TrueNAS :

- `--check` est non mutant (sans GitHub, DefectDojo ni secret) ;
- `--pull` exige la configuration GitHub App ;
- `--pull-and-import` garde une approbation distincte, un engagement
  préexistant et une validation RBAC.

Aucune provenance de PR, rapport incomplet ou ancienne exécution réussie
après un scan récent en échec ne déclenche un import. Un rapport absent
ou une dernière exécution échouée reste `NOT_OBSERVED`.

### Sources configurées

| Source | Workflow | Type | Import |
| --- | --- | --- | --- |
| `alban` | `security-supply-chain.yml`, `nuclei-public.yml`, `master-dast.yml` | Trivy, Nuclei, ZAP | Validation/approbation distincte ; ZAP seulement au schéma réduit |
| `bababou` | `master-dast.yml`, `security-deep.yml` | ZAP, Trivy (lockfile), Nuclei (SARIF) | ZAP : schéma réduit exigé, aucun JSON brut. Trivy et Nuclei : voir « Bababou — Trivy et Nuclei SARIF » ci-dessous ; validation et approbation d'import distinctes, aucun import automatique |
| `compose` | `defectdojo-compose-handoff.yml` | Trivy | Contrat propriétaire existant |
| `fastapi-sample` | `docker-build.yml` (workflow `Docker CI`) | Trivy image JSON natif | Stage uniquement ; import auto interdit |

Pour `fastapi-sample`, le scan Trivy hebdomadaire (`schedule`, mercredi)
produit `trivy-results.json`, converti ensuite en `trivy-results.sarif`
sans second scan. Le ZIP `defectdojo-fastapi-trivy-<sha40>` contient
**uniquement** `trivy-results.json`, rétention **3 jours**, sur un run
`master` réussi. Aucun exporteur ni filtre spécifique DefectDojo : les
champs natifs sont transmis tels quels, le filtrage par sévérité est
celui du scanner `Docker CI`. Le collecteur impose la provenance
(dépôt/workflow/événement/branche, SHA), le ZIP exact, les limites de
taille, un objet Trivy natif valide et refuse les blocs
`Secrets`/`Misconfigurations`.

### Bababou — Trivy et Nuclei SARIF (17/12/2026)

**CODED / TESTED hors ligne, NOT_RUN en réel** : aucun import, aucun produit ni
engagement Bababou créé dans DefectDojo. Les deux natures viennent du workflow
`Security deep scan (master)` (`security-deep.yml`, hebdomadaire et manuel).

| Nature | Artefact GitHub (rétention 3 jours) | Membre lu | Fichier dans l'inbox `site-bababou` | Parser DefectDojo |
| --- | --- | --- | --- | --- |
| Trivy | `trivy-master-<run_id>` | `trivy-master.json` (le SBOM est toléré, jamais lu) | `site-bababou-<run>-trivy.json` : CVE High/Critical du seul `package-lock.json` | `Trivy Scan` |
| Nuclei | `nuclei-master-<run_id>` | `nuclei-master.sarif` | `site-bababou-<run>-nuclei.json` : SARIF reconstruit (identifiant de gabarit, niveau, titre dérivé) | `SARIF` |

Garde-fous communs, inchangés : run `master` terminé et réussi (un run plus
récent échoué ou en cours bloque tout import plus ancien), nom d'artefact lié au
`run_id` et unique, taille bornée, membres énumérés (tout fichier brut en plus
est refusé), minimisation à l'écriture dans l'inbox privée, validation rejouée
à l'import, marqueur anti-rejeu `pending_review`/`acknowledged`, aucun import
sans `DEFECTDOJO_IMPORT_APPROVED=YES` **et** un engagement existant
(`DEFECTDOJO_SITE_BABABOU_ENGAGEMENT_ID`, déclaré dans
`config/security/defectdojo-engagements.json` et créé par
`bw-session run scripts/defectdojo/provision-engagements.sh check` puis
`apply` : produit `nabla-site-bababou`, engagement `Bababou security deep (master)`,
`nabla-import` ajouté à `authorized_users` ; création seulement, jamais de
modification ni de suppression). **Créé le 18/12/2026** (`apply`, puis
`check` CONVERGED) : produit `nabla-site-bababou` (id 4), engagement
`Bababou security deep (master)` (id 4) ; aucun import exécuté. L'application TrueNAS
`defectdojo` était `STOPPED` après le redémarrage de 10:02 et a été démarrée pour
l'occasion. Le Cron reste désactivé et ne fait que stager.

**Id en IaC (20/12/2026).** Le même fichier porte `importEnv`
(`DEFECTDOJO_SITE_BABABOU_ENGAGEMENT_ID`) et `engagementId` (4) : le collecteur
(`engagement_id`) lit d'abord la variable d'environnement, puis cet id déclaré, et
refuse l'import si aucun n'est un entier positif. Rien n'est à exporter à la main pour
Bababou ; `DEFECTDOJO_IMPORT_APPROVED=YES` reste exigé. `provision-engagements.sh`
(`check` comme `apply`) sort en `DRIFT` (code 3) si `engagementId` n'est pas l'id de
l'instance, par exemple après une restauration : corriger le fichier par une PR. Les
sources compose, alban et fastapi-sample n'ont pas d'engagement déclaré : leur variable
reste la seule source.

Contrat SARIF (`sarif_report_contract.minimize_nuclei`) : le fichier doit être
exactement celui de `nuclei-safe-report.mjs`. Une seule exécution, outil
`Nuclei`, règles `{id, shortDescription}`, résultats `{ruleId, level, message}`
avec `level` `error` ou `warning`, et un titre égal à `Nuclei template <id>`.
Toute autre clé (emplacement, URL, preuve HTTP, propriété) est **refusée**, pas
ignorée. Un identifiant qui nomme un hôte ou ressemble à un jeton est refusé.
Le SARIF est reconstruit champ par champ avant écriture ; l'import compare le
fichier au SARIF reconstruit. Le parser `SARIF` n'est autorisé que pour
`nabla-site-bababou` (`config/security/defectdojo-allowed-imports.json`).

À vérifier par le propriétaire avant le premier import, sur l'instance
installée : que le parser `SARIF` accepte ce fichier sans localisation (il
produit au plus un finding par gabarit, car rien ne les distingue) et sa
correspondance `error` → High, `warning` → Medium (un Nuclei `critical` y
apparaît donc High). Limite connue : le job Trivy échoue le run sur un finding
CRITICAL, après avoir conservé l'artefact ; ce run n'est donc jamais stagé tant
que la règle « ne jamais remonter à un ancien succès » s'applique.

### Gate contractuel ZAP

Le producteur émet `zap-production-report/report_json.json` à schéma
réduit. Le collecteur rejette **avant toute écriture privée** tout autre
JSON ZAP : objet `site` seul, chaque site `@name` (origine HTTPS
autorisée) et `alerts`, chaque alerte HIGH limitée à `pluginid`,
`riskcode=3` et `alert="ZAP passive rule <pluginid>"`. La conversion XML
interne reste nommée **`ZAP Scan`**, jamais un archivage de requêtes
HTTP. Un filtrage **après** téléchargement ne protège pas l'artefact
GitHub déjà téléversé : la minimisation se fait à la source. Pas de
repli permissif ni d'exception pour un ancien JSON brut.

### Identités, permissions et réseau

1. **GitHub** : GitHub App installée seulement sur les dépôts autorisés,
   permission `Actions:read`, jeton court (≤1 h) restreint à un dépôt
   par collecte ; pas de PAT permanent. Clé privée et configuration
   runtime dans `/mnt/cpool/secrets/runtime/defectdojo`, `root:root 0600`.
   L'authentification GitHub n'est jamais transmise au stockage ZIP
   après la redirection HTTPS signée. Voir
   [configuration GitHub App](github-app-defectdojo.md).
2. **DefectDojo UI** : item Vaultwarden `nabla/prod/defectdojo`.
   `scripts/secrets/bootstrap_defectdojo_admin.py --check` inspecte hors
   réseau ; `--apply` est volontaire et exige une session Vaultwarden
   déverrouillée **non-root**. Le bootstrap ne prouve pas que le compte
   existe en base. Les fichiers `.env`/`.env.secrets` sont matérialisés
   uniquement par `scripts/truenas/prepare-security-tooling-secrets.sh`.
3. **Import API** : identité robot non-admin **distincte de l'UI**, jeton
   `0600`, Product/Engagement préexistants par dépôt. Vérifier un refus
   RBAC sur un autre Product/Engagement avant d'automatiser. Pas de
   création automatique de contexte.
4. **Réseau** : DefectDojo reste LAN uniquement, via
   `defectdojo.int.albandrieu.com` et Traefik, sans DNS public, NAT,
   HAProxy WAN ni Cloudflare Tunnel. Le port interne `172.17.0.24:31085`
   doit avoir des ACL effectives. L'importeur `fastapi-sample` utilise
   TLS/SNI et vérifie l'origine LAN ; `import-scan-defectdojo.sh` utilise
   encore le port HTTP direct interne : le migrer vers HTTPS Traefik ou
   attester les ACL locales avant d'ouvrir l'automatisation.

### Exécution et économie CI

La tâche Cron native TrueNAS est déclarée par
`scripts/truenas/reconcile-defectdojo-artifact-cron.py` à **06:50**
(heure de l'appliance), **désactivée** par défaut. L'activer uniquement
avec `DEFECTDOJO_GH_POLL_APPROVED=YES`, après contrôle des permissions.
Aucune modification de la crontab root, aucun DAST ni scan CI
supplémentaire lancé par le collecteur.

```bash
# Local, sans GitHub, DefectDojo ni secret
python3 scripts/security/poll-defectdojo-gh-artifacts.py --check
python3 -m unittest tests.test_defectdojo_fastapi_handoff -v

# Sur TrueNAS uniquement, après configuration de la GitHub App
python3 scripts/security/poll-defectdojo-gh-artifacts.py \
  --source fastapi-sample --kind trivy --pull
```

Ne pas lancer `--pull-and-import` avant validation RBAC et Celery. La
validation locale ne remplace pas : récupération effective d'un artefact
`Docker CI` sur `master`, import au bon Engagement, traitement Celery,
déduplication, audit WAN négatif et rotation/révocation du jeton. Un
HTTP 2xx signifie seulement « accepté ».

### Collecte isolée par scan et import automatique (19/12/2026)

**Constat sur TrueNAS (19/12) :** la tâche Cron 06:50 est **active**, mais le
premier rejet arrêtait tout le cycle. `alban/nuclei` cherchait
`nuclei-results/nuclei.jsonl` alors que l'archive porte `nuclei.jsonl` à la
racine ; le `REJECTED` qui suivait empêchait de collecter ZAP Site Alban,
Bababou, Compose et FastAPI. Avec des scans hebdomadaires et une rétention de
3 jours, les artefacts expiraient donc sans jamais être collectés.

- Chaque scan est isolé : un rejet est journalisé (`REJECTED: <source>/<scan>`)
  et la collecte continue ; la sortie finale `INCOMPLETE` garde un code 1
  pour l'alerte `cron-notify`.
- Un artefact disparu après la rétention (ou listé `expired`) donne
  `ARTIFACT_EXPIRED` : scan manqué, aucun import, pas de rejet. Absent
  pendant la fenêtre de rétention, il reste une panne du producteur.
- Un rapport propre reste `NO_ACTIONABLE_FINDINGS` / `NO_FINDINGS_OR_MISSING` :
  rien n'est importé (politique High/Critical inchangée).
- Import automatique (décision du propriétaire du 19/12/2026) : le lanceur
  passe en `--pull-and-import` seulement si le fichier root-only
  `/mnt/cpool/secrets/runtime/nabla-github-app/.env.secrets` porte
  `DEFECTDOJO_IMPORT_APPROVED=YES` (FastAPI exige en plus
  `DEFECTDOJO_FASTAPI_IMPORT_APPROVED=YES`). Les engagements **existants** et
  leurs noms viennent de `config/security/defectdojo-collector-engagements.json`
  (Site Alban 5, Bababou 4, Compose 1, FastAPI 6) ; les noms permettent le
  premier `reimport-scan` sans `auto_create_context`. Le fichier à trois clés
  reste valide et conserve la collecte seule.

### Cadence normalisée et nouvelles sources DAST (20/12/2026)

Contrat commun aux quatre dépôts : **Trivy SCA quotidien** (02:00-04:30 UTC, artefact
gardé 3 jours) et **Nuclei/ZAP hebdomadaires** (artefact gardé 7 jours). La collecte
TrueNAS quotidienne (05:50 UTC) attrape donc chaque Trivy le jour même et chaque DAST
dans sa fenêtre de 7 jours.

| Source | Scan | Workflow (nom exact) | Artefact / membre | Producteur de la politique |
| --- | --- | --- | --- | --- |
| compose | Trivy (quotidien) | DefectDojo Compose Trivy Handoff | `defectdojo-compose-trivy-<sha>` | `nabla-compose` |
| compose | Nuclei externe (lundi) | External attack surface (homelab) | `external-attack-surface-<run>` / `nuclei.jsonl` | `nabla-compose-external` |
| fastapi-sample | ZAP TrueNAS + FastAPI Cloud (hebdo) | OWASP ZAP Web and API | `zap-fastapi-report-<run>` / `report_json.json` | `fastapi-sample-dast` |
| bababou | Nuclei SARIF (lundi) | Nuclei public DAST (Bababou) | `nuclei-master-<run>` / `nuclei-master.sarif` | `nabla-site-bababou` |

- Le Nuclei externe de Compose couvre désormais tous les domaines possédés
  (`public-mail-domains.json`), sauf `albanandrieu.com` et `bababou.com`, déjà scannés par
  leur dépôt. La liste `config/security/external-attack-surface.txt` est la seule source :
  le périmètre du workflow, le minimiseur, le staging et la politique d'import
  (hôtes explicites, vérifiés par test) en dérivent.
- Préflight : un apex en simple redirection HTTPS vers un domaine possédé est scanné
  (exit 11, l'edge qui répond est une porte) ; un edge qui refuse la sonde (WAF/quota,
  exit 12) est compté `INCOMPLETE` sans arrêter les autres hôtes ; tout autre écart
  reste bloquant.
- Engagements : Nuclei Compose et ZAP FastAPI rejoignent l'engagement existant de leur
  source (`defectdojo-collector-engagements.json`), distingués par le type de test.

### Ce qui doit rester privé

Rapports Betterleaks/GitGuardian, correspondances de secrets, PII, SBOM,
licences détaillées, sorties DAST authentifiées, requêtes/réponses ZAP
et informations LAN ne vont jamais dans des artefacts GitHub publics
sans politique explicite. La validation de formats et de secrets reste
dans `config/security/defectdojo-allowed-imports.json` et
`scripts/security/validate-defectdojo-report.py` ; ne pas transformer le
JSON de vulnérabilités natif pour l'adapter à DefectDojo.

## H13 — FastAPI image: staged-to-import reconciliation (19/11/2026)

The native Docker CI JSON and the reduced repository lockfile validator previously disagreed. The explicit logical import identity `fastapi-sample-image` accepts only the native Trivy v2 container image named `ghcr.io/albanandrieu/fastapi-sample:latest`, with vulnerability rows and no secret/misconfiguration/license findings. It has a separate stable Test title `nabla-fastapi-sample-image-Trivy Scan` in the approved FastAPI engagement. The existing `fastapi-sample` reduced lockfile profile remains unchanged. Native image import uses verified HTTPS/Traefik, pinned to the private IP with SNI; there is no HTTP fallback for this profile. Other profiles retain their existing transport and must be migrated separately.

The existing native Cron still only stages files and is disabled by default. On the TrueNAS host, configure a real FastAPI engagement ID and both explicit import approvals; run `--source fastapi-sample --kind trivy --pull-and-import` while the latest scheduled/manual artifact is available. Existing staged bytes must equal the GitHub artifact. An exclusive private per-run marker prevents repeat submission and records acknowledgement only; pending/ambiguous attempts require manual reconciliation against DefectDojo before clearing the marker. A failed latest eligible run still blocks stale evidence; unrelated push runs cannot hide scheduled artifacts. No automatic closure. No Cron change, runtime test or import executed. Prowler and full Trivy repository reports remain on the private FastAPI producer/importer path; ZAP authenticated raw reports must not be transferred through public artifacts. Next: confirm installed parsers, TLS trust, RBAC, async processing/deduplication, then decide automated import and scoped posture schedule. Review native image metadata for accidental sensitive content before public artifact publication.

Le collecteur dispose maintenant d'un mode `--probe-auth` (TrueNAS, opt-in existant) pour séparer configuration App, émission du jeton, lecture des métadonnées et téléchargement. Il n'écrit aucun rapport ni ne contacte DefectDojo. Les codes d'échec sont filtrés, y compris les statuts HTTP, sans corps de réponse, secret ou URL signée. Voir [bootstrap et diagnostic](github-app-defectdojo.md).

## Skill security-audit (fastapi-sample)

Les résultats bruts restent dans le dossier privé du run (`~/w/fastapi-sample-ops/security-audit/run-N`, hors git). Le dépôt est public : aucun constat n'est recopié dans Git.

DefectDojo est le registre de suivi : produit `fastapi-sample` (3), engagement « Security audit skill » (3). L'utilisateur `nabla-import` y figure en `authorized_users`, comme sur les produits 1 et 2.

1. Exporter : `python3 scripts/security/export-security-audit-findings.py --repo fastapi-sample <run>/findings.json <run>/defectdojo-generic-findings.json`.
   - `confirmed` garde sa sévérité.
   - `needs_validation` passe en `Info`, avec le titre préfixé.
   - `rejected` est ignoré.
   - Payloads et patchs ne sont jamais exportés.
2. Déposer le fichier sur TrueNAS : `/mnt/cpool/defectdojo/imports/fastapi-sample/`, `root:root`, mode `0600`.
3. Importer depuis TrueNAS avec `DEFECTDOJO_SCAN_TYPE="Generic Findings Import"`, `DEFECTDOJO_SERVICE_ID=fastapi-sample-security-audit` et `DEFECTDOJO_ENGAGEMENT_ID=3`.
   - Premier import d'un engagement : ajouter `DEFECTDOJO_FIRST_IMPORT=YES` (endpoint `import-scan`), car `reimport-scan` ne fait que mettre à jour un Test existant.
   - Imports suivants : ajouter `DEFECTDOJO_PRODUCT_NAME=fastapi-sample` et `DEFECTDOJO_ENGAGEMENT_NAME="Security audit skill"`. Sans ces noms, `reimport-scan` répond 400 (`product_name parameter missing`).
4. Recette du 01/12 :
   - run-1 importé : Test 1, 2 constats `Info` actifs et non vérifiés ;
   - un réimport identique a gardé 1 Test, 2 constats et 0 doublon.

### Import automatique des runs de la devbox OpenClaw (15/12/2026)

Le cron `security-audit-daily` de la devbox (21:30) scelle chaque jour un run
dans `/mnt/cpool/openclaw-devbox/home/security-audit-skill/<dépôt>/run-<date>/`.
Décision du 15/12 : ses hypothèses vont dans DefectDojo **comme non vérifiées**.

- La devbox n'écrit que des `needs_validation` (son runner refuse `confirmed` et
  `rejected`) et ne voit aucun jeton DefectDojo.
- `scripts/cron.sh` lance chaque jour à 08:00, en root,
  `scripts/security/import-devbox-security-audit.py --run`
  (`NABLA_CRON_SECURITY_AUDIT_IMPORT_ENABLED=false` pour le couper). Il lit les
  runs scellés, refuse un `findings.json` différent du manifeste ou contenant
  un autre verdict, exporte (`Info`, `[needs validation]`, `verified=false`)
  et réimporte dans l'engagement de `config/security/security-audit-engagements.json`.
- Le reçu `/mnt/cpool/defectdojo/imports/security-audit/<dépôt>-<date>-security-audit.import-response.json`
  marque le run comme traité ; un reçu ambigu se réconcilie à la main.
- Les quatre dépôts ont leur engagement « Security audit skill » (19/12/2026) :
  fastapi-sample 3, nabla-compose 7, nabla-site-alban 8, nabla-site-bababou 9.
  L'importeur transmet les noms produit/engagement, donc le premier
  `reimport-scan` crée le Test sans `auto_create_context`.
- `--check` contrôle la même chaîne sans réseau ni écriture dans l'inbox.

### Import depuis la workstation, tous dépôts (22/12/2026)

`scripts/security/import-defectdojo-workstation.py` est l'importeur unique côté
workstation pour fastapi-sample, nabla-compose, nabla-site-alban et
nabla-site-bababou. Il applique le même contrat que `import-scan-defectdojo.sh` :
`validate-defectdojo-report.py`, `reimport-scan`, `auto_create_context=false`,
`close_old_findings=false`, `verified=false`, même `test_title`, donc même Test.

- Le jeton `nabla/prod/defectdojo-import` (champ `DEFECTDOJO_IMPORT_TOKEN`) arrive
  sur stdin. Il n'est jamais passé en argv, en variable ni dans un fichier.
- HTTPS vérifié vers `defectdojo.int.albandrieu.com`, épinglé sur `172.17.0.24`.
  L'import est refusé si la route sortante ne part pas de `172.17.0.0/24`.
- Le reçu `<rapport>.import-response.json` (0600) bloque un second envoi. Un
  échec HTTP ne laisse pas de reçu.
- Le rapport et le `findings.json` doivent être privés (0600), hors Git.

Un run du skill security-audit s'importe dans l'engagement de
`config/security/security-audit-engagements.json` :

```bash
python3 scripts/security/import-defectdojo-workstation.py --check \
  --security-audit-run ~/w/nabla-ops/security-audit/nabla-site-alban/run-1 --repo nabla-site-alban
~/bin/bw-session run -- bw get item nabla/prod/defectdojo-import \
  | jq -r '.fields[] | select(.name == "DEFECTDOJO_IMPORT_TOKEN").value' \
  | python3 scripts/security/import-defectdojo-workstation.py --apply \
      --security-audit-run ~/w/nabla-ops/security-audit/nabla-site-alban/run-1 --repo nabla-site-alban
```

Un autre rapport déjà exporté passe par `--report`, `--service`, `--scan-type`,
`--engagement-id`, `--product-name` et `--engagement-name`. Les crons TrueNAS
gardent `import-scan-defectdojo.sh` : jeton root-only et inbox `/mnt/cpool`.

### Cron OpenGrep SAST quotidien (20/12/2026)

`nabla-opengrep-sast` (root, 01:30, via `cron-notify.sh` et le garde de profil
opérationnel) lance `scripts/security/run-opengrep-cron.py --run` sur
fastapi-sample, nabla-compose, nabla-site-alban et nabla-site-bababou
([contrat](security/sast-sarif-contract.md)).

- Producteurs `<dépôt>-opengrep`, parser `SARIF` seul, `hosts: []` ; profil
  minimal validé par `validate_opengrep_minimal`.
- Engagements « OpenGrep SAST (master) » dans `config/security/opengrep-engagements.json`
  (produits 1, 3, 4, 5 ; engagements 10 à 13 créés le 20/12/2026). `engagementId: null` = `NOT_PROVISIONED` : le rapport
  est déposé dans `/mnt/cpool/defectdojo/imports/opengrep/` (0600) sans import.
- Import seulement si `DEFECTDOJO_IMPORT_APPROVED=YES` dans le fichier root-only
  `/mnt/cpool/secrets/runtime/nabla-github-app/.env.secrets` ; sinon `COLLECTED`.
- Rapport sans constat `error` : rien n'est déposé ni importé. Un dépôt en échec
  n'arrête pas les autres : `INCOMPLETE` et code 1. Le reçu
  `<dépôt>-<date>-opengrep.import-response.json` évite un second import le même jour.

Les autres producteurs (Trivy, workstation-host) n'ont encore **aucun Test** dans DefectDojo : leur premier import passe aussi par `DEFECTDOJO_FIRST_IMPORT=YES`.
