# H13 — Preuves de protocoles, suites de chiffrement, KEX et post-quantique

Statut : **contrat d'extension proposé, non produit / non déployé** (13/12/2026).
Owner producteur : nabla-compose ; projection OWNER : fastapi-sample.
La vue FastAPI H13 peut déjà afficher `/api/homelab/crypto-evidence` et ses
compteurs ; elle **ne connaît pas** encore les suites ni les algorithmes.

## Différencier les objets cryptographiques

| Contrôle | Source préexistante | Champs à normaliser dans un rapport privé |
| --- | --- | --- |
| TLS externe et interne | `testssl.sh` (WAN) ; inspections internes contrôlées | version TLS offerte/négociée ; `cipher_suite` IANA ; groupe KEX offert/négocié ; signature de certificat ; chaîne CA vérifiée ; SNI/proxy et vantage |
| SSH | `ssh-audit` et inventaire hôte | algorithmes KEX, host-key, encryption et MAC **annoncés**, fingerprint public facultatif et hors API ; distinguer `offered` et `negotiated` |
| TLS hybride / PQC | `pqcscan 0.8.0` épinglé (déjà projection allowlist) | `pqc_supported`, groupes `X25519MLKEM768` etc., statut de connexion, run exact et vantage. Aucun claim de signature PQC à partir d'un KEX |
| CBOM | `CBOMkit-Theia` et sources applicatives | algorithme, primitive, usage et preuve d'usage runtime distincts |

Un identifiant de test `testssl` et sa sévérité **ne prouvent pas** qu'une suite
a été négociée. Une liste d'algorithmes offerts ne prouve pas qu'ils sont
activés sur l'ensemble des routes Cloudflare → Tunnel → Traefik → origine.

## Contrat de publication limité à l'OWNER

Les artefacts bruts restent dans la zone privée TrueNAS (répertoire 0700,
fichiers 0600, UID vérifié). Un **nouveau schéma versionné** et des tests de
validation stricts devront émettre au maximum 100 enregistrements bornés :

- `entityRef` Backstage V2, `catalogRevision`, vantage
  `wan-edge|lan-ingress|origin|workstation` et identifiant de run exact
  (SHA, run_id, timestamp UTC, expiration) ;
- des noms d'algorithmes **issus de listes vérifiées** (IANA TLS,
  OpenSSH/KEX, ensemble épinglé pqcscan), avec type
  `tls_version|cipher_suite|kex_group|certificate_signature|ssh_hostkey|ssh_mac`
  et propriété `offered|negotiated|declared` ;
- une classification `REVIEW|CURRENT|UNKNOWN` dépendant d'une **politique
  versionnée**, jamais de la simple présence d'un algorithme, avec champ
  `evidence_status` `OBSERVED_NOT_CERTIFIED|NOT_RUN|UNVERIFIED|STALE`.

Exclure les IP privées, identifiants de certificats, chaines X.509 brutes,
fingerprints, secrets, URLs arbitraires et noms de machine non inscrits au
catalogue. Refuser les clés inconnues, doublons, tailles et cardinalités
excessives ; ne jamais interpoler du `finding` non validé dans HTML.

## Recommandations de scans (sans déclenchement dans cette PR)

- Enrichir **les exécutions déjà autorisées** de `testssl.sh` (`-E`/options
  de suite évaluées selon la version épinglée et leur budget) et
  `ssh-audit`, sans ajouter de port ni cibler de nouvelles adresses.
- Réutiliser les sorties normalisées de `pqc_tls_contract.py` :
  `pqc_supported` et `hybrid_algos` prouvent une capacité **rapportée**
  à une cible, non une conformité générale. Conserver erreur de connexion.
- Faire valider le schéma par `ctem-private-dashboard.py` et par
  `nabla/api/crypto_evidence.py` **avant** d'autoriser le rendu sur
  `/api?operator=1&ui_full=1`. Une preuve absente donne `NOT_RUN`,
  jamais zéro vulnérabilité ou conformité.
- Ne pas déclencher ces scans depuis la UI, ni créer un cron redondant.
  Conserver séparément le diagnostic TLS **extérieur** et la négociation
  **origine**. Le résultat doit être corrélé aux horloges et aux versions
  effectivement déployées, pas seulement au nom d'image.

## Tests de réception

Cas synthétiques : TLS1.0 offert vs explicitement refusé, TLS1.3 sans KEX
documenté, AES-GCM vs CBC faible, KEX SSH ancien vs hybride documenté,
PQC absent vs erreur réseau, cible hors catalogue, run expiré, nonce
erroné, rapport à doublons, commit mismatch, réponse 403 anonyme/SERVICE,
redaction et payload XSS. Les négatifs doivent rester `UNKNOWN/UNVERIFIED`
et bloquer toute attestation. Prévoir des contrôles de budget CPU/temps sur
TrueNAS, sans scan non approuvé.

Références : [testssl.sh](https://github.com/testssl/testssl.sh),
[ssh-audit](https://github.com/jtesta/ssh-audit),
[pqcscan — Anvil Secure](https://github.com/anvilsecure/pqcscan),
[ANSSI — mécanismes cryptographiques](https://messervices.cyber.gouv.fr/guides/mecanismes-cryptographiques).
