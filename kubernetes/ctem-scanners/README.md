# Pilote CTEM — worker Talos de la workstation

**CODED/TESTED hors ligne ; DEPLOYED/ACCEPTED NOT_RUN.** Aucun apply, activation,
scan, installation de paquet ou modification de compte PostgreSQL implicite.
Décision et backlog : [OpenSpec](../../openspec/changes/plan-workstation-security-scanners/tasks.md).

## 1. Socle sans workload

[base.json](base.json) est un manifeste Kubernetes List : namespace
`ctem-scanners` sous Pod Security Restricted, compte sans jeton ni RoleBinding,
deny-all ingress/egress, quotas de CPU, mémoire et espace temporaire. Pas de
Service, Deployment, CronJob, PVC ou Job créé par ce socle. Le quota autorise
un Job et un pod non terminal, y compris un Job suspendu ; un second Job est
bloqué jusqu'à l'archivage/reçu du précédent et au retrait revu de son objet
et de sa NetworkPolicy (jamais suppression du PVC/rapport). Pas de GPU.

Le sélecteur des candidats combine le hostname existant `taloswkws` (cf.
[Docling](../docling/deployment.yaml)) et le label administratif
`nabla-andrieu.node-restriction.kubernetes.io/ctem-scanners=true`, **non posé
par ce changement**. Vérifier NodeRestriction, allocatable, charge LiteLLM,
Docling et autres jobs ; absence du label/worker = non planifié, pas de
tolérance de repli sur TrueNAS. Le quota porte sur ce namespace seulement :
il ne verrouille ni les crons TrueNAS, ni les runners GitHub, ni les autres
namespaces. La réservation CTEM commune existante et le contrôle anti-concurrence
entre producteurs restent une gate de réception H13/H10, pas un deuxième scheduler.

Le manifeste est directement lisible hors ligne. Les tests sont intégrés
au workflow CTEM existant, sans exécuter de scanner :

```bash
mise exec -- python -m unittest tests.test_ctem_workstation_scanners -v
```

## 2. Candidat Wapiti

Le [générateur](../../scripts/security/render-ctem-wapiti-job.py) ne possède
aucune commande de déploiement, et ne génère que le Job **suspendu** et une
NetworkPolicy de sortie pour son identifiant de run. Entrées : référence OCI
revue et épinglée à un digest réel, URL HTTPS exacte d'un staging **isolé et
autorisé**, IPv4 RFC1918 vérifiée, ID manuel et référence de revue non secrète.
Aucune cible ou image réelle n'est choisie par défaut. Un exemple avec une
fixture synthétique pour le contrat statique :

```bash
mise exec -- python scripts/security/render-ctem-wapiti-job.py --check \
  --image "$REVIEWED_WAPITI_IMAGE" \
  --target https://staging.example.invalid/check/ --target-ip 192.168.10.20 \
  --run-id "manual-0123456789abcdef0123456789abcdef" --review-ref fixture-1
```

`--render` produit le JSON Kubernetes sur stdout, à conserver dans un
fichier privé (`umask 077`) hors Git. Ce rendu n'accorde pas l'autorisation
runtime : la référence de revue est déclarative, pas une preuve attestée.
L'image reste à construire/sélectionner et vérifier : binaire `wapiti`,
`/bin/sh`, `ls`, `mkdir`, exécution UID/GID 10001 en rootFS RO et
dépendances déjà présentes. Pas d'installation de paquets à l'exécution.

Périmètre du canari : `http_headers,cookieflags`, une URL, un crawler,
durée limitée, vérification TLS explicite (pas de contournement), télémétrie
bugreport désactivée. Le hostname est associé à l'IP revue via hostAliases,
DNS interdit, egress limitée à une IPv4 /32 et un port TCP. Refuser un staging
mutualisé susceptible de mener vers une production au même IP/port ; vérifier
le comportement Cilium (NAT, IP réelle, refus DNS/autres destinations) et les
redirections avec un environnement synthétique avant dé-suspension. Ce canari
léger ne prétend pas couvrir les injections ni remplacer ZAP/Nuclei.
Références : [Wapiti options](https://github.com/wapiti-scanner/wapiti/blob/master/doc/wapiti.ronn),
[modules](https://github.com/wapiti-scanner/wapiti/wiki/Choosing-attack-modules).

Éphémère : emptyDir 512 Mi pour cache/session sur workstation. Persistant :
claim existant **ctem-scanner-reports** à préparer/revoir sur TrueNAS par le CSI
NFS existant, **PV Retain**, pas de nouveau StorageClass ni PVC dynamique
implicite (le [StorageClass actuel](../truenas-csi/storageclass-nfs.yaml) est
Delete). Vérifier que le worker est effectivement permis par la politique
NFS, que le volume de rapports est privé (dataset/ACL, propriétaire
10001:10001, sous-répertoire du run précréé vide 0700, quota dédié de 128 Mi
par run ou autre limite revue, backup/restore). Pas de changement automatique
de propriétaire, de montage hostPath, ni d'accès à un autre run. La limite
ephemeral-storage ne borne pas les écritures sur PVC ; le quota ZFS est donc
une condition bloquante du canari. Les logs et XML potentiellement sensibles
restent sur ce volume privé ; pas de sortie brute vers Loki, GitHub ou FastAPI.

L'étape suivante est la validation d'un XML synthétique, minimisation,
allowlist product/scan type et déduplication via le contrat H13 de DefectDojo
([parseur Wapiti](https://defectdojo.com/integrations/wapiti)). Aucun import
n'est ajouté à l'allowlist avant ces preuves. Aucun Service HTTP : le Job est
un producteur de reçu, pas une nouvelle carte RUNNING à inventer dans le
catalogue V2. Une panne/absence de reçu signifie NOT_RUN/STALE, pas DOWN.

## 3. Zeek et osquery — HP-10

Zeek : sur la workstation de confiance, analyser uniquement une capture
synthétique après arrêt du lab (pas de miroir LAN ni capteur privilégié pour
ce lot). En répertoire privé 0700, `umask 077`, les logs JSON sont produits
avec la CLI [Zeek offline](https://docs.zeek.org/en/current/quickstart.html).
Le [projecteur](../../scripts/security/summarize-zeek-lab.py) lit quatre logs
conn/dns/http/ssl strictement privés, limités à 1 Mi chacun. Il ne rend que des
comptages ; log absent = null, log vide = 0, pertes inconnues = null. Exemple
de vérification **sans** lancer Zeek :

```bash
mise exec -- python scripts/security/summarize-zeek-lab.py \
  --logs "$PRIVATE_STOPPED_LAB_LOGS" --run-id lab-20261226T120000Z-abcdef01 --check
```

`--output` écrit optionnellement un nouveau reçu intermédiaire propriétaire
0600, jamais en remplacement. Ce document est **UNQUALIFIED**, pas le format
du [receveur Deception](../../config/security/deception/evidence.schema.json).
Le contrat accepté des signaux HP-10 et la projection FastAPI ne sont pas
étendus sans revue du collecteur workstation ; aucune collecte brute vers SI.

osquery : [pack Ubuntu](../../config/security/ctem/osquery-ubuntu-counts.pack.json)
de quatre requêtes d'observation agrégées (processus, listeners, comptes UID
0, paquets), intervalles 10 à 60 min, ni noms de processus, arguments, secrets,
IP ni comptes exportés. Syntaxe SQL/colonnes testées sur SQLite synthétique,
pas d'exécution osquery/validation des tables live. Intégrer à terme via le
[module osquery Wazuh existant](https://documentation.wazuh.com/current/user-manual/reference/ossec-conf/wodle-osquery.html)
sur Ubuntu de confiance. Aucun service supplémentaire ou modification
d'agent automatique. Sur le guest deception, collecte locale uniquement et
export indépendant ; aucun guest→Wazuh, et aucun agent osquery sur Talos/TrueNAS.

## 4. Migration Amass — canari passif suspendu

[render-ctem-amass-job.py](../../scripts/security/render-ctem-amass-job.py)
rend uniquement un Job suspendu, **aucune règle egress** : le deny-all du
socle reste en vigueur. Il réutilise le runner H13, l'apex approuvé de
`config/security/public-mail-domains.json`, le binaire 5.1.3, le catalogue V2
et le format des reçus privés. Pas de cible CLI, ni de remplacement du cron,
ni de nouvelle DB. Le canari est passif ; il ne valide pas le pipeline actif.
Le candidat exige un digest d'image revu et le SHA du code embarqué pour
l'attribution ; la correspondance digest/SHA reste à attester par la recette
de construction. Il faut une image avec le snapshot canonique sous /repo
(incluant le catalogue généré et le nouveau module de verrouillage), le
binaire vérifié /tools/amass, Python 3, /bin/sh et ls. Aucun bind mount du NAS
du code, pas de Docker socket, aucun téléchargement à l'exécution.

Le Job est borné à 2 CPU / 2 Gi / 600 s (pas de GPU), UID/GID 10001, rootFS
RO, cache éphémère 512 Mi, rapport privé par run sur `ctem-scanner-reports`
Retain. Références, **pas de création ni de lecture de secrets** : Secret
`ctem-amass-db` (host, password), ConfigMap CA
`ctem-amass-pg-ca` (ca.crt). À relier à ESO/secret existant après revue du
rôle fixe amass, même assetdb, port 5432, verify-full ; pas de stockage éphémère
de remplacement. Le nom de serveur doit correspondre au SAN du certificat.
L'annotation de revue ne prouve ni l'autorisation ni le placement. Le reçu
garde la provenance conservatrice `isolated-vm-unverified` ; ne pas le
réinterpréter comme un résultat interne TrueNAS ou externe GitHub. Les
résultats partiels ne valident pas la bascule.

### Enrôlement et verrou commun (recette NOT_RUN)

Le [verrou coopératif](../../scripts/security/ctem_amass_fence.py) utilise
un seul inode précréé, ouvert sans création/troncature, verrou POSIX fcntl exclusif non
bloquant, et vérifie sous verrou le producteur sélectionné. Il refuse
fichiers liés ou aux modes/propriétaires incorrects, états absents,
`blocked`, état autre que le producteur, et accès concurrent. Le wrapper
TrueNAS garde aussi son ancien verrou local ; le parent Python garde le
verrou POSIX commun pendant le scan **et** sa publication. Le worker shell
interne n'est jamais appelé directement par le cron. Le runner workstation tient
le verrou commun pendant toute son exécution, y compris les écritures.
Aucune mutation d'état par le scanner. Ce mécanisme n'est ni un lease
distribué à bascule automatique, ni la réservation globale de tous les
scanners H13. Il ne couvre que les deux producteurs enrôlés coopératifs.

Séquence de réception (documentation, aucun apply implicite) :

1. Vérifier la capacité H13/H10 et la réservation globale, arrêter le cron
   existant pour l'enrôlement, vérifier le verrou local, l'absence réelle de
   conteneur Amass encore actif et conserver le dernier reçu/backup.
2. Préparer sur TrueNAS un dataset/path dédié
   `/mnt/cpool/nabla-ops/ctem-amass-fence`, propriétaire 0:10001, mode 0750.
   Y précréer le fichier régulier `lock`, 0:10001 0660, et `producer`,
   0:10001 0440, contenu exact `truenas
`. Aucun lien, ni ACL donnant
   écriture à un tiers sur le répertoire ou le sélecteur. Monter **ce même
   dataset** via un PV/PVC RWX Retain préexistant `ctem-amass-fence` ; pas
   de changement du StorageClass CSI. L'UID 10001 peut ouvrir le seul
   fichier lock en lecture/écriture (verrou POSIX exclusif NFS), pas modifier le
   sélecteur ni remplacer l'inode. NFSv4 et sémantique des verrous POSIX inter-hôtes à qualifier.
3. Enrôler durablement le wrapper TrueNAS en créant le marqueur local privé
   `/mnt/cpool/nabla-ops/reports/ctem/amass/.producer-fence-required` sous
   l'ancien verrou, en même temps que le déploiement revu du nouveau wrapper.
   Avant cet enrôlement uniquement et si aucun répertoire de fence n'existe,
   l'ancien cron conserve son comportement. Après enrôlement, le marqueur
   **reste** : une fence absente/refusée bloque le cron, pas de repli.
4. Prouver **sur les deux hôtes** que l'acquisition exclusive du même inode
   empêche l'autre (y compris depuis le montage CSI et après remontage).
   Vérifier UID/GID, mode, ACL, NFS, quota et chemin exporté. Échec, partition
   ou doute = arrêter et verrouiller la bascule, jamais supposer que le lock
   local suffit. Tester hors scanner d'abord.
5. Avec cron désactivé et aucun container/job orphelin, modifier le fichier
   `producer` atomiquement sous le verrou commun par un opérateur de confiance
   (jamais remplacer/supprimer le fichier `lock`). Passer par `blocked`,
   puis `workstation` seulement après vérification de l'arrêt de TrueNAS et
   des droits/secret/CA. La sélection seule n'est pas preuve d'arrêt des
   anciens binaires ni une autorisation de scan.
6. Préparer et tester séparément des règles réseau explicites et minimales
   (PG TLS exact, DNS contrôlé, fournisseurs nécessaires/scope approuvé,
   jamais Internet entier). Le manifeste ne contient aucune de ces règles :
   il doit rester suspendu jusqu'à validation des conditions H13/H10,
   de la fence et des reçus. Aucun résultat n'est déduit d'un scan bloqué.

Rollback : arrêter et constater la terminaison du Pod et de ses processus,
remettre le sélecteur à `blocked` puis `truenas` sous le **même** verrou
commun, vérifier que le cron déployé reste enrôlé, réautoriser l'ancien
producteur après réception. Ne jamais effacer le marqueur ou l'inode pour
résoudre un conflit. En particulier, une perte de session/partition NFS,
un SIGKILL ou un conteneur Docker orphelin n'est pas une preuve d'arrêt
du calcul : aucun failover automatique. Conserver les rapports, pas
de publication ou réimport automatique, pas de migration de schéma.

## 5. Gates restantes et rollback

- Amass : le [canari et son verrou](#4-migration-amass--canari-passif-suspendu) sont préparés. Le producteur TrueNAS actuel reste en service jusqu'à la recette ; image, réservation H13, enrôlement NFS inter-hôtes, egress, TLS, réimport et rollback restent NOT_RUN.
- Greenbone : tester pg-gvm du major PostgreSQL installé dans une instance
  jetable et confirmer le runtime gvmd sans appartenance superuser ; sinon
  proposer serveur PG dédié borné sur TrueNAS. GVM dépasse le quota du
  namespace courant (4 CPU/8 Gi recommandés pour la pile entière) : jamais
  élargir le quota ni déployer avant arbitrage de capacité. Le [préflight SQL
  en lecture seule](../../config/security/ctem/pg-gvm-preflight.sql) prépare
  la recette sur instance jetable PostgreSQL 16+ : major, extension disponible
  et installée, attributs du compte gvmd, membres privilégiés via SET ROLE
  (y compris NOINHERIT). Il ne crée ni rôle ni extension et ne suffit pas à
  prouver l'isolation des bases. Jamais exécuté dans ce lot ; aucun accès DB.
- OASM : différé après H10, aucun accès Docker/containerd hôte sur Talos, pas
  de socket proxy, VM de POC isolée seulement après recette.
- Garder les Jobs suspendus ; en cas d'échec, arrêter le candidat, conserver
  les données, retirer la seule règle egress du canari après revue, vérifier
  les reçus privés. Pas de bascule sur NAS. La recette connectée, le schéma
  retenu/backup et la capacité effective restent NOT_RUN.

Cette documentation décrit les conditions de réception ; elle n'ordonne
aucune action manuelle immédiate à l'opérateur.
