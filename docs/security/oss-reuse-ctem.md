# H13 — Refactoring commun et réutilisation OSS des contrôles de sécurité

Revue du 12 décembre 2026. **Analyse des sources + préparation offline ; aucun runtime observé.**

## Politique de sélection

Ne retenir que des cœurs sous licence véritablement open source et des écosystèmes
largement adoptés : projet CNCF gradué, OWASP, standard ouvert international,
ou composant existant maintenu par une communauté reconnue. Une « majorité
de la communauté open source » n'est pas mesurable : ne pas inventer de
pourcentage. Éviter les éditions Pro/Enterprise non libres et tout nouveau
service sans justification de capacité CPU/RAM.

## Correspondance but commun → solution OSS

| Besoin commun | Projets / standard public | Choix et réutilisation |
| --- | --- | --- |
| Collecter, parser, filtrer et router les logs | [Fluent Bit](https://github.com/fluent/fluent-bit) (Apache-2.0, CNCF gradué) ; [OpenTelemetry Collector](https://github.com/open-telemetry/opentelemetry-collector) (Apache-2.0) ; [Vector](https://github.com/vectordotdev/vector) (MPL-2.0) | Ne pas réécrire un agent de collecte. **Fluent Bit prioritaire si un besoin volumique est prouvé**, OTel si déjà exploité ; aucun nouvel agent à ce stade. |
| Normaliser des événements de sécurité | [OCSF](https://github.com/ocsf/ocsf-schema) (Apache-2.0), OpenTelemetry (Apache-2.0) | OCSF = format d'échange externe candidat. Le JSON CTEM v1 est un simple contrat d'entrée **non certifié OCSF**, pas un nouveau standard. |
| SIEM, détection et recherche | [Wazuh](https://github.com/wazuh/wazuh) (GPL et licences des sous-composants), [OpenSearch](https://github.com/opensearch-project/OpenSearch) (Apache-2.0) | **Réutiliser l'existant** ; garder l'indexeur Wazuh version-coupled distinct de l'OpenSearch partagé. Forwarder Wazuh gated : ne pas l'activer implicitement. |
| Scanner HTTP et identifier son trafic | [OWASP ZAP](https://github.com/zaproxy/zaproxy) (Apache-2.0), [Nuclei](https://github.com/projectdiscovery/nuclei) (MIT), [httpx](https://github.com/projectdiscovery/httpx) (MIT) | Garder les scans existants ; httpx reste une préparation sans nouvelle campagne. Les headers ne prouvent jamais l'identité. |
| Unifier les findings SAST/DAST et leur cycle de vie | [SARIF](https://sarif.info/) (standard OASIS ouvert) et [DefectDojo Community](https://github.com/DefectDojo/django-DefectDojo) (BSD-3-Clause) | Un seul cycle de findings dans DefectDojo, avec contrôle du mapping repo/SHA/finding ; ne pas créer une seconde base de tickets maison. |
| SBOM et suivi continu des vulnérabilités | [CycloneDX](https://github.com/CycloneDX/specification) (OWASP/ECMA-424) et [Dependency-Track](https://github.com/DependencyTrack/dependency-track) (Apache-2.0) | Garder Dependency-Track existant et fournir CycloneDX ; ne pas reconstruire l'intelligence CVE dans les scripts Python. |
| Identifier les actifs / services | [Backstage](https://github.com/backstage/backstage) (Apache-2.0) et [NetBox](https://github.com/netbox-community/netbox) (Apache-2.0) | Backstage V2 = source canonique applicative ; NetBox = inventaire physique/réseau. Références stables, pas de troisième inventaire CTEM. |
| Mutualiser les règles déclaratives | [OPA](https://github.com/open-policy-agent/opa) (Apache-2.0, CNCF gradué) | Candidat si le nombre de règles justifie Rego ; **ne pas ajouter un service OPA** pour quelques validations Python locales. |
| Attester une provenance de build/scan | [in-toto](https://github.com/in-toto/in-toto) (projet CNCF) et spécifications SLSA | Préférer une attestation signée standardisée à une signature inventée. Un numéro de run et un SHA saisis restent des déclarations. |

Les règles SigmaHQ sont sous [Detection Rule License](https://github.com/SigmaHQ/sigma/blob/master/LICENSE),
qui mérite une revue spécifique : ne pas les réutiliser automatiquement
sous la contrainte stricte « uniquement open source ». Les offres commerciales
de ces projets ne sont **pas** des dépendances autorisées par ce tableau.

## Patterns observés et refactoring effectivement implémenté

Deux outils préexistants, correlate-scan-edge-events.py et
normalize-traefik-scan-logs.py, dupliquaient les mêmes contrôles I/O :

1. Lecture d'un fichier propriétaire 0600, régulier, limité en taille,
   sans suivre les liens symboliques, même lors d'une substitution de fichier.
2. Refus des clés JSON dupliquées et absence de données brutes dans les erreurs.
3. Création exclusive d'un reçu 0600 à taille bornée, sans remplacement
   des rapports déjà acceptés ni conservation de sortie partielle.

Le module commun scripts/security/scan_evidence_io.py extrait **uniquement**
ces garanties génériques. La grammaire des identifiants de run, dépôts
et outils reconnus est aussi isolée dans
scripts/security/scan_identity_contract.py : elle sert aux headers HTTP,
à la sélection Traefik et à la corrélation sans changer leurs périmètres.
Un marqueur suspect ou inconnu n'est pas assimilé à un scan légitime. La logique métier de chaque outil reste autonome :
modes Traefik/cloudflared, attribution, règles de temps et de périmètre,
projections minimales, décisions WAF. Aucun changement de schéma CTEM v1.
Ce module n'est **pas** un collecteur : pour les pipelines à fort volume
utiliser Fluent Bit, OTel Collector ou Vector après vérification des ressources.

## Roadmap et réception

La priorité du portefeuille reste **H17 → H05 → H13**. Cette tranche H13
est une préparation sans prise de priorité sur les recettes H17 et H05.

- CODED : module I/O commun + tests + CI + matrice OSS.
- TESTED : seulement les tests synthétiques exact-SHA réellement verts.
- DEPLOYED/ACCEPTED : NOT_RUN (preuves WAN, WAF, Traefik, TrueNAS,
  compatibilité de la chaîne de proxys, propriété de l'egress IP).

Prochaine étape opérationnelle : obtenir un export très court et privé des
outils **déjà déployés**, confirmer les champs réellement présents,
rechercher le run/SHA/IP source indépendamment des en-têtes puis rapprocher
les décisions WAF sans supprimer ni contourner les règles existantes.
Évaluer Fluent Bit **uniquement** si l'ingestion régulière ne peut pas
être satisfaite par le collecteur Wazuh/OpenSearch déjà installé.

Commandes de recette sur un vrai clone (sans réseau pour les unitaires) :

    python3 -m unittest tests.test_scan_evidence_io tests.test_scan_identity_contract tests.test_scan_attribution tests.test_scan_edge_correlation tests.test_traefik_scan_log_projection -v
    python3 scripts/security/correlate-scan-edge-events.py --check
    python3 scripts/security/normalize-traefik-scan-logs.py --check

Non-objectifs : nouveau SIEM, nouvel inventaire, migration de stockage,
exposition LAN/WAN, installateur d'outil tiers, WAF allowlist, réactivation
de services stoppés, import DefectDojo, scan live, merge ou déploiement.
