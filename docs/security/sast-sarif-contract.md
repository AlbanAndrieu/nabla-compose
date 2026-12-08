# H13 / SAST-01 — contrat inter-dépôts et pilote privé

**Décision opérateur du 08/12/2026 :** détecter, suivre et remédier avec des
modèles interchangeables. Périmètre pilote : FastAPI Sample. Ne pas modifier
l'ordre du portefeuille, les gates existantes ou le réseau. Aucun nouveau cron.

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
  `--strict`, `--no-rewrite-rule-ids`, `--metrics=off`,
  `--disable-version-check` et `--dataflow-traces`, jamais `--autofix`.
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
Contrôler le périmètre code-only (pas de secret/document), extraire le fix
sur un worker isolé, appliquer uniquement après admission, tester, rescanner
et proposer une Draft. Tests synthétiques avec dépôt Git local et schéma
officiel PASS ; scanner réel, application, contrôleur et runtime NOT_RUN.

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
