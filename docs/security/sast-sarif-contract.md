# H13 / SAST-01 — contrat inter-dépôts et pilote privé

**Décision opérateur du 08/12/2026 :** détecter, suivre et remédier avec des
modèles interchangeables. Périmètre pilote : FastAPI Sample. Ne pas modifier
l'ordre du portefeuille, les gates existantes ou le réseau. Aucun nouveau cron
(remplacé le 20/12/2026 : cron TrueNAS quotidien OpenGrep, voir plus bas).

## Standards et responsabilités

| Besoin | Format ou référentiel | Usage |
| --- | --- | --- |
| Résultat SAST et localisation | [OASIS SARIF 2.1.0 Errata 01](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html) | `ruleId`, `locations`, `codeFlows`, version du scanner et fingerprints |
| Comparaison entre scans | SARIF `fingerprints`, `baselineState` | `new`, `unchanged`, `updated`, `absent` ; absent ne signifie pas résolu |
| Proposition de correction | SARIF `fixes[].artifactChanges[].replacements[]` | Patch candidat, jamais application automatique |
| Classification | [CWE](https://cwe.mitre.org/), [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/) | Faiblesse et exigence; pas un identifiant unique |
| Vulnérabilités publiées | [CVE](https://www.cve.org/) et [FIRST CVSS 4.0](https://www.first.org/cvss/v4.0/) | Identifiant quand attribué, score/vecteur sourcé; ne pas inventer CVE/CVSS |
| Dépendances et exploitabilité | [CycloneDX SBOM/VEX](https://cyclonedx.org/capabilities/vex/) et purl | SCA/Dependency-Track, distinct du SAST |
| Accès agents | [MCP](https://modelcontextprotocol.io/) / LiteLLM | Interface d'outillage et choix du modèle, pas format de findings |

SARIF 2.1.0 Errata 01 est **le format d'échange privilégié** pour les scanners
source-code et leurs fixes, pas la base d'alertes ni un format obligatoire
pour DAST, SCA ou crypto. Conserver les rapports natifs et les reçus privés
existants. Ne pas convertir arbitrairement ZAP/Nuclei en SAST ni importer
deux fois les mêmes résultats. Comparer les règles et la portée: nouvelle
version, exclusions, fichier déplacé, scan partiel, suppression ou changement
d'empreinte peuvent créer une absence apparente. GitHub Code Scanning ne
consomme qu'un [sous-ensemble SARIF](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support).
Le JSON SARIF brut peut inclure des extraits de code, patchs et secrets.

## SAST-01 — lot initial

- Compose fournit **un seul** CLI offline `scripts/security/sast-sarif.py`
  (Opengrep SARIF 2.1.0), sans appel DefectDojo, IA ou GitHub.
- Le scan nécessite un clone jetable propre, un binaire Opengrep préinstallé,
  un fichier de règles local revu dont le SHA-256 est fourni explicitement,
  un réseau isolé sans egress ni accès HOME/secrets, et un répertoire neuf
  absolu hors du clone. Ne pas lancer dans la workstation HOME active.
- La commande utilise un HOME temporaire, une configuration locale,
  `--no-rewrite-rule-ids` et `--dataflow-traces`, jamais `--autofix`
  (Opengrep 2.x n'a plus `--metrics` ni `--disable-version-check` : ni
  télémétrie ni vérification de version, et le cron coupe le réseau). Depuis
  le 20/12/2026, plus de `--strict`, qui échoue sur un simple fichier non
  analysable (gabarit Helm) : le profil SARIF compte ces avertissements
  limités à un fichier (erreurs de syntaxe, « Internal matching error » d'une
  règle sur un fichier) dans `parse_warnings` et refuse toute autre notification.
  La sandbox réseau/CPU et les règles réelles restent à réceptionner.
- Les rapports et leur reçu `sast-receipt.json` restent privés (0700/0600,
  empreinte SHA-256, commit, dépôt, règles, version, profil), distincts des
  reçus d'import existants. Un échec conserve éventuellement le SARIF mais
  ne produit pas de reçu complet. Le reçu local n'est pas une attestation
  signée ni une mesure exhaustive de la couverture.
- La comparaison accepte le profil Opengrep uniquement (un run,
  invocation réussie sans notifications, `fingerprints.matchBasedId/v1`
  unique par règle), et des reçus concordants. Elle émet uniquement des
  compteurs `new`, `persisting`, `not_observed`, `with_fix`.
  `with_fix` indique une proposition présente, pas sa validité. Aucun
  rapprochement multi-scanner ou état de remédiation persistant n'est
  revendiqué. La présence de règles différentes ou de rapports incomplets
  bloque; la portée exacte des fichiers effectivement analysés reste à
  vérifier. `closure_authorized` est toujours false.

### Recette Workstation/Talos (à exécuter après revue)

Préparer deux clones isolés du même dépôt, sur deux commits connus, un
fichier YAML autonome de règles revues (sans récupération de règles à distance),
et épingler le binaire et le corpus par SHA. Depuis le clone Compose :

```bash
python3 scripts/security/sast-sarif.py scan \
  --root /absolute/isolated/fastapi-a \
  --output /absolute/private/sast-a \
  --project AlbanAndrieu/fastapi-sample \
  --scanner /absolute/verified/opengrep \
  --rules /absolute/reviewed/rules.yml --rules-sha256 "$APPROVED_RULES_SHA256"

# Rejouer pour fastapi-b et sast-b avec le même corpus et scanner.
python3 scripts/security/sast-sarif.py compare \
  /absolute/private/sast-a /absolute/private/sast-b
python3 -m unittest discover -s tests -p test_sast_sarif.py -v
```

Recevoir : cas vulnérable, déplacement de ligne, correctif, régression,
scan interrompu, corpus modifié, collision, non-publication du code.
Le pilote ne s'ajoute pas au CI obligatoire et ne modifie aucun import.

## SAST-01 — baseline OASIS et trajectoire Renovate du code source

Le sous-lot `baseline` produit un rapport SARIF dérivé et privé, jamais
un rapport complet à importer dans DefectDojo. Valide les deux entrées
et la sortie avec le [schéma JSON OASIS officiel épinglé](https://github.com/oasis-tcs/sarif-spec/blob/1742a253eb654bf8a4ed7c60eaef7412b2c23553/sarif-2.1/schema/sarif-schema-2.1.0.json)
(SHA-256 `c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e`).
Préinstaller hors ligne la dépendance revue `jsonschema` et placer les octets
exacts du schéma en local ; le CLI ne les télécharge jamais. Validation
structurelle Draft-04 et profil pilote, pas certification de toutes les
exigences sémantiques OASIS ou de la couverture scanner.

```bash
python3 scripts/security/sast-sarif.py validate /absolute/private/sast-a \
  --schema /absolute/reviewed/sarif-schema-2.1.0.json
python3 scripts/security/sast-sarif.py baseline \
  /absolute/private/sast-a /absolute/private/sast-b \
  --schema /absolute/reviewed/sarif-schema-2.1.0.json \
  --output /absolute/private/baseline.sarif
SAST_OASIS_SCHEMA=/absolute/reviewed/sarif-schema-2.1.0.json \
  python3 -m unittest discover -s tests -p test_sast_sarif.py -v
```

La commande `validate` vérifie le reçu, le profil et le schéma officiel,
et renvoie les compteurs et métadonnées de provenance (SHA, dépôt, version)
sans code, chemins de fichiers ni contenu de fix. La validation structurelle
du fix ne prouve ni son applicabilité ni la sécurité du patch.
Le parent de sortie doit déjà être privé (0700); fichier neuf 0600,
extérieur aux deux snapshots. Le rapport contient `baselineState`
(`new`, `unchanged`, `updated`, `absent`), règle et fingerprint natifs,
niveau, provenance des deux SHA et rapports; message générique, pas
de localisation, snippet ou patch. `updated` compare le message, niveau
et fixes (un déplacement de ligne seul ne change pas l'identité);
`absent` ne vaut jamais clôture. Le rapport natif reste la source de détail.
Les commandes historiques `scan` et `compare` gardent leur profil strict
sans validation exhaustive du schéma; une importation ou admission devra
exiger la validation OASIS et la preuve de couverture.

Trajectoire : comparer à chaque commit/cadence approuvée, stocker
findings et historique dans DefectDojo; prioriser les fixes déterministes
SARIF `fixes[].artifactChanges[].replacements[]`, sinon IA interchangeable
via LiteLLM. Vérifier la révision, le chemin relatif du clone et les
remplacements avant application en sandbox, jamais appliquer directement.
Associer un finding à une tâche active unique et à une Draft; la fermeture
est exclusivement le résultat du scan complet post-merge et de la
qualification humaine. Mesurer premier/dernier vu, backlog par sévérité,
régressions, âge et MTTR des corrections vérifiées, taux de correctifs
validés et coût/latence. Pas de nouveau scheduler ni double import.
Next gate : scanner réel et couverture, qualification de l'import
asynchrone/idempotent et test de réouverture; contrôle structurel des fixes
testé, vérification Git/applicabilité des patches et runtime NOT_RUN.

## SAST-01 — inspection locale du fix natif

`inspect-fix` sélectionne un finding par règle et fingerprint Opengrep dans
un snapshot validé OASIS, et une alternative SARIF explicite (index zéro
par défaut). Vérifie le SHA du commit, l'origine Git, le checkout propre,
les URI relatives directes et les blobs Git réguliers suivis. Simule en
mémoire les remplacements non chevauchants et bornés, sans écrire ni
exécuter le code. Profil conservateur : fichiers ASCII/LF, régions
ligne/colonnes explicites, 10 fichiers, 1 Mio par fichier, 100
remplacements par fichier ; les formats ou chemins non pris en charge
restent à revoir, **pas** assimilés à l'absence de fix.

```bash
python3 scripts/security/sast-sarif.py inspect-fix /absolute/private/sast-b \
  --schema /absolute/reviewed/sarif-schema-2.1.0.json \
  --root /absolute/isolated/checkout --rule-id "$PRIVATE_RULE_ID" \
  --fingerprint "$PRIVATE_FINGERPRINT" --alternative 0
```

Le reçu (privé) ne contient ni code, chemin, règle ou fingerprint brut ;
il lie le candidat au rapport, à la révision, à l'alternative et aux
hashes de contenu avant/après. `NATIVE_FIX_SIMULATED` ne prouve ni
sécurité, ni applicabilité hors de ce profil, ni réussite des tests.
`NO_NATIVE_FIX` autorise uniquement la préparation d'une proposition IA
par la factory après admission indépendante ; pas de lancement automatique.
`INCOMPLETE` interdit tout choix automatique et exige revue.
`apply_authorized=false`, `closure_authorized=false` toujours.

**Liaison finding (11/12)** : `finding_sha256` est le SHA-256 du tableau
JSON canonique `[project, ruleId, fingerprint]` (UTF-8, ASCII échappé,
séparateurs `,`/`:` sans espaces). Présent même pour `NO_NATIVE_FIX` ; stable
entre rapports pour une même identité native, distinct pour deux findings.
Le contrôleur OpenClaw doit reconstruire cette empreinte indépendamment
à partir du mapping DefectDojo/SARIF authentifié, pas recopier le reçu.
Les anciens reçus sans champ sont à régénérer; aucun droit n'est accordé.
Cette empreinte n'est pas une signature. Recette inter-dépôts et runtime NOT_RUN.
Contrôler le périmètre code-only (pas de secret/document), extraire le fix
sur un worker isolé, appliquer uniquement après admission, tester, rescanner
et proposer une Draft. Tests synthétiques avec dépôt Git local et schéma
officiel PASS ; scanner réel, application, contrôleur et runtime NOT_RUN.

## P0b — préparer et rapprocher un réimport DefectDojo (offline)

Le pilote cible exclusivement `AlbanAndrieu/fastapi-sample`, branche
`master`, entité active `component:default/fastapi-sample` du catalogue V2.
Le [parseur SARIF](https://docs.defectdojo.com/supported_tools/parsers/file/sarif/)
et le [réimport API v2](https://docs.defectdojo.com/import_data/import_scan_files/api_pipeline_modelling/)
doivent être qualifiés sur le digest exact de l'image installée. Utiliser
un Test dédié et stable, de type `Opengrep (SARIF)`, `scan_type=SARIF`.
Le contrôleur existant doit d'abord recevoir le Test et ses IDs, la
déduplication par empreinte native (dont déplacement de ligne et régression),
la couverture du corpus complet, l'exclusivité de l'écriture et l'historique
des imports. Ne pas modifier globalement l'algorithme de déduplication.

Deux fichiers JSON privés (0600) sont attendus :

- Binding v1 : `schema_version`, `project`, `entityRef`, `catalogRevision`,
  `branch`, `scope`, `rules_sha256`, `scanner_version`, `test_id`,
  `engagement_id`, `product_id`, `dojo_image_digest`, `scan_type`, `test_type`.
- Observation v1 : `schema_version`, `binding_sha256` (SHA-256 du JSON
  canonique), `report_sha256`, `revision`, `observed_at` (UTC, moins de 15 min),
  `branch_head`, les trois IDs, `test_type`, `dojo_image_digest`,
  `parser_fixture_verified`, `fingerprint_dedup_verified`,
  `coverage_reviewed`, `exclusive_writer_verified`, `history_complete`,
  `latest_import` (null ou reçu), `matching_revision_imports` (liste de reçus).
  Les reçus contiennent `import_id`, `state` (PROCESSED/PENDING/FAILED/UNKNOWN),
  `revision`, `report_sha256`. Les booléens ne constituent pas une preuve
  signée : ne jamais les fabriquer pour franchir la gate.

```bash
umask 077
set -o noclobber
python3 scripts/security/sast-sarif.py prepare-reimport /absolute/private/sast-b \
  --schema /absolute/reviewed/sarif-schema-2.1.0.json \
  --binding /absolute/private/test-binding.json \
  --observation /absolute/private/controller-observation.json \
  > /absolute/private/reimport-plan.json
```

Le plan `PREPARED_NOT_RUN` ne donne aucune autorisation d'import. Il décrit
un POST multipart vers `/api/v2/reimport-scan/`, Test explicite, rapport
natif complet, `background_import=false`, `auto_create_context=false`,
`close_old_findings=false`, `do_not_reactivate=false`. Le `build_id`
est une clé de corrélation déterministe, **pas** une garantie d'idempotence
serveur. Rejeu, conflit ou tentative en attente bloquent une nouvelle
soumission. Après timeout, aucune relance automatique; rapprochement humain.
Aucun changement de l'allowlist d'import existante ni appel réseau.

Après admission distincte et import réel par le contrôleur existant,
archiver des réponses authentifiées (historique `DD_TRACK_IMPORT_HISTORY`
activé et complet, y compris toutes les actions; vérifier l'API de la version
installée). Ne jamais remplacer l'ID `test_import_id` exact de la réponse
synchrone par le dernier import du Test. Un import asynchrone ou sans ID
reste à rapprocher; ne pas relancer.

```bash
python3 scripts/security/sast-sarif.py reconcile-reimport \
  --plan /absolute/private/reimport-plan.json \
  --response /absolute/private/import-response.json \
  --test /absolute/private/test-response.json \
  --history /absolute/private/test-import-response.json \
  > /absolute/private/sast-reimport.json
```

Le rapprochement vérifie le contexte, la déduplication terminée, le
Test `Processed`, l'ID exact, le commit, le build et les actions N/C/R/U.
`PROCESSED_OBSERVED_UNVERIFIED` est une observation locale; `RECONCILE_REQUIRED`
bloque les retries et `POLICY_VIOLATION_REVIEW_REQUIRED` signale une clôture
ou un paramètre contraire à la policy. Les actions C ne sont jamais des
résolutions vérifiées. Le reçu ne contient ni code, ni identifiants individuels
de finding. Provenance, runtime, autorisation de clôture et retry restent false.
Les métriques historiques (âge, MTTR, premier/dernier vu) restent à recevoir.
Tests synthétiques uniquement, aucun import ni déploiement.

## Suite coordonnée (H13 / H11)

1. Compose: vérifier le parseur installé (Opengrep natif via format
   Semgrep JSON ou SARIF après qualification), associer chaque repo à son
   `entityRef`/catalogRevision et à un Test stable distinct par scanner,
   branche et profil. Conserver `close_old_findings=false` tant que
   le test asynchrone bout-en-bout n'est pas reçu ; jamais de clôture
   depuis un diff, une PR ou un run incomplet. Vérifier la réouverture
   et les exceptions à expiration. DefectDojo est propriétaire du cycle
   de vie, pas le CLI pilote.
2. FastAPI: projection OWNER/SERVICE autorisée, agrégats par sévérité et
   état, âge, MTTR, premier/dernier scan, régressions et SHA; pas de détails
   source, doubles comptages ou état sain sans preuve.
3. OpenClaw: extension de pass-triage et adaptateurs OpenHands existants.
   L'admission vérifie l'identité finding/DefectDojo, le SHA exact, le repo,
   la Draft compatible et le budget. Le worker isolé lit exclusivement le
   clone autorisé. Modèles locaux par défaut selon la policy factory;
   routage cloud uniquement après décision distincte. Langfuse/Promptfoo:
   coût, tokens, durée, qualité des correctifs, sans prompts/code privés.
4. Workstation/dotfiles/YubiKey : scans des clones de code suivis seulement,
   jamais HOME, carte, identités, tokens, documents ni inventaires matériels.
5. Site Alban et Bababou : réutiliser le producteur et collecteur central.
   Alban CTEM affiche une projection agrégée, jamais les findings bruts.
   Pour Bababou, exclure les archives et pièces familiales à la source,
   aucune transmission de contenu ni modification de documents.
6. Remédiation : privilégier les correctifs de règle déterministes, sinon
   IA confinée. Produire patch SARIF ou Git diff lié au SHA et finding,
   test de régression et nouveau scan; aucun merge, changement d'état
   DefectDojo ou suppression de règle par l'agent. Le responsable valide
   la PR Draft et le scan complet après merge avant clôture.

Statut initial : source et fixtures, sans exécution scanner réel, sans
import ou déploiement. L2/L3 Workstation et recette runtime `NOT_RUN`.

## P1 — raccordement du mapping DefectDojo/SARIF à OpenClaw (14/12)

`prepare-finding-mapping` réutilise la validation OASIS, le profil de
fingerprints uniques et le rapprochement du Test Import exact. À partir du
GET privé archivé `/api/v2/findings/{id}/`, il exige un finding actif,
vérifié, statique, non mitigé, non dupliqué, non faux positif, non hors
périmètre et non couvert par une acceptation de risque. L'ID doit figurer
dans l'historique exact et `unique_id_from_tool` correspondre à un seul
fingerprint natif du rapport. Si le parseur installé transforme les IDs,
le pilote refuse : qualifier la version réelle plutôt que deviner.

```bash
python3 scripts/security/sast-sarif.py prepare-finding-mapping /absolute/private/sast-b \
  --schema /absolute/reviewed/sarif-schema-2.1.0.json \
  --plan /absolute/private/reimport-plan.json --response /absolute/private/import-response.json \
  --test /absolute/private/test-response.json --history /absolute/private/test-import-response.json \
  --finding /absolute/private/finding-response.json --finding-id "$FINDING_ID" \
  --output /absolute/private/mapping.json
```

La sortie privée exclusive 0600 correspond aux six champs attendus par
[OpenClaw #79](https://github.com/AlbanAndrieu/nabla-openclaw/pull/79),
`prepare-sast --mapping`. Ne pas transmettre ce fichier au LLM. Le reçu
stdout ne contient ni fingerprint brut, règle, code ni chemin. Le contrôleur
reste responsable de l'authentification des GET, de la fraîcheur, du dernier
import, du catalogue, de la tête Git et du contexte privé. Les archives
ne sont pas signées ; aucun droit d'exécution ou de publication n'est donné.
Réutilisation du module `nabla_ops/private_io.py` et du parser natif,
aucun nouvel outil/service. CODED ; tests ajoutés, recette réelle NOT_RUN.

Le workflow CTEM existant exécute désormais explicitement `tests.test_sast_sarif`
(y compris modification du test seul). Le test de raccordement utilise un
validateur simulé et de vrais fichiers privés ; la recette avec le schéma
OASIS épinglé reste conditionnée à `SAST_OASIS_SCHEMA`, jamais remplacée
par ce mock. Aucun téléchargement automatique de schéma ni scan CI.

## Cron TrueNAS quotidien OpenGrep sur les quatre dépôts (20/12/2026)

Décision du propriétaire du 20/12/2026 : elle remplace « Aucun nouveau cron »
du 08/12. Le cron réutilise `sast-sarif.py scan`, sans moteur concurrent.

- **Pins** : `config/security/opengrep-pins.json` (schéma 1, aussi lu par le
  runner security-audit de nabla-openclaw). OpenGrep **2.1.0** linux x86_64
  (2.2.0 a moins de 7 jours, `minimumReleaseAge` Renovate du dépôt), SHA-256
  `d6a68a84…8974` = digest de l'asset GitHub (la release ne publie pas de
  fichier de checksums) et signature cosign keyless vérifiée.
- **Règles** : `opengrep-rules@f1d2b562`, restreint par
  `scripts/security/vendor-opengrep-rules.py` aux règles `security` de niveau
  `ERROR` (python, javascript, typescript, dockerfile, bash,
  yaml/github-actions, generic/secrets ; aucune règle bash n'est `ERROR`),
  vendorisé dans `config/security/opengrep/rules.yml` (174 règles, licence
  LGPL 2.1 + Commons Clause copiée à côté). Rien n'est téléchargé à l'exécution.
  Trois règles sont exclues (clé privée, bloc PGP, webhook Slack) : leur motif
  littéral déclenche `detect-private-key` ou Betterleaks, qui couvrent déjà ces
  secrets dans chaque dépôt.
- **Lanceur** `scripts/security/run-opengrep-cron.py` (`--check` hors ligne,
  `--run` root) : binaire vérifié sous `/mnt/cpool/var/nabla/opengrep/<version>/`,
  clone `--depth 1` de `master` en répertoire jetable 0700, scan sous
  `unshare --net` (util-linux, base Debian de TrueNAS SCALE ; le scan reste
  un enfant direct du cron, sans unité systemd transitoire).
- **Minimisation** : `sarif_report_contract.minimize_opengrep` ne garde que le
  niveau `error`, le chemin relatif, la ligne, le `ruleId` et le message de la
  règle (jamais celui du résultat). Le validateur refuse `snippet`, `fixes`,
  `codeFlows`, `properties` et URI absolue.
- **Recette locale du 20/12** (binaire épinglé, `unshare -rn`, aucun import) :
  fastapi-sample 90, nabla-compose 109, nabla-site-alban 15,
  nabla-site-bababou 18 constats `error`. Runtime TrueNAS : `NOT_RUN`.
