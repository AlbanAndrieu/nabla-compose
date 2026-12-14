# Audit cryptographique du homelab — Crypto-Agility / PQC

Date : 30 novembre 2026. Propriétaire : H13 (CTEM), avec H04 (ingress), H09
(PostgreSQL), H10 (TrueNAS et stockage) et H16 (IAM/PKI). Backlog unique :
[portefeuille](../roadmap-portfolio.md). Périmètre : démarrage de l'inventaire
cryptographique, **pas un pentest complet ni une certification**.

## 1. État de l'évidence

- Source examinée : `master` / `0.136.2`, SHA
  `8529017434c366fd6cc81156c8febae6b64f85b9` ; clone Git sans checkout ni
  submodule, lecture seule, `AGENT_EXECUTION_MODE=offline`.
- Analyse lexicale : 883 fichiers texte non vides éligibles, 203 occurrences
  réparties sur 95 fichiers. Chaque occurrence est une paire règle/emplacement,
  pas un actif unique, une vulnérabilité ou une exposition.
- Aucun accès LAN, aucun scan réseau, aucun secret lu depuis l'infrastructure,
  aucune rotation, aucun déploiement. Runtime `NOT_RUN`. Les tests synthétiques
  de projection (5 tests) passent ; gates dépôt L2/L3 `NOT_RUN` (mise absent,
  sandbox réseau isolé non disponible). Pas de validation indépendante des
  hypothèses runtime, pas de constat de vulnérabilité confirmé dans ce passage.
- Les alertes récentes sur RSA/cryptanalyse IA ne constituent pas une preuve
  technique de compromission. Au 30/11, la
  [déclaration CIRG](https://cirg.org/statements/1/) était encore non publiée.
  Si une publication validée vise une primitive utilisée ici, accélérer le
  triage de l'actif et demander une décision de changement, sans réécrire
  arbitrairement les algorithmes de protocoles interopérables.

### Résultat du scan statique initial

| Règle | Occurrences | Qualification initiale |
| --- | ---: | --- |
| `hash-256` | 187 | 100 indices de contexte digest/checksum, 1 SCRAM, 86 à contextualiser ; pas de défaut SHA-256 présumé |
| `classical-asymmetric` | 9 | P-256 (2), FIDO2/Ed25519 et approbations SSH (7) ; migration PQC à planifier, pas une clé compromise |
| `symmetric-256` | 3 | Métadonnées de la clé AES-256 DefectDojo (3 références à une même variable, pas trois clés) |
| `legacy-hash` | 2 | HMAC-SHA1 Freebox (protocole), suffixe `.md5` ignoré dans un ancien script pfSense |
| `verification` | 2 | Contrôles négatifs intentionnels (Talos/Kubara et PostgreSQL) |
| `legacy-cipher`, `legacy-tls`, `symmetric-128`, `hash-384-512`, `pqc-kex`, `pqc-signature` | 0 | Aucun marqueur par ces règles dans le périmètre ; **pas une preuve d'absence** |

Les compteurs sont reproductibles avec le SHA ci-dessus. Les preuves locales
sont des lignes et identifiants de règles, sans extrait de source ni clé. Les
motifs ne couvrent pas l'ensemble des API, paramètres par défaut, bibliothèques
binaires, certificats, runtime, secrets, images, données chiffrées ou firmwares.
Les règles ne font pas d'analyse AST ni de flux ; les commentaires de ligne
sont ignorés mais les chaînes de tests et listes de refus peuvent être relevées.
Les digests OCI `sha256:` et checksums doivent rester compatibles avec leurs
formats. Une migration de SHA-256 n'est pas imposée par le NIST pour ces usages.

### Observations source qualifiées (pas de preuve runtime)

| ID | Preuve au SHA audité (chemin:ligne) | Décision / preuve attendue | Priorité de vérification |
| --- | --- | --- | --- |
| CR-01 | `scripts/truenas/enable-postgres-tls.sh:116,128` : génération CA et serveur EC P-256, CA 3650 j/serveur 825 j ; `:68,158` TLS 1.3 | NIST IR 8547 FIPS 204/205 : préparer le cycle PKI, enregistrer durées et algorithmes réels, double confiance et rollback ; mesurer KEX séparément. Pas de rotation immédiate | P1 |
| CR-02 | `scripts/entra/approval.py:21`, `scripts/entra/sign-approval.sh:11,13`, `.github/workflows/entra.yml:101,184` et `config/truenas/kill-switch.yml:95,96` : FIDO2 SSH Ed25519 imposé/référencé | Signature classique vulnérable à un futur CRQC ; préserver YubiKey, contrôle humain et break-glass. Étudier signatures hybrides/alternatives, support matériel et vérificateurs avant toute migration | P1 |
| CR-03 | `scripts/pfsense/freebox-edge.py:97` : HMAC avec SHA-1 pour challenge Freebox | [API officielle FreeboxOS](https://dev.freebox.fr/sdk/os/login/) confirme HMAC-SHA1 ; vérifier état du firmware et alternatives ; collision SHA-1 sans clé ne démontre pas une forge HMAC. Ne pas substituer SHA-256 sans support serveur. Limiter accès / durée d'exposition du token | P1 |
| CR-04 | `scripts/pfsense/diagnose-pfblocker-unbound-whatsapp.sh:235` : filtre suffixe .md5 ; pfSense retiré | Faux positif lexical pour cet usage, hors runtime actif | Clos pour cette occurrence |
| CR-05 | `scripts/talos/audit-kubara-integration.py:139` et `scripts/truenas/enable-postgres-tls.sh:98` : recherche de `insecureSkipVerify=true` et test volontaire `sslmode=disable` | Tests/contrôles négatifs, pas paramètres de production. Conserver et vérifier les refus. Talos peut être arrêté | Clos lexicalement, runtime NOT_RUN |
| CR-06 | `apps/traefik/compose.yml:62-76` : HTTPS, vérification des backends TLS activée, resolver Let's Encrypt | Vérifier tous les segments Cloudflare/Traefik/origines et les éventuelles surcharges `serversTransport`. TLS 1.3 ne prouve pas un KEX PQC ni une signature PQC | P0 |
| CR-07 | `config/secrets/manifest.json:762-764` : métadonnée AES-256 DefectDojo | Vérifier module/mode/key lifecycle sans extraire la clé ; ne pas assimiler nom à protection effective | P1 |
| CR-08 | `docs/roadmap-portfolio.md` H09 : relevé daté du 21/11 TLS 1.3, `hostssl`, SCRAM-SHA-256 ; `docs/security/postgresql-fips-tls13-vault-oauth-20261110.md` | SCRAM-SHA-256 à conserver ; `verify-full`, CA et SAN, rotation des clients et négatifs attestés dans H09 ; les preuves datées ne sont pas des observations actuelles | P1 |

P0/P1 indiquent l'ordre de vérification et non une sévérité CVSS. Aucun résultat
n'autorise à déclarer une compromission ou à arrêter les services.

## 2. Référentiel de décision (versionné, 30/11/2026)

| ID politique | Contrôle / recommandation | Traitement |
| --- | --- | --- |
| ANSSI-HASH | [Guide ANSSI mécanismes v3.00](https://messervices.cyber.gouv.fr/documents-guides/anssi-guide-mecanismes-crypto-3.00.pdf), RègleHachage et RecoPQHachage : empreinte ≥ 256 bits en règle générale ; ≥ 384 bits recommandé pour sécurité PQ (exceptions documentées pour certains schémas), cf. [guides](https://messervices.cyber.gouv.fr/guides/mecanismes-cryptographiques) | Remplacer MD5/SHA-1 lorsqu'ils assurent une propriété de sécurité incompatible ; SHA-256 classique acceptable selon usage ; SHA-384/512 ou SHA3-384 pour nouvelle fonction de hachage résistante aux collisions à long terme, si protocole compatible. HMAC/KDF et signatures évalués séparément |
| ANSSI-SYMMETRIC | [Avis ANSSI PQC](https://messervices.cyber.gouv.fr/guides/avis-de-lanssi-sur-la-migration-vers-la-cryptographie-post-quantique-0), cible AES-256 ou marge équivalente ; guide v3.00 | Retirer DES/3DES/RC4 en sécurité, privilégier AEAD AES-256-GCM ou primitive reconnue selon contexte ; AES-128 n'est pas cassé. Contrôler mode, nonce, key wrapping/entropie et KDF, pas la longueur seule |
| ANSSI-TLS | [Transition post-quantique de TLS 1.3](https://messervices.cyber.gouv.fr/guides/Transition-post-quantique-protocole-TLS-1-3) | Pas de SSL/TLS 1.0/1.1 ; TLS 1.3 cible (TLS 1.2 durci seulement pour compatibilité justifiée), vérifier CA/hostname et AEAD, négociation KEX hybride compatible |
| NIST-8547 | [NIST IR 8547 final, 27/10/2026](https://doi.org/10.6028/NIST.IR.8547) | RSA/DH/ECC asymétriques classiques : dépréciation après 2030, abandon pour nouvelles protections après 2035 selon guidance NIST ; ML-KEM (FIPS 203), ML-DSA (FIPS 204), SLH-DSA (FIPS 205). ML-KEM-768 est le choix par défaut NIST ; politique ANSSI d'hybridation selon contexte. Le NIST ne prévoit pas actuellement de remplacer les primitives symétriques modernes pour PQC |
| AGILITY | [NIST CSWP 39 upd1](https://csrc.nist.gov/pubs/cswp/39/upd1/considerations-for-achieving-crypto-agility/final), [NCCoE Crypto Discovery](https://pages.nist.gov/nccoe-migration-post-quantum-cryptography/) | Inventaire vivant, composants/données, calendrier, propriétaires, dépendances, négociation sûre, tests d'interopérabilité et rollback |
| BSI | [TR-02102-1 (édition 2025-01 consultée)](https://www.bsi.bund.de/SharedDocs/Downloads/EN/BSI/Publications/TechGuidelines/TG02102/BSI-TR-02102-1.pdf?__blob=publicationFile) et [TR-02102-2 TLS](https://www.bsi.bund.de/SharedDocs/Downloads/DE/BSI/Publikationen/TechnischeRichtlinien/TR02102/BSI-TR-02102-2.pdf?__blob=publicationFile&v=11) | Comparer paramètres, durée et usages ; ne pas réduire la politique à RSA-2048 vs RSA-3072. Une augmentation de taille RSA seule ne résout pas la menace Shor |
| EU-PQC | [Feuille de route UE](https://digital-strategy.ec.europa.eu/en/library/coordinated-implementation-roadmap-transition-post-quantum-cryptography), [annonce UE](https://digital-strategy.ec.europa.eu/en/news/eu-reinforces-its-cybersecurity-post-quantum-cryptography) | Démarrage 2026 ; priorité infrastructures critiques / usages à haut risque d'ici fin 2030. Cibles de planification, pas obligation générale de remplacer toutes les primitives |
| DORA | [Règlement délégué (UE) 2024/1774 art. 6 et 7](https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX%3A32024R1774) | Politique cryptographique fondée sur risques, évolution de la cryptanalyse, gestion des clés sur le cycle de vie, justification des mesures compensatoires. Référence de maturité volontaire pour homelab ; obligations applicables selon périmètre entité financière, pas au homelab par défaut |
| CIS / OWASP | [CIS v8.1 3.8, 3.9, 3.10, 3.11](https://www.cisecurity.org/controls/cis-controls-navigator), [OWASP A04:2025 Cryptographic Failures](https://top10.owasp.org/2025/A04_2025-Cryptographic_Failures/) | Cartographie flux, chiffrement transit/repos/support amovible, vérification de confiance, gestion nonces/KDF/entropie ; distinguer CVE, écart de politique et opportunité de migration |
| ISO / CSF | [ISO/IEC 27001:2022](https://www.iso.org/standard/27001) annex A.8.24 et [27002:2022](https://www.iso.org/standard/75652.html), [NIST CSF 2.0](https://doi.org/10.6028/NIST.CSWP.29) ID.AM, PR.DS-01/02 | Inventaire, politique et contrôles cryptographiques, données au repos/en transit, revue des exceptions ; correspondance de contrôle, pas une certification |

Le hachage de mots de passe (Argon2id, scrypt, PBKDF2 selon politique) ne se
remplace pas par un SHA-384 rapide. HMAC-SHA1 imposé par protocole/TOTP n'a pas
la même propriété que SHA-1 dans une signature ; prévoir revue et exception.
NIST FIPS 203/204/205 définissent des algorithmes ; FIPS 140-3 concerne les modules
validés. Un scan, une version d'OpenSSL ou un mode FIPS ne certifie pas un système.
Une recommandation de paramètres ne suffit pas sans preuve d'implémentation.

## 3. Matrice de collecte et couverture

| Surface / propriétaire | Preuves nécessaires (non secrètes) | Outil / méthode | État |
| --- | --- | --- | --- |
| Edge WAN Cloudflare (H04) | TLS, suites, groupes KEX annoncés et négociés, certificat/chaîne, date, SNI ; distinguer mode edge/Access | testssl.sh existant, pqcscan ; export Cloudflare en lecture seule pour le mode Tunnel | NOT_RUN |
| LAN Traefik, ingress Talos/Kubara (H04/H01) | Même preuve par listener autorisé, contrôle CA backend, HTTP interne vs HTTPS ; inventorier trois segments distincts client→edge, tunnel, proxy→origine | testssl.sh/pqcscan, OpenSSL, config versionnée, tests négatifs existants | NOT_RUN |
| TrueNAS + workstation SSH, GitHub (H10/H16) | Offre KEX, négociation hybride, host-key et user-key distinctes, MAC/cipher, version | ssh-audit et pqcscan SSH, `ssh -Q kex` pour capacités client, config effective côté propriétaire | NOT_RUN |
| PostgreSQL (H09) | `pg_stat_ssl`, TLS/cipher, verify-full client, SAN/CA, KEX et signature du certificat, SCRAM fixe | requêtes et `enable-postgres-tls.sh --check` existants, OpenSSL STARTTLS PostgreSQL sous autorisation | Historique + source ; NOT_RUN |
| Vaultwarden, Vault, IAM, YubiKey (H03/H16) | KDF/paramètres, auth JWT/JWK, algos/expiration PKI et clés, mécanisme d'escrow, matériel/firmware | métadonnées en lecture seule, pas de dump coffre ni secret ; pilotes Ed25519 | NOT_RUN |
| ZFS, LUKS2, Garage, sauvegardes (H02/H10) | mode et hiérarchie des clés, KDF, chiffrement dataset/document, restauration et horizon de confidentialité | métadonnées TrueNAS/ZFS/LUKS sur poste autorisé, tests de restauration existants ; jamais dump de clés | NOT_RUN |
| Images, applications, agents IA, CI/IaC (H13) | Bibliothèque/version, crypto API, provenance image digest, SBOM/CBOM, vulnérabilités connues | scan lexical, Sonar Cryptography, CBOMkit-theia, Semgrep, Trivy/SBOM existants | Source partielle ; autres NOT_RUN |
| Systèmes retirés/arrêtés (pfSense, autres), appareils Freebox/R7000/IoT | État opérationnel du catalogue V2, firmware documenté, protocoles imposés et exceptions | inventaire versions/contrats, pas de réveil automatique | NOT_RUN / retired selon catalogue |

## 4. Scanners open source retenus

| Outil | Fonction | Intégration proposée / limite |
| --- | --- | --- |
| [testssl.sh](https://github.com/testssl/testssl.sh) | Protocoles, suites, certificats et défauts TLS | Réutiliser [run-public-tls-audit.py](../../scripts/security/run-public-tls-audit.py) et son contrat de projection, sans doublon. Vérifier la version et le support des groupes PQC ; ne pas confondre edge et origine. La projection actuelle ne conserve que id/sévérité, insuffisant pour algorithmes/certificat ; preuve privée supplémentaire nécessaire |
| [ssh-audit](https://github.com/jtesta/ssh-audit) | SSH KEX, clé hôte, MAC, cipher, JSON ; versions récentes avertissent sur KEX sans PQC | Scan ponctuel poste, un serveur autorisé à la fois, `--skip-rate-test`, pas de DHEat ni de test de débit |
| [pqcscan](https://github.com/anvilsecure/pqcscan) | Offre PQC TLS/SSH, JSON et HTML | Jalon pilote séparé, rapport privé ; annoncer un groupe ne démontre ni la négociation ni l'authentification PQC. Outil explicitement listé dans la FAQ NCCoE |
| [CBOMkit / Sonar Cryptography](https://github.com/cbomkit/sonar-cryptography) | Inventaire crypto du code, CycloneDX CBOM | Utiliser SonarQube existant, activer la règle Cryptographic Inventory après revue de compatibilité, périmètre/langages et coût ; aucun plugin installé dans ce passage |
| [CBOMkit-theia](https://github.com/cbomkit/cbomkit-theia) | Certificats/config crypto dans images/répertoires, CBOM 1.6 | Pilote hors TrueNAS sur export d'image OCI autorisé ; restreindre plugins aux certificats/config (désactiver détection de secrets/keys), pas de socket Docker sur scanner et aucun montage des datasets |
| [Semgrep CE](https://github.com/semgrep/semgrep) | Détection contextuelle API crypto faibles | Vérifier règles/licence et versions, cache local, pas d'upload ; complément AST aux motifs IaC ; ne classe pas la totalité des usages PQC |
| Trivy/SBOM et Dependency-Track | CVE et composition des bibliothèques | Reprendre `generate-homelab-sbom.sh` et `scan-repo-trivy.py` ; ne prétendent pas voir les algorithmes négociés. Tester séparément la prise en charge des `cryptographic-asset` CBOM par Dependency-Track 5.2, ne pas supposer le support |

Avant installation : sélectionner versions/digests immuables et licences, vérifier
support format/algorithmes, scanner outils et images, prévoir budget CPU/RAM
sur workstation/devbox et permissions réseau. Aucun paquet installé sur TrueNAS
ou Talos. Aucun nouveau service ni daemon ajouté par cette phase.

## 5. Recette reproductible et réversible

### L1 : source seule (hors réseau, pas de dépendance Python)

Depuis le checkout du dépôt contenant le script :

```bash
umask 077
mkdir -p "${XDG_STATE_HOME:-$HOME/.local/state}"
OUT="$(mktemp -d "${XDG_STATE_HOME:-$HOME/.local/state}/nabla-crypto.XXXXXXXX")"
python3 scripts/security/audit-crypto-inventory.py \
  --repo . --ref 8529017434c366fd6cc81156c8febae6b64f85b9 \
  > "$OUT/source-inventory.json"
python3 -m unittest discover -s tests -p test_crypto_inventory.py
```

Pour une nouvelle référence, adapter le SHA explicitement. Le JSON est un inventaire
interne, **pas** un CBOM validé ni un rapport SARIF. Un échec retourne un code
non nul : ne jamais interpréter un fichier vide, absent ou incomplet en « 0 ».
Une occurrence nouvelle doit être revue, pas bloquée mécaniquement sur SHA-256.
Le scan utilise uniquement les blobs du commit, jamais l'arbre de travail,
exclut docs, tests, exemples et certains chemins de secrets/fixtures ; certains
mécanismes indirects, noms atypiques ou extensions non incluses restent hors
couverture. Pas de shell externe ni de contenu source dans le JSON.

### L2 : phase pilote poste avec accès autorisé (NOT_RUN)

Attendre la revue des outils et autorisation de cibles uniques ; observer le
catalogue V2 et FastAPI TrueNAS selon AGENTS.md. Préparer une liste privée
`entityRef` + `catalogRevision` + segment + cible + propriétaire ; ne pas
scanner de sous-réseau, de tiers, de CDN IP partagée, de cible retirée, ni de
service non approuvé. Pas de scan actif depuis la CI publique par défaut.
Le propriétaire de chaque segment confirme disponibilité et fenêtre. Exemples
pour **une cible** explicitement validée, avec versions des outils épinglées :

```bash
# TARGET_TLS = nom DNS approuvé avec port ; TARGET_SSH = hôte approuvé (sans port).
# SSH_PORT = port réel autorisé. OUT = répertoire privé créé à l'étape L1.
timeout 180 pqcscan tls-scan -t "$TARGET_TLS" -o "$OUT/pqc-tls.json"
timeout 60 ssh-audit --skip-rate-test -t 10 -j -p "$SSH_PORT" "$TARGET_SSH" \
  > "$OUT/ssh-audit.json"
timeout 180 pqcscan ssh-scan -t "$TARGET_SSH:$SSH_PORT" -o "$OUT/pqc-ssh.json"
```

Le scan TLS existant contient une liste fixe multi-hôtes, y compris frontends
hébergés : examiner les autorisations et chaque cible avant de lancer ce
wrapper ; ne pas l'exécuter automatiquement. Comparer l'offre d'algorithmes à un
handshake réel (p. ex. `openssl s_client` avec groupe hybride supporté, contrôle
hostname/CA et SNI) avec preuve d'échec distincte si non supporté. Ne pas lire les
certificats privés, JWT, headers d'auth, clés SSH/CA, `acme.json`, dumps coffre,
keyslots LUKS bruts, valeurs Terraform ou variables d'environnement.

### L3 : fusion CBOM, politique, CTEM (planifiée)

```mermaid
flowchart LR
  A[Git / IaC / Sonar] --> C[CBOM / preuves privées]
  B[SSH / TLS / images] --> C
  C --> D[Normalisation et politique ANSSI NIST BSI]
  E[Backstage V2: entityRef + catalogRevision] --> D
  D --> F[Revue humaine: usages, exceptions, impact]
  F --> G[CTEM / DefectDojo: écarts confirmés]
  F --> H[CBOM / SBOM: Dependency-Track si compatible]
  G --> I[Indicateurs agrégés privés]
  H --> I
```

Champs : `entityRef`, `catalogRevision`, source SHA ou image digest, outil/version,
heure UTC, vantage, segment, algorithme/famille, usage (KEX/signature/chiffrement/
hash/MAC/KDF), rôle clé, paramètres non secrets, données/horizon de confidentialité,
règle + version, preuve + confiance, décision et échéance, propriétaire.
Dédupliquer par entité/segment/usage/algorithme/règle (et identifiant stable
non secret de l'actif) ; conserver historique de la preuve. HNDL = sensibilité
et durée des données + temps de migration ; une signature n'est pas un risque
HNDL au sens confidentialité mais peut compromettre l'intégrité à long terme.

Valider le CBOM CycloneDX 1.6 ou 1.7 suivant compatibilité explicite
([CycloneDX CBOM](https://cyclonedx.org/capabilities/cbom/)). Tester un CBOM
synthétique avec un crypto-asset d'abord ; conserver inventaire privé si
consommateur ne supporte pas le type. Contrôler parseurs DefectDojo et
anti-doublons avec un rapport synthétique, ensuite importer uniquement les écarts
qualifiés après approbation. Ne pas injecter les 203 marqueurs comme findings.
Réutiliser [chaîne CTEM privée](ctem-private-dashboard.md) ; ne pas copier
les rapports bruts dans GitHub public, artifacts publics, pages de site ou
métriques labelisées par clé. Le futur stockage TrueNAS suit cette chaîne
privée, après vérification ACL/permissions, rétention et approbation du propriétaire.

Indicateurs : nombre d'entités actives dans périmètre V2, nombre correctement
observées par segment, nombre non observées (`NOT_RUN`/`DENIED`/stale), taux de
couverture (dénominateur explicite, jamais zéro par défaut), actifs à forte
priorité HNDL, écarts classiques confirmés, taux de KEX hybrides effectivement
négociés, signatures classiques restantes, exceptions avec échéance, âge preuve.
Ne pas agréger avec un score global de « quantum safe » avant couverture fiable.

## 6. Critères de clôture du premier lot H13

- [x] Source et version identifiées ; premiers marqueurs classés ; règles et
  scans open source documentés ; analyse reproductible sans réseau.
- [ ] 86 marqueurs SHA-256 sans indice de contexte revus (usage réel, non-secret).
- [ ] Versions/outils retenus validés, pilote privé TLS et SSH sur une cible de
  chaque segment autorisé, capture et distinction support/négociation/signature.
- [ ] Inventaire non-secret chiffrement au repos, KDF, PKI et firmware matériel.
- [ ] CBOM validé et jointure catalogue V2 ; importer uniquement constats
  confirmés, déduplication et contrôle absence de fuite.
- [ ] Plan de migration par actif, compatibilité partenaires, test restauration
  et rotation avec double confiance / rollback. Aucun `apply` implicite.
- [ ] Réévaluer NIST/ANSSI/BSI et CIRG lorsque la cryptanalyse est publiée.

## 7. Intégration progressive aux scans CTEM — 30/11/2026

Premier lot CODED (recette NOT_RUN) : [crypto-scan-evidence.py](../../scripts/security/crypto-scan-evidence.py)
normalise les reçus privés ssh-audit, pqcscan SSH, pqcscan TLS et CBOMkit-Theia.
Le rafraîchissement CTEM existant produit séparément `crypto-status.json`
à partir des reçus sous `ctem-evidence/crypto` ; aucun nouveau cron, scan
automatique ou POST DefectDojo. Les reçus sont des déclarations opérateur,
non une preuve indépendante de l'exécution, de la jointure catalogue ou de
la conformité. Un JSON PQC non vide ne prouve pas le support ; un CBOM nécessite
encore validation de schéma et vérification des actifs.

### Pilote workstation (manuel, une cible approuvée par commande)

Utiliser des versions et digests vérifiés, un compte sans privilèges, une cible
validée dans le catalogue V2 et un répertoire privé. Les interfaces sont
documentées par [ssh-audit](https://github.com/jtesta/ssh-audit),
[pqcutils](https://github.com/anvilsecure/pqcutils) et
[CBOMkit-Theia](https://github.com/cbomkit/cbomkit-theia).
Aucun test de charge, aucune plage réseau, aucun scan en CI publique.

```bash
umask 077
OUT="$(mktemp -d)"
mkdir -m 700 "$OUT/receipts"
# Définir les variables TARGET_SSH, SSH_PORT, TARGET_TLS (host:port),
# ENTITY_REF, CATALOG_REVISION et les versions réelles des outils.
RC=0
timeout 60 ssh-audit --skip-rate-test -t 10 -j -p "$SSH_PORT" "$TARGET_SSH" > "$OUT/ssh.json" || RC=$?
python3 scripts/security/crypto-scan-evidence.py --stage ssh-audit \
  --raw "$OUT/ssh.json" --evidence-dir "$OUT/receipts" \
  --entity-ref "$ENTITY_REF" --catalog-revision "$CATALOG_REVISION" \
  --segment lan-ssh --version "$SSH_AUDIT_VERSION" --exit-code "$RC" \
  --observed-at "$(date -u +%FT%TZ)"
# PQC : même contrat de reçu, segment/entité propres à chaque cible.
timeout 180 pqcscan ssh-scan -t "$TARGET_SSH:$SSH_PORT" -o "$OUT/pqc-ssh.json"
timeout 180 pqcscan tls-scan -t "$TARGET_TLS" -o "$OUT/pqc-tls.json"
# Theia : uniquement copie expurgée, isolée du réseau, sans socket Docker.
# Pas de montage secrets/datasets ; plugins keys et secrets exclus.
timeout 180 cbomkit-theia dir "$REVIEWED_EXTRACT" -p certificates -p opensslconf > "$OUT/cbom.json"
# Pour CHAQUE scan, relever le vrai code de sortie immédiatement et stage
# avec --stage pqcscan-ssh / pqcscan-tls / cbomkit-theia,
# --raw correspondant, --segment lan-ssh / wan-edge / directory, etc.
python3 scripts/security/crypto-scan-evidence.py --report --evidence-dir "$OUT/receipts"
```

Le transfert des reçus vers TrueNAS doit être explicite, par canal opérateur
autorisé, en root:root 0600 dans un répertoire root 0700 ; aucun rapport brut
dans Git ou Slack. Conserver le rapport brut privé associé au SHA-256 lorsqu'il existe. Si un
scan échoue sans rapport, stage avec le code de sortie non nul et le chemin
attendu : le reçu INCOMPLETE/NO_REPORT remplace le précédent (SHA-256 null
si fichier absent). Une exécution annoncée réussie sans rapport produit également INCOMPLETE/NO_REPORT, sans conserver l'ancien succès.
Les codes non nuls de ssh-audit (y compris les avertissements) restent
INCOMPLETE pour revue. Les reçus ne prouvent pas la couverture de toutes les
entités : le dénominateur catalogue, la validation indépendante, le contrôle
des versions et la réconciliation des rapports bruts restent à implémenter.
Ne pas assimiler Theia au scan source Sonar Cryptography.
Priorités : épinglage et tests réels, pilote par segment, validation CBOM
CycloneDX et jointure catalogue, puis import qualifié DefectDojo.

## 8. Politique de triage et versions pilotes — 30/11/2026

Les versions candidates sont conservées dans [crypto-tool-versions.json](../../config/security/crypto-tool-versions.json).
Les releases upstream sont identifiées ; les empreintes des binaires réels
restent null (NOT_VERIFIED), donc pas de téléchargement ou installation automatique.
Vérifier signature/checksum upstream, architecture et provenance avant de
renseigner un verrou local privé. Un hash de fichier seul ne prouve pas sa provenance.

Le reçu crypto inclut maintenant une projection de politique
`nabla-crypto-2026-11-30-v1` : listes exactes de noms, déduplication par rôle,
compteurs uniquement. SSH = algorithmes annoncés (KEX, host key, cipher, MAC) ;
CBOM = actifs algorithme de premier niveau (pas de clé ni certificat exporté).
PQCscan demeure UNVALIDATED_FORMAT jusqu'à validation d'un fixture réel 0.8.0.
Les reçus anciens sans projection restent lisibles mais ne contribuent pas aux
compteurs ; seules les preuves fraîches STAGED_NOT_VALIDATED sont agrégées.
Les reçus incomplets ne deviennent pas conformes ; pas de score global.

| Groupe | Référentiel / décision |
| --- | --- |
| LEGACY_REVIEW / MODE_REVIEW | ANSSI-HASH / ANSSI-SYMMETRIC / ANSSI-TLS : revue des primitives et modes historiques |
| CLASSICAL_MIGRATION | NIST-8547 / ANSSI-PQC : planifier remplacement asymétrique selon rôle et horizon |
| FIPS203_HYBRID_OFFER | FIPS 203 + guide ANSSI TLS 1.3 : offre hybride seulement ; négociation et authentification non prouvées |
| FIPS203_ALGORITHM_INVENTORY / FIPS204_ALGORITHM_INVENTORY | NIST FIPS 203/204 : présence déclarée, validation de module distincte |
| PQ_MARGIN_REVIEW / HASH_CONTEXT_REVIEW / MAC_CONTEXT_REVIEW | ANSSI : marge, rôle, compatibilité protocolaire ; ne pas bannir SHA-256 ou HMAC-SHA1 sans contexte |
| MODERN_INVENTORY / UNKNOWN_REVIEW / HYBRID_OTHER_REVIEW | Inventaire ou revue manuelle, jamais verdict de conformité |

Sources : [ANSSI PQC](https://cyber.gouv.fr/enjeux-technologiques/cryptographie-post-quantique/),
[NIST FIPS 203](https://csrc.nist.gov/pubs/fips/203/final),
[NIST FIPS 204](https://csrc.nist.gov/pubs/fips/204/final),
[CycloneDX JSON](https://cyclonedx.org/docs/1.7/json/).
Cette projection est volontairement non exhaustive (SLH-DSA, variantes CBOM,
algorithmes TLS et configurations hors scope restent à compléter).
Aucun import DefectDojo automatique ; les compteurs ne sont pas des findings.
Tests synthétiques ajoutés ; exécution NOT_RUN (pas de checkout réseau ni
sandbox cible disponible), aucun nouveau scan réseau.


## 9. Jointure stricte des reçus cryptographiques au catalogue Backstage V2

Le lot H13 suivant impose une preuve de **cohérence statique** avant le
`--stage` : le fichier `catalog/generated/entities.json` doit exposer
`schemaVersion=2`, `model=backstage`, une liste d'entityRef uniques et un
`catalogRevision` SHA-256 qui correspond au hash canonique de toutes les
entités. Le fichier ne peut pas être un lien symbolique.

Le reçu ne peut être écrit que si son `--entity-ref` désigne une entité
Component/Resource/API **active** du catalogue et si son
`--catalog-revision` correspond exactement à la révision fournie.
Le fichier catalogue peut être indiqué avec `--catalog /chemin/autorise/entities.json`
pour une recette depuis un poste opérateur ; sans l'option, le script prend
l'artefact V2 du checkout exécuté.

Exemple de lecture non mutative de la révision :

```bash
python3 scripts/generate-catalog-v2-artifacts.py --check
jq -r '.catalogRevision' catalog/generated/entities.json
python3 scripts/security/crypto-scan-evidence.py --report \
  --catalog catalog/generated/entities.json --evidence-dir "$OUT/receipts"
```

Le rapport privé `crypto-status.json` compte séparément
`CATALOG_DRIFT` (ancienne révision) et `ENTITY_UNBOUND` (entité
absente ou désactivée), sans inclure leurs algorithmes dans les
compteurs de politique. Cela évite de transformer un reçu ancien en
couverture actuelle. La propriété `runtime_binding_verified=false`
est toujours affichée : ce contrôle **ne prouve pas** le SHA déployé sur
TrueNAS, la possession de la cible, la négociation TLS/SSH, le passage
du scanner ni la conformité. Ces validations exigent les recettes
manuelles autorisées et ne déclenchent aucun scan supplémentaire.


## 9. CRYPTO-01 — contrôle bloquant progressif (07/12/2026)

- SSH/SFTP : ssh-audit relève l'offre, pas les clés utilisateur. Inventorier les
  clés publiques sur l'hôte de confiance, les deploy keys GitHub et CA. Distinguer
  RSA SHA-1 (`ssh-rsa` signature) de RSA SHA-2. Cible locale : RSA >= 3072,
  supprimer DSA, KEX SHA-1, CBC/3DES/RC4, MAC MD5/tronqués ; garder Ed25519/FIDO2
  et RSA SHA-2 conformes aujourd'hui. Préférer ML-KEM hybride, puis canari
  obligatoire PQ KEX et signatures hybrides après disponibilité des deux extrémités.
  [OpenSSH sshd_config](https://man.openbsd.org/sshd_config.5) ;
  [ANSSI SSHv2](https://messervices.cyber.gouv.fr/guides/Transition-post-quantique-protocole-SSHv2).
- TrueNAS : vérifier SSH bind LAN, weak ciphers vides et config effective ; utiliser
  middleware/IaC versionné check/apply après sauvegarde et accès console confirmé.
  Ne pas écrire /etc/ssh directement : les paramètres auxiliaires sont non supportés
  par [TrueNAS](https://www.truenas.com/docs/scale/systemsettings/services/sshservice/).
  Ne pas redémarrer SSH sans recette de récupération. Pas de FTPS/FTP supplémentaire.
- Traefik : options nommées non activées par défaut `nabla-modern@file`
  (TLS 1.2 AEAD/ECDHE + TLS 1.3) et `nabla-tls13@file` (TLS 1.3).
  Attacher uniquement à un routeur canari approuvé après preuve de compatibilité ;
  rollback du label puis rescan. Go choisit les suites TLS 1.3 : ne pas leur
  appliquer la liste TLS 1.2. Vérifier version Go et négociation hybride
  avant contrôle strict : [Traefik TLS](https://doc.traefik.io/traefik/reference/routing-configuration/http/tls/tls-options/).
- Cloudflare : plan Terraform séparé, TLS >= 1.2, Full (strict) lorsque applicable
  et validation du certificat d'origine, groupes PQC à mesurer par liaison.
  [Minimum TLS](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/minimum-tls/).
  Vercel : TLS edge géré par fournisseur, vérifier par scan, pas par WAF.
- Ubuntu/OpenSSL : SECLEVEL et MinProtocol par consommateur avec recette ; ne
  pas imposer globalement une politique RHEL sur Ubuntu. Les clients Go/Java/NSS
  et les appliances ont des moteurs propres. [Ubuntu OpenSSL](https://ubuntu.com/server/docs/openssl/).
- Scan externe : profil manuel TLS existant enrichi d'un triage conservateur des
  protocoles legacy. Un WARN ou contrôle absent reste UNKNOWN ; review n'est pas
  une vulnérabilité confirmée. WAN SSH n'est pas autorisé par le profil TLS et
  aucun port ne sera ouvert pour le scanner. Ne pas publier de rapport brut.
- Les nouveaux reçus sont en révision de politique v2 ; restager les anciens
  reçus en conservant la date et les preuves brutes privées ; ne pas inventer
  de négociation. Collecte et activation runtime NOT_RUN.

Recette opérateur : liste autorisée de cibles, captures positives TLS1.3/SSH
moderne et négatives legacy sur canari, scan externe manuel TLS et scan LAN
ssh-audit --skip-rate-test. Vérifier que les sauvegardes et accès SFTP/FIDO2
fonctionnent ; rollback avant d'étendre. Aucun outil n'est installé par ce lot.

## 10. CRYPTO-02 — consolidation des preuves et pilote réseau

Le rapport CTEM privé assemble désormais CI (run et SHA), reçus crypto locaux
par segment (LAN/WAN SSH, inventaire de clés publiques, PQC, CBOM), et
le rapport TLS externe de la dernière vraie tentative du job manuel
`tls-deep` sur master. Les profils sans TLS sont ignorés dans les dix
derniers runs ; un job TLS échoué, incomplet, périmé ou non identifiable
n'autorise pas de récupération d'un ancien résultat vert. L'artefact ZIP
est lu en mémoire avec l'API GitHub App existante (Actions:read, aucune
extension de privilèges), et seul le comptage des indications de protocoles
legacy est conservé. Pas de nouvelle exécution testssl, de scan WAN SSH,
ni d'import DefectDojo. Le rapport externe n'atteste pas l'origine derrière
Cloudflare/Vercel ni le rattachement au catalogue des services. Le même
rafraîchissement écrit les synthèses JSON/HTML privées en 0600.

Sur workstation connectée (scope explicitement autorisé, pas de DNS/CIDR,
pas de rate-test, une adresse RFC1918 et un port seulement, binaire installé
et contrôlé par l'opérateur) :

```bash
umask 077
mkdir -p "$HOME/.local/state/nabla/crypto"
chmod 700 "$HOME/.local/state/nabla/crypto"
AGENT_EXECUTION_MODE=workstation CTEM_LAN_SSH_APPROVED=YES \
  python3 scripts/security/run-lan-ssh-audit.py --run \
  --scanner "$(command -v ssh-audit)" --target "$APPROVED_LAN_IP" \
  --port "$APPROVED_SSH_PORT" --entity-ref "$APPROVED_ENTITY_REF" \
  --evidence-dir "$HOME/.local/state/nabla/crypto"
```

Le code de sortie non nul reste INCOMPLETE (et peut signaler une offre
faible) ; les indications legacy des reçus incomplets sont comptées
séparément, jamais comme couverture. La collecte est à effectuer par
l'opérateur, puis transférer uniquement les reçus privés après revue
des ACL et de la révision du catalogue sur TrueNAS. L'association
IP/entityRef est une déclaration opérateur et non une preuve runtime.
L'inventaire public workstation peut être staged via
`--stage ssh-key-inventory --segment workstation` avec le schéma
`nabla.ssh-public-inventory.v1` (sans `--include-fingerprints`).
Préserver la date originale, aucun message ne contient de clé.
Un reçu antérieur ne remplace pas une observation plus récente.

### Détection et blocage

| Contrôle | Fonction | Limite / preuve requise |
| --- | --- | --- |
| OpenSSH / Traefik / Cloudflare | PROTECT, refus des négociations legacy | Tests positifs/négatifs sur canari, vérifier les deux liaisons TLS |
| Suricata 8.0.6 (TrueNAS) | DETECT, versions TLS 1.0/1.1 négociées | `br0` en IDS, pas inline ; pas de couverture Freebox/LAN complète |
| Alloy/Loki | DETECT, corrélation EVE avec SID et timestamps | Absence d'alerte != absence de trafic faible |
| Wazuh / CrowdSec | RESPOND, corrélation et ticket | Ne jamais bloquer IP seule sur algorithme ancien ; CDN/NAT et faux positifs |
| Zeek (candidat) | DETECT, SSH KEX/host key/cipher et TLS | Positionnement miroir nécessaire ; aucun déploiement décidé |
| NGFW/IPS inline (candidat) | PROTECT, refus réseau selon protocole | Nécessite point de passage routé, tests perte/fail-open/rollback ; pas de MITM par défaut |

Candidat `config/security/ctem/suricata-crypto-alerts.rules` : deux règles
**alert** seulement, non chargées, sur version négociée (`tls.version`,
pas le record TLS). Vérifier collisions SID, syntaxe avec la version
installée (`suricata -T` en configuration de test), PCAP synthétique
TLS 1.0/1.1 vs 1.2/1.3, visibilité bidirectionnelle et egress/ingress.
Mesurer SIDs 9901301/9901302 dans Loki et produire des alertes privées ;
ne pas faire de remédiation CrowdSec/Wazuh automatique pour ces SIDs.
Ne pas mettre de règles DROP sur le NAS ni activer NFQUEUE sur Freebox.
Un futur segment IPS Talos/VM dédié nécessite une décision d'architecture,
canari et rollback. Le cas TLS 1.3 et SSH ne permet pas de déduire une
taille de clé utilisateur ou une signature d'authentification du réseau.

Sources : [Suricata TLS](https://docs.suricata.io/en/suricata-8.0.6/rules/tls-keywords.html),
[Suricata inline](https://docs.suricata.io/en/suricata-8.0.6/ips/setting-up-ipsinline-for-linux.html),
[Zeek SSH](https://docs.zeek.org/en/v8.1.0/logs/ssh.html),
[Wazuh Active Response](https://documentation.wazuh.com/current/user-manual/capabilities/active-response/index.html).
Contrats offline TESTED ; analyse réelle, chargement règles, ingestion EVE,
preuves refus et réception FastAPI Owner restent NOT_RUN.

## 11. CRYPTO-03 — accélération opérateur du 14/12/2026

**CODED, L2/L3 et runtime NOT_RUN.** Durcir d'abord les accès existants,
sans changement de DNS, d'Access, de route Tunnel, de clé ni de stockage.
H17/H05/H13 restent les gates ; durcissement réversible prioritaire sans
attester leur réception.

- Traefik : `dynamic/crypto-policy.yml` définit le socle par défaut
  TLS >= 1.2, ECDHE/AEAD seulement (TLS 1.3 suites Go non configurables).
  Vérifier la configuration effective et les clients existants, notamment
  SNI du Tunnel et healthchecks. Le profil strict hybride
  `pqc-canary.example.yml` est volontairement hors du dossier chargé :
  mettre à niveau vers Traefik >= 3.7.21, régénérer les exports V2 via
  le générateur et vérifier le digest de l'image avant copie dans dynamic/.
  Ne pas remplacer les certificats ou le SNI existants. Un seul routeur
  LAN via nabla-pqc-strict@file ; retirer le label et le fichier pour rollback.
- Cloudflare : `terraform/cloudflare/crypto-edge.tofu` adopte trois
  paramètres existants sur la zone homelab uniquement. GET authentifiés
  settings/min_tls_version, settings/tls_1_3 et settings/0rtt ; vérifier
  editable et capturer les valeurs non secrètes dans crypto_edge_observed.
  Plan d'adoption sans changement de valeurs, puis crypto_edge_harden=true :
  TLS >= 1.2 (préserve 1.3), TLS 1.3 on, 0-RTT off. Utiliser uniquement
  terragrunt-safe.sh et revoir le plan complet avant tout apply. Un check
  OpenTofu n'est pas un verrou d'autorisation. Ne jamais vider la map après
  adoption (prevent_destroy) ; rollback par valeurs observées revues et
  crypto_edge_harden=false. Le Full(strict) des origines directes doit être
  traité séparément après vérification ; les origines Tunnel HTTP ne sont
  pas protégées par ce paramètre. Vérifier les capacités de zone/plan.
- Cloudflared : le connecteur est géré par Doco-CD/TrueNAS, aucun Compose
  concurrent créé. Fragment non secret config/security/cloudflared-pqc.env.example
  à fusionner dans la source propriétaire après vérification de la version
  >= 2026.5.0 et de la récupération LAN. TUNNEL_POST_QUANTUM=true interdit
  le fallback classique ; conserver auto pour QUIC/HTTP2. Tester un
  connecteur à la fois, garder un connecteur de secours, vérifier les
  accès autorisés et refus avant généralisation. Pas de token affiché.
- SSH : workstation possède son profil et ses clés publiques ; TrueNAS
  vérifie les paramètres via middleware supporté, sshd -T, ssh-audit et
  pqcscan ; pas de modification directe /etc/ssh ni activation du serveur
  Ubuntu arrêté. Distinguer KEX, signatures hôte/utilisateur, ciphers, MACs,
  clés CA et tailles ; cible ML-KEM hybride et RSA SHA-2 >= 3072 jusqu'à
  migration des signatures. Négociation classique refusée en canari seulement.
- Scan TLS manuel existant : testssl -E en plus des contrôles protocoles,
  suites, préférence, certificat et PFS ; budget 600 s par cible, même
  liste autorisée. Timeout reste INCOMPLETE. Ne pas traiter la projection
  id/sévérité comme une liste exhaustive d'algorithmes négociés. PQCscan
  compagnon vérifie les offres ; OpenSSL 3.5+ avec -groups X25519MLKEM768
  et vérification CA/hostname est la preuve positive du canari. Tester
  TLS 1.0/1.1 et X25519 seul en négatif sur le profil strict, avec client
  capable d'émettre ces offres, pas d'inférence en cas d'erreur locale.
- CBOM : projection v3 ajoute les primitives symétriques (bloc, flux, AE)
  et quelques noms SLH-DSA exacts ; inconnus restent à examiner. Les reçus
  v2 restent lisibles mais leurs comptes de politique ne sont pas agrégés
  en v3 ; restager les bruts avec date originale. Les certificats imbriqués,
  clés, modes/KDF détaillés et algorithmes inconnus exigent encore une
  validation du schéma et des outils. Le rapport n'est pas une certification.

**Couverture à réceptionner** : WAN edge, tunnel, cloudflared -> origin,
Traefik -> backend, TLS LAN, SSH/SFTP, PostgreSQL verify-full et TLS Redis,
mTLS Talos/etcd, JWT/JWKS, certificats/CA, ZFS/LUKS2, sauvegardes age,
Vaultwarden/KDF, SMTP STARTTLS, DNSSEC/DoT/DoH, Wi-Fi/IoT, signatures CI/CD,
crypto du code et images. Aucun protocole déclaré absent n'est réputé
audité. Les résultats privés gardent entityRef, catalogRevision, date,
vantage et état de couverture ; seuls les écarts qualifiés vont dans
DefectDojo. Aucun nouveau cron, scan automatique ou daemon.

Sources : [Traefik 3.7 migration](https://doc.traefik.io/traefik/v3.7/migrate/v3/),
[Cloudflare Tunnel run parameters](https://developers.cloudflare.com/tunnel/reference/run-parameters/),
[Cloudflare zone_setting v5.28.1](https://github.com/cloudflare/terraform-provider-cloudflare/blob/v5.28.1/docs/resources/zone_setting.md),
[testssl](https://github.com/testssl/testssl.sh).

### TrueNAS — contrôle SSH local et retrait des weak ciphers

`scripts/truenas/check-ssh-crypto-policy.py --check` lit uniquement
`sshd -T` (algorithmes effectifs globaux, seuil RSA, fallback classique).
Le check ne prouve ni Match effectif, ni offre réseau, ni négociation.
Depuis la console TrueNAS, avec version et schéma middleware revus,
configuration TrueNAS sauvegardée et accès de récupération testé :

```bash
sudo env AGENT_EXECUTION_MODE=workstation \\
  python3 scripts/truenas/check-ssh-crypto-policy.py --check
sudo env AGENT_EXECUTION_MODE=workstation NABLA_RUNTIME_CHANGE_APPROVED=yes \\
  python3 scripts/truenas/check-ssh-crypto-policy.py --apply --console-confirmed
````

L'apply est borné au champ natif `ssh.update {"weak_ciphers":[]}` si
AES128-CBC/NONE est observé ; le retour middleware est détruit car il
peut contenir des clés privées. Le script ne lit pas ssh.config. Pas de
redémarrage explicite ni d'écriture /etc/ssh ; le middleware peut toutefois
redémarrer son service. Ne pas lancer via SSH ; pas de rollback automatique
vers un chiffrement faible. En cas d'échec, utiliser console et configuration
sauvegardée, puis contrôler les sauvegardes/SFTP/FIDO2 et relancer ssh-audit.
Le code 2 indique un écart ou une preuve incomplète, y compris RSA < 3072
ou absence ML-KEM, même si weak_ciphers a été retiré. Les KEX/MAC/signatures
restants nécessitent une politique supportée et une recette distincte.
Schéma de référence : [TrueNAS 27.1 ssh.update](https://api.truenas.com/v27.1/api_methods_ssh.update.html).

## 12. CRYPTO-04/06 — inventaire cryptographique approfondi

[ADR 0006](../adr/0006-crypto-agility.md) fixe la politique ; la matrice de
sous-gates H13 du portefeuille fixe l'ordre et les critères de réception.
La projection privée CBOM v4 exploite la hiérarchie native CycloneDX
`components` et `metadata.component`, avec limite de profondeur et de nombre.
Elle classe KDF (paramètres à examiner), versions de protocoles déclarées,
les douze variantes SLH-DSA et les certificats, y compris les expirations
et les échéances à 30 jours **à la date du reçu**, non à celle du restaging.
Aucun nom de certificat, identifiant, matériel de clé ou valeur n'est projeté.
Un certificat compte par occurrence ; les algorithmes/protocoles sont
dédupliqués par rôle et nom. Une entrée malformée incrémente
missing_or_invalid_fields ; un CBOM vide n'atteste aucune absence.
Le comptage n'est pas une validation complète du schéma ni une vérification
de chaîne, de révocation, de SAN, de signature ou de négociation. Résolution
des références CycloneDX 1.6/1.7, tailles de clés, modes/KDF détaillés,
PQCscan privé et couverture TLS réelle restent à réceptionner.
Les reçus v2/v3 restent lisibles mais leurs comptes de politique ne sont pas
agrégés avec v4 ; conserver le brut privé et son horodatage lors du restaging.

Source : [CycloneDX 1.7 JSON](https://cyclonedx.org/docs/1.7/json/).
Code et tests synthétiques ajoutés ; full gate workstation et runtime NOT_RUN.

### Reçus TLS PQC privés liés à une cible (CODED)

Pour la version épinglée pqcscan 0.8.0, le stagiaire réutilise désormais
le même contrat `pqc_tls_contract.py` que le scan WAN. Après exécution
autorisée sur une cible exacte et conservation du JSON brut privé 0600,
ajouter `--expected-target "$TARGET_TLS"` à la commande existante
`crypto-scan-evidence.py --stage pqcscan-tls ... --version 0.8.0`
(hôte DNS/IPv4 et port explicite, sans URL ; IPv6 à traiter séparément).
Une ligne attendue, sans erreur, doit correspondre exactement à cette
cible ; seules les catégories de groupes sont agrégées. Absence de
groupe ou d'hybride = revue, pas une vulnérabilité certifiée. Rapport
manquant/étranger/en erreur = INCOMPLETE. Le JSON brut et la cible ne
sont pas réexportés ; entityRef et cible restent liés par déclaration
opérateur, pas une preuve de possession. Les reçus sans cible explicite
et pqcscan SSH restent UNVALIDATED_FORMAT. Aucun scan déclenché.

## 13. CRYPTO-06 — PKI P-256 et mutualisation des certificats

Extension du lot existant CRYPTO-06 et de l'ADR 0006, pas de nouveau backlog.
Cibles opérateur proposées : audit public avant le 15/01/2027, migration
des chaînes effectivement concernées avant le 15/02/2027 (marge avant
l'échéance Chrome du 15/03/2027). Aucune migration, émission ni révocation
effectuée. L'ordre des gates H17/H05/H13 reste inchangé.

### Périmètre des annonces

- [Chrome 03/12, clarification 11/12/2026](https://blog.google/security/keeping-https-connections-safe-in-chrome/) : CA P-256 dans les chaînes vers le Chrome Root Store ; une CA privée localement approuvée n'est pas visée par cette règle. Examiner racines, intermédiaires et chemins alternatifs ; leaf P-256 à migrer par prudence, non bloqué par cette seule règle.
- [GlobalSign 09/12/2026](https://www.globalsign.com/en/blog/preparing-for-the-post-quantum-shift) : l'émission publique annoncée non affectée ; ne pas supposer que le wildcard hypothétique de l'opérateur est déployé ni que toutes ses chaînes historiques sont validées.
- AES-256, SHA-256, HMAC-SHA256 ne sont pas concernés par cette annonce.
  EC384/RSA >=3072 sont des mesures transitoires classiques ; ML-KEM hybride
  protège l'échange de clés, pas la signature du certificat. MTC/ML-DSA
  selon prise en charge effective des clients et CA.

### Choix architectural

Mutualiser la gestion et l'autorité, pas la clé au-delà d'une frontière
de confiance. Wildcard public possible sur Cloudflare/terminaison dédiée ;
wildcard LAN limité à Traefik si utile ; ne pas exporter la clé publique
d'authentification TLS sous forme de clé privée vers les services.
Les connexions TLS réinitiées vers l'origine et les backends sensibles
doivent vérifier CA et SAN, avec certificats et clés indépendants.
PostgreSQL, TrueNAS admin, Talos API/etcd, SPIRE/mTLS, Keycloak JWT et SSH
restent des identités distinctes. Un backend HTTP isolé derrière un proxy
peut être une exception documentée selon risque, pas un flux chiffré.
Pas de clé CA, wildcard de production ou accès au coffre dans le honeypot.
Un wildcard couvre un seul niveau DNS ; *.example.com ne couvre pas
example.com ni a.b.example.com sans SAN supplémentaire (RFC 9525).
Des wildcards réémis avec des clés distinctes évitent le partage matériel
mais conservent le droit d'usurper tous les noms couverts.

### Contrôles à implémenter dans la chaîne existante

| Contrôle | Source / preuve | Critère |
| --- | --- | --- |
| Inventaire des terminaisons | Backstage V2, NetBox, Traefik, Cloudflare, fournisseurs | entityRef, placement, frontière, SNI, propriétaire ; périmètre explicite |
| Chaînes X.509 | testssl.sh + OpenSSL / bibliothèque X.509 maintenue | clés de chaque CA et leaf, basicConstraints, SAN, échéances, signature, algorithme et taille ; vérifier le chemin construit avec le trust store client, ne pas confondre avec la liste envoyée |
| Réutilisation des clés | empreinte SHA-256 du SPKI DER public | regrouper occurrences privées par frontière ; distinguer partage autorisé d'un réplica et réutilisation entre services indépendants |
| Capacité PQC | pqcscan + connexion TLS 1.3 vérifiée | vérifier le groupe négocié et la chaîne séparément ; aucune déduction PQC de P-384 |
| Renouvellement | Traefik ACME, GlobalSign API/ACME si contrat compatible, cert-manager existant si applicable | canari EC384/RSA3072, nouvelle clé, chaîne compatible, reload et smoke sans suppression acme.json |
| Certificats internes | CBOM, CA privée, inventaire Kubernetes et bases | séparation des clés, double confiance et rotation avec preuve verify-full/mTLS ; pas de migration massive automatique |
| Restitution CTEM | reçus privés existants, CBOM/SARIF et DefectDojo | compteurs OWNER, aucune clé ni SAN privé en public, échec/absence NOT_VERIFIED, ré-audit après renouvellement |

L'empreinte SPKI n'est pas une preuve de possession, de fuite ou de
localisation de la clé privée. Deux points d'accès Cloudflare peuvent
présenter la même clé de bordure sans partager de secret dans les backends.
Comparer des frontières réelles, pas simplement les DNS ; n'exposer aucun
fingerprint nominatif dans les vues publiques. Inventorier par interface
et protocole (HTTPS, SMTP STARTTLS, DB TLS, API, mTLS) sans ajouter de
cibles WAN non approuvées ni de nouvelle plateforme d'inventaire.

### Exploitation et rollback

- Vérifier les chaînes réelles avant de changer une autorité, un keyType
  ACME ou un certificat GlobalSign ; l'émission d'une nouvelle clé leaf
  ne répare pas une CA intermédiaire P-256.
- Retenir un seul gestionnaire de renouvellement par terminaison. Pour
  ACME DNS-01 : jeton DNS limité, stockage protégé, sauvegarde selon
  politique, pas de copie générale d'acme.json (contient des clés privées).
- Sur un canari, installer la chaîne complète et vérifier hostname, trust
  store et clients historiques ; conserver un chemin de repli compatible.
  Ne jamais revenir à une clé compromise/révoquée ou désactiver la
  validation TLS pour rétablir un accès.
- Sur compromission de clé wildcard : considérer tous les noms couverts
  à risque, réémettre avec des clés neuves, révoquer après coordination,
  investiguer les accès. Cela ne démontre pas à lui seul un déchiffrement
  rétroactif des sessions ECDHE à confidentialité persistante.

Sources : [NSA wildcard TLS](https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/2804293/avoid-dangers-of-wildcard-tls-certificates-the-alpaca-technique/),
[OWASP TLS](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html),
[RFC 9525](https://www.rfc-editor.org/rfc/rfc9525.html),
[NIST SP 1800-16](https://www.nccoe.nist.gov/publication/1800-16/VolB/index.html).
