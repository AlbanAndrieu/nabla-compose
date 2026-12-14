# ADR 0006 — Crypto-agilité et cryptographie post-quantique (PQC)

- Date : 2026-12-14
- Statut : proposé pour revue ; orientation opérateur acceptée, recette runtime non réalisée
- Portée : Homelab, workstation, identités, services cloud et CI/CD

## Contexte

Les primitives historiques, le risque harvest-now/decrypt-later et la durée de
confidentialité des données exigent une migration progressive sans perte d'accès.
Un inventaire de capacités ou un scan vert ne démontre ni une négociation réelle,
ni une signature PQC, ni une conformité.

## Options

1. Rotation générale des clés et remplacement immédiat de toutes les primitives : rejeté (interopérabilité, risque de perte de données, pas de bénéfice pour SHA-256 systématique).
2. Attendre la disponibilité des signatures PQC partout : rejeté (exposition des flux enregistrables).
3. **Retenu : crypto-agilité, hybridation, audit puis enforcement par frontière, sans nouvel algorithme propriétaire.**

## Décision et conséquences

- TLS 1.3 préféré, TLS 1.2 ECDHE/AEAD en compatibilité ; interdire SSL/TLS 1.0/1.1, RC4/3DES et vérification désactivée. ML-KEM hybride d'abord (FIPS 203), signatures ML-DSA/SLH-DSA (FIPS 204/205) après interopérabilité. Séparer échange, authentification, chiffrement et hachage.
- AES-256 ou marge équivalente pour les nouveaux usages sensibles ; SHA-384/512 pour les nouveaux besoins de résistance PQ aux collisions. SHA-256, HMAC et KDF restent évalués selon usage ; SHA-1 en signature à retirer. Préserver FIDO2 et les moyens de récupération.
- Compose possède Cloudflare, Traefik, TrueNAS/Talos, politique et preuves CTEM ; ansible-workstation possède Ubuntu/SSH/LUKS ; dotfiles le client ; nabla-yubikey les clés matérielles ; FastAPI les agrégats OWNER ; sites les résultats publics minimisés ; OpenClaw les notifications.
- CycloneDX CBOM (1.6/1.7), Backstage V2 et NetBox pour l'inventaire ; SARIF pour les constats de code, DefectDojo pour les écarts qualifiés. Pas de clé privée, secret ou rapport brut dans Git. Réutiliser les collecteurs existants.
- Audit → Alert → Enforce ; exceptions limitées, propriétaire, justification, échéance, compensation et rollback. Aucun changement de DNS/Access, rotation ou révocation implicite. Tests positifs/négatifs sur canari, preuve indépendante par segment, retour arrière validé.
- Le [portefeuille H13](../roadmap-portfolio.md#notes-de-réception-h13--cryptopqc-et-defectdojo) reste le backlog unique ; le [runbook crypto](../security/homelab-crypto-agility-audit.md) porte les procédures et résultats. Compatible avec [ADR 0004 CTEM](0004-ctem.md).

Références : [ANSSI](https://messervices.cyber.gouv.fr/guides/avis-de-lanssi-sur-la-migration-vers-la-cryptographie-post-quantique-0), [NIST FIPS 203](https://csrc.nist.gov/pubs/fips/203/final), [204](https://csrc.nist.gov/pubs/fips/204/final), [205](https://csrc.nist.gov/pubs/fips/205/final), [CycloneDX CBOM](https://cyclonedx.org/capabilities/cbom/), [DORA art. 6–7](https://eur-lex.europa.eu/eli/reg_del/2024/1774/oj) comme référence de maturité volontaire.
