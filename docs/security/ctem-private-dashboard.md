# H13 — Tableau CTEM privé : GitHub Actions → TrueNAS → DefectDojo

## État et limites

L'existant reste l'autorité : scans SAST/SCA/DAST sur les quatre dépôts,
collecteur GitHub App sur TrueNAS, rapports privés et import DefectDojo après
approbation. La nouvelle vue **n'exécute aucun scanner et n'importe aucune
vulnérabilité** ; elle rapproche des preuves dont la provenance a déjà été
validée par le collecteur. Le job natif reste **désactivé par défaut** tant
que TrueNAS et la GitHub App ne sont pas réceptionnés.

Plumber est une **plateforme de workflows**, pas un scanner. La vue
le classe comme SERVICE et ne lui attribue ni finding ni couverture DAST.
Prowler et Trivy Kubernetes restent UNVERIFIED sans preuve d'un run réel.
Dependency-Track n'est pas assimilé à un scan exécuté ; son statut
exige un SBOM effectivement traité et vérifié.

## Architecture, limites de confiance

1. report-github-controls.py --fetch-app lit les **métadonnées** de la
   dernière exécution master des workflows allowlistés. github_app_auth.py
   émet un jeton éphémère **Actions:read limité à un dépôt**.
   Aucune clé n'est transmise à un runner GitHub, aucun PAT permanent.
2. reconcile-defectdojo-evidence.py --report inspecte les fichiers privés
   root:root 0600 récupérés de GitHub, leurs SHA-256 et reçus
   d'import. Aucun appel réseau, aucun contenu de vulnérabilité publié.
3. ctem-private-dashboard.py --render joint exactement
   **source + type de scan + run_id**. Il refuse de promouvoir un succès
   historique si le dernier run est rouge, incomplet, périmé, sans artefact
   ou si le reçu est absent/doublonné.
4. Sorties *root privées* :
   /mnt/cpool/nabla-ops/reports/ctem/ctem-status.json et index.html.
   Aucune route WAN, aucun NFS, aucun upload GitHub pour ces sorties.
   L'export minimal est écrit atomiquement dans
   `/mnt/cpool/nabla-ops/reports/fastapi-ctem/ctem-status.json`
   (UID 999, 0600), seul répertoire CTEM monté en lecture seule par Sample
   sous `/run/nabla-ctem`. Les imports DefectDojo restent dans leur spool.
   Le rafraîchissement prépare les répertoires dédiés sans modifier les
   permissions de données préexistantes non vides ni déplacer les anciens rapports.
   Amass et checkdmarc écrivent sous `reports/ctem/amass` ; le binaire et la
   base Amass restent en place.
   Les reçus crypto historiques restent lisibles en l'absence du nouveau répertoire.
5. Le vrai traitement dans DefectDojo est **distinct** :
   API_ACKNOWLEDGED_UNVERIFIED n'est pas Processed. L'outil
   verify-defectdojo-test.py vérifie un Test existant par HTTPS
   avec jeton privé, en lecture seule et sur approbation explicite.

### Sémantique du tableau

- CI_SUCCESS = le workflow a réussi ; **pas** un scan complet.
- AWAITING_PRIVATE_EVIDENCE = le run et son artefact sont présents, pas
  de reçu correspondant en local.
- STAGED_NOT_VALIDATED = rapport local correspondant et frais, mais
  résultats, scope et éventuelle déduplication non certifiés.
- CI_FAILED / INCOMPLETE / STALE_OR_MISSING_REPORT /
  AMBIGUOUS_EVIDENCE / INVALID_EVIDENCE = **jamais** PASS.
- findings = null tant qu'un reçu valide manque : absence de donnée ≠ 0 vulnérabilité.
  Le vérificateur explicite écrit les compteurs Critical/High indexés (tous états,
  visibles par le jeton) sous `reports/ctem/verified`, liés au Test, engagement,
  run et SHA-256 ; ils expirent après 24 h. Ce ne sont ni des comptes de findings
  actifs seulement, ni une preuve de complétude ou de déduplication du scan.
  Les scans sans reçu compatible (dont le ZAP FastAPI) gardent des tirets.

## Réception sans modification ni import

Après fusion et mise à jour du checkout canonique sur TrueNAS :

~~~bash
cd /mnt/cpool/compose/nabla-compose

python3 scripts/security/report-github-controls.py --check
python3 scripts/security/reconcile-defectdojo-evidence.py --check
python3 scripts/security/ctem-private-dashboard.py --check
python3 scripts/security/refresh-ctem-private-evidence.py --check

python3 -m unittest \
  tests/test_security_control_rollup.py \
  tests/test_defectdojo_evidence_reconciliation.py \
  tests/test_ctem_private_dashboard.py -v

# Réception privée : ne lance aucun nouveau scan ni POST DefectDojo.
sudo python3 scripts/security/refresh-ctem-private-evidence.py --run

# Ne lire le rapport qu'en local, en tant que root.
sudo jq '{generated_at,github_report_fresh,private_report_fresh,totals,
  controls:[.controls[]|{id,coverage,import,run_id}]}' \
  /mnt/cpool/nabla-ops/reports/ctem/ctem-status.json
~~~

Le rafraîchissement est également branché **après** la collecte habituelle
dans run-nabla-github-app-cron.py --run. Il est exécuté même si une
collecte échoue, et l'échec du collecteur reste propagé. Ne pas configurer
un deuxième cron concurrent.

Pour préparer / activer le **cron natif existant** uniquement après
réception des droits et des artefacts :

~~~bash
python3 scripts/truenas/reconcile-defectdojo-artifact-cron.py --check
sudo python3 scripts/truenas/reconcile-defectdojo-artifact-cron.py --apply
# Uniquement après confirmation de l'app GitHub et des permissions.
sudo env DEFECTDOJO_GH_POLL_APPROVED=YES \
  python3 scripts/truenas/reconcile-defectdojo-artifact-cron.py --enable
~~~

Le Cron n'autorise **pas** l'import automatique dans DefectDojo.
--disable permet de stopper la collecte quotidienne en conservant
les rapports privés existants.

## Preuves manquantes avant clôture H13

- **Nuclei / ZAP / Trivy** : dernière run master concluante, artefact
  non expiré et rapport collecté correspondant au bon run.
- **Prowler Azure/Entra** : approbation du périmètre, identité à droits
  minimaux, run réel, rapport privé complet (aucun pilote live attesté).
- **Trivy Kubernetes** : scan Talos/cluster autorisé, rapport et provenance.
- **DefectDojo** : verify-defectdojo-test.py --verify pour chaque Test
  accepté, statut Processed, findings filtrés et vérification de la
  déduplication après reimport. Ne pas annoncer zéro findings par défaut.
- **Dependency-Track** : soumission de SBOM CycloneDX approuvé, statut de
  traitement et corrélation au composant/version du catalogue V2.
- **Plumber** : sonde de disponibilité + vérification PostgreSQL TLS 1.3,
  dans la supervision service et **hors** liste des scanners.

Aucune modification de secrets, de WAF, de périmètre de scan ou de réseau
n'est requise pour le dashboard. Les rapports complets restent sur TrueNAS.

### Extension cryptographique H13 (pilote, non réceptionnée)

Le rafraîchissement existant génère séparément `crypto-status.json` à partir
des reçus opérateur sous `/mnt/cpool/nabla-ops/reports/ctem/crypto` (repli historique en lecture seule) (root:root 0700, fichiers 0600).
Ce fichier n'est pas encore affiché dans le HTML et ne se mélange pas aux runs
GitHub : aucun import, résultat de vulnérabilité ou PASS implicite. Voir
[l'audit Crypto-Agility](homelab-crypto-agility-audit.md)
pour les pilotes ssh-audit, pqcscan et CBOMkit-Theia. Une absence de reçu est
NOT_RUN ; les reçus anciens, invalides ou incomplets restent distincts.


La jointure de `crypto-status.json` au catalogue Backstage V2 est
maintenant contrôlée **hors ligne** : `catalogRevision` doit égaler le
SHA-256 du graphe d'entités et `entityRef` doit être actif. Les vieux
reçus restent lisibles mais passent à `CATALOG_DRIFT` ou
`ENTITY_UNBOUND` ; ils ne contribuent pas aux compteurs de politique.
`runtime_binding_verified=false` reste obligatoire et interdit toute
conclusion sur l'état réel du service. Le contrôle est automatisé dans
le job `CTEM offline contracts` sans accès à TrueNAS.
