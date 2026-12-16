# H17 — recette de migration du catalogue Backstage V2

> Arbitrage 22/11/2026 : **priorité 1**. Propriétaire des sources : `nabla-compose`. Consommateurs : `fastapi-sample` et `nabla-site-alban`. **CODED/TESTED Git ≠ ACCEPTED runtime**. Aucun changement de DNS, App ou secret dans cette recette.

## 1. Contrats source, avant le runtime

- `apps/sentry/compose.yml`, service `nginx`, porte `x-nabla.runtime: {provider: truenas-app, appId: sentry, containerService: nginx}`. Le conteneur `nginx` est partagé nominalement par plusieurs Apps TrueNAS ; sans `appId`, le rapprochement FastAPI retourne `binding_conflict` même avec un `entityRef` unique.
- Les projections `catalog/generated/entities.json` et `catalog/generated/identity-map.json` sont produites depuis les sources canonisées  ; `catalog/generated/operator-inventory.json` porte le graphe opérateur (les exports V1 `services.json` / `service-topology.json` sont retirés depuis le 13/12/2026).
- `composeProfiles` est lu par Sample depuis les entités V2 et doit produire `on_demand`, **pas `DOWN`**, pour un job volontairement arrêté. Les versions publiées de Sample et du Site possèdent déjà les lecteurs V2 ; il faut confirmer leur déploiement réel.

```bash
cd /mnt/cpool/compose/nabla-compose
python3 scripts/generate-service-topology.py --check
python3 scripts/generate-service-consumers.py --check
python3 scripts/generate-catalog-v2-artifacts.py --check
python3 -m pytest -q tests/test_catalog_v2_exports.py tests/test_catalog_v2_pilot.py
python3 scripts/quality/check-roadmap-portfolio.py --check
```

Ces contrôles sont hors-ligne : ils ne vérifient ni l'App Sentry ni l'API des sites.

## 2. Recette côté TrueNAS (lecture seule)

1. Relever les SHAs de `nabla-compose` et de l'App `fastapi-sample` effectivement lancée, la version de TrueNAS et l'heure locale.
2. Lire le dernier `catalogRevision` des artefacts V2 dans Git et la revision renvoyée par l'API FastAPI. La clé diagnostics doit venir du coffre et ne pas figurer dans les arguments shell, logs ou rapport public. Utiliser la procédure canonique : `sudo bash scripts/truenas/read-sample-observer.sh` (voir `--help` avant un nouveau chemin).
3. Vérifier **une seule** liaison de `sentry-edge` à l'App `sentry` et au service Compose `nginx`. Résultat exigé : `reconciliation=in_sync`, `observed.appId=sentry` et aucune entrée `matchingApps` multiple. Si la donnée est absente ou si Sample n'a pas le nouvel artefact, résultat `NOT_VERIFIED`, pas `DOWN`.
4. Observer un service sous profil `composeProfiles` en `on_demand`. Vérifier `entityRef` exact et `catalogRevision` identique pour Sample et le catalogue généré, sinon `MISMATCH`.
5. Vérifier que les objets d'inventaire opérateur correspondent au `operatorRevision` de la même génération, sans charger un objet V1 en repli silencieux.

## 3. Recette côté Site Alban

Lire la route existante `/api/homelab-catalog-v2` depuis un contexte autorisé : elle renvoie l'en-tête `X-Homelab-Catalog-Revision`. Un `401/403` anonyme est un **refus attendu** selon Access, non une panne du catalogue.

Comparer l'en-tête avec `catalogRevision` de Compose et Sample pour les **SHAs effectivement déployés**, pas avec la tête GitHub non publiée. Vérifier la carte propriétaire et l'absence de lecteurs V1 (garde Site #336). La validation de ce seul en-tête ne prouve pas la bonne réconciliation des conteneurs : conserver la preuve du point 2.

## 4. Retrait des exports legacy (gate destructive)

`services.json`, `service-topology.json`, `homelab-services.json` et `homelab-exposure-overrides.json` sont retirés (13/12/2026) ; l'intention d'exposition vit dans `x-nabla.exposure`. Historique de la gate : ne supprimer `homelab-services.json` ou `homelab-exposure-overrides.json` **qu'après** :

- inventaire des lecteurs exécutables (scripts opérateur, synchronisation Homarr/Gatus/AutoKuma, FastAPI, Site) et changement coordonné de chacun ;
- parité et tests négatifs automatisés sur les vues V2, absence de `binding_conflict` pour les workloads obligatoires ;
- sauvegarde des anciens exports, procédure de rétablissement et résultat `ACCEPTED` des trois consommateurs au runtime.

**Réception** : date, SHA Compose/Sample/Site, origine du test LAN et du test de Site, `catalogRevision`, nombre de conflits, `sentry-edge` et rollback. L'absence d'accès LAN depuis un agent distant impose `NOT_VERIFIED`. Aucun merge GitHub seul ne clôture H17.

## 5. Contrôle automatisé des preuves capturées (29 novembre)

Le validateur **hors réseau**, ajouté dans `scripts/quality/check-h17-runtime-receipts.py`,
compare trois instantanés HTTP V2 et la réconciliation OWNER du **même déploiement**.
Il vérifie le hash du graphe source, l'égalité des `entityRef` et
`catalogRevision`, l'absence de `bindingConflicts`, la fraîcheur de
`checkedAt` (30 minutes) et le binding `sentry-edge → App sentry`.
Une preuve indépendante `onDemandVerification` compare les profils Compose
aux lignes OWNER `on_demand` ou `ComposeProfileStopped` et à
`driftSummary.notRunningServices`, sans afficher d'identité privée.
`PASS` exige au moins un exemple réel et des liaisons source exactes ;
`FAIL` signale une contradiction, `NOT_VERIFIED` un ancien reçu sans
compteurs ou l'absence d'exemple. Le paramètre `--require-on-demand`
renvoie 2 si cette preuve n'est pas PASS, sans confondre ce verdict avec
la parité V2. Il ne valide pas les états de l'UI publique.
Aucun contenu brut de preuve n'est imprimé en cas de refus.

Depuis un poste autorisé, avec une clé SERVICE / OWNER récupérée du coffre,
capturer les quatre documents dans un répertoire privé (umask `077`) :

- `compose.json` : `catalog/generated/entities.json` de la **révision Compose réellement déployée** ;
- `sample.json` : réponse HTTP authentifiée `GET /api/site/catalog/v2` ;
- `site.json` : réponse HTTP autorisée `GET /api/homelab-catalog-v2` ;
- `status.json` : réponse OWNER `GET /api/homelab/status` depuis TrueNAS.

Les quatre fichiers doivent être des fichiers réguliers (sans symlink). Les trois
preuves HTTP portent des permissions `0600`. La recette ne doit ni envoyer les
réponses dans un log public ni publier d'artefact GitHub ; les secrets restent
uniquement dans les variables du shell et jamais dans le nom des fichiers.

**Harnais automatisé** : `scripts/truenas/capture-h17-receipts.sh <dir-privé>` enchaîne
les quatre captures ci-dessus (umask 077, reçus `0600`) puis lance le validateur. À
exécuter **en root sur l'hôte TrueNAS**, depuis le checkout déployé. La clé diagnostics
Sample reste lue localement par `read-sample-observer.sh` (jamais le coffre). Le reçu Site
vient d'**une seule** source : `NABLA_SITE_RECEIPT_FILE` (corps de
`/api/homelab-catalog-v2` enregistré par l'OWNER depuis un navigateur autorisé), ou
`NABLA_SITE_CATALOG_URL` lu par curl, avec `CF_ACCESS_CLIENT_ID`/`CF_ACCESS_CLIENT_SECRET`
envoyés par FD seulement s'ils sont fournis ensemble. Le Site est servi par **Vercel derrière
la garde CIDR OWNER**, pas par Cloudflare Access ; la protection anti-bot Vercel répond `429`
(`x-vercel-mitigated: challenge`) aux clients scriptés, y compris depuis le LAN : le fichier
navigateur est la voie qui fonctionne (09/12/2026). Ne jamais contourner ce challenge. La
capture manuelle équivalente reste :

```bash
umask 077
python3 scripts/quality/check-h17-runtime-receipts.py \\
  --compose /chemin/prive/compose.json \\
  --fastapi /chemin/prive/sample.json \\
  --site /chemin/prive/site.json \\
  --status /chemin/prive/status.json
```

Un `CONTRACT_PASS` signifie uniquement **parité des reçus**. Avant de déclarer
`ACCEPTED`, enregistrer séparément les SHA/images **réellement déployés**,
l'authentification SERVICE et OWNER, le refus anonyme, le test de profil
`on_demand` et le rollback. Une sortie `CONTRACT_FAIL` (exit 2) ou un
endpoint refusé vaut `NOT_VERIFIED`, **jamais** `DOWN`.

## 6. Feuille de réception opérateur (gates indépendants)

Remplir une fiche **privée et datée** pour un seul jeu de déploiements. Ne pas
mélanger des preuves prises avant/après un redéploiement : dans ce cas, refaire
les quatre captures et rejouer le validateur. Ne stocker ni jeton ni charge utile
OWNER dans Git, une issue publique ou un artifact Actions.

| Gate | Preuve minimale | Verdict si preuve absente |
| --- | --- | --- |
| Provenance | UTC, vantage, SHA déployé Compose, image/digest Sample (`provenance.json` du harnais), déploiement Site | `NOT_VERIFIED` |
| Parité V2 | `CONTRACT_PASS` sur les quatre reçus du même déploiement, révisions et refs égales | `NOT_VERIFIED` |
| Sentry | `sentry-edge` lié uniquement à `sentry/nginx`, aucun conflit | `NOT_VERIFIED` |
| Accès | OWNER/SERVICE autorisé et test anonyme refusé sur les routes privées | `NOT_VERIFIED` |
| États non exécutés | Profil `on_demand` reconnu sans traduction en `DOWN` | `NOT_VERIFIED` |
| Retrait V1 | Inventaire des lecteurs, sauvegarde des exports, rollback testé | `CODED` : exports supprimés de master par #599/#602 (décision du propriétaire, 13/12) ; aucun lecteur restant ; rollback = `git revert` de #602, non testé |

**Règle de décision :** `CONTRACT_PASS` ne couvre que la parité des reçus.
La recette H17 est `ACCEPTED` uniquement si **toutes** les gates sont étayées
par des preuves récentes et conservées dans un espace privé contrôlé.
Une indisponibilité de la vantage ou un refus d'accès ne constitue pas un
incident applicatif. Une divergence d'identité confirmée est un échec de
**parité** à investiguer, sans inférer automatiquement l'état de santé du service.

**Rollback :** les exports V1 ne sont plus conservés dans master depuis le
13/12 ; leur chemin de restauration est le `git revert` de #602 puis la
régénération, à essayer avant de déclarer la recette `ACCEPTED`. En cas de divergence après cutover, rétablir les lectures anciennes
selon la procédure approuvée ; ne pas régénérer les données à partir d'une
révision Git non déployée et ne pas changer de secrets dans ce diagnostic.

Après la recette, renseigner la ligne **H17** de
[`roadmap-portfolio.md`](../roadmap-portfolio.md) avec le verdict, la date
et la référence privée de preuve **sans recopier les données sensibles**.

## 7. Lot de réception prioritaire — décision du 5 décembre 2026

Cette gate **H17 est la première** de la nouvelle séquence
H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18. L'objectif est de **fermer la
recette des trois consommateurs**, pas de supprimer les anciennes données ni
de relancer une migration. Aucun accès privé n'est supposé depuis une session
GitHub distante ; la preuve du poste autorisé demeure `NOT_RUN` ici.

Sur la **Workstation**, depuis un clone vérifié de `nabla-compose`,
lancer les contrôles sans réseau ni droits d'administration :

```bash
cd /chemin/absolu/nabla-compose
git rev-parse HEAD
python3 scripts/generate-catalog-v2-artifacts.py --check
python3 -m pytest -q tests/test_h17_runtime_receipts.py
python3 scripts/quality/check-roadmap-portfolio.py --worklist
```

Sur la même Workstation autorisée ayant déjà reçu les quatre pièces H17
dans un emplacement **privé** appartenant à l'opérateur (fichiers réguliers,
permissions 0600, aucune copie dans Git), réutiliser le validateur existant :

```bash
cd /chemin/absolu/nabla-compose
umask 077
: "${H17_RECEIPTS_DIR:?définir le répertoire privé des quatre reçus H17}"
python3 scripts/quality/check-h17-runtime-receipts.py \
  --compose "$H17_RECEIPTS_DIR/compose.json" \
  --fastapi "$H17_RECEIPTS_DIR/sample.json" \
  --site "$H17_RECEIPTS_DIR/site.json" \
  --status "$H17_RECEIPTS_DIR/status.json" \
  --require-on-demand
```

Le reçu produit automatiquement reste `runtimeAcceptance=NOT_VERIFIED`
jusqu'à **vérification indépendante** des SHAs d'image réellement déployés,
des refus anonymes, de `sentry-edge`, d'un exemple `on_demand`, de la
fraîcheur et du rollback. Écrire `ACCEPTED` seulement après ces signatures
de recette, sans intégrer les documents bruts au dépôt. Sinon conserver H17
`PARTIAL/NOT_VERIFIED` ; ne pas avancer la gate suivante H05 au seul motif
que le fichier JSON indique `CONTRACT_PASS`.
