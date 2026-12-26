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

## 4. Gates restantes et rollback

- Amass : garder le producteur TrueNAS et la base/role actuels sans modification.
  Porte de migration : réservation exclusive et preuve que l'ancien cron ne
  peut pas produire pendant le canari, image runner revue (CLI v5.1.3 et code
  H13 existants), réseau DNS/HTTP borné, accès PostgreSQL verify-full, reçu
  et rollback. Aucun nouveau Job Amass actif tant que ces preuves manquent.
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
