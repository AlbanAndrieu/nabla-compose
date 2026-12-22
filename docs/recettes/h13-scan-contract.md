# H13 — réception de la CLI commune de scans

## Item

H13 P0, rang 3 ; OpenSpec `receive-ctem-crypto-h13`, tâche 1.1.
La CLI existante reste l'implémentation canonique : ne pas la recopier.

## Préconditions

Checkout au SHA revu, schéma officiel SARIF fourni dans un fichier local
(digest SHA-256 `c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e`).
Pour la réception connectée : accès privé autorisé aux consommateurs et
aux reçus de scans. Aucun nouveau scan, import, jeton ou contournement WAF
n'est autorisé par cette fiche.

## Commandes

```sh
git rev-parse HEAD
# SAST_OASIS_SCHEMA désigne le fichier officiel vérifié, hors dépôt.
AGENT_EXECUTION_MODE=offline uv run pytest -q tests/test_scan_contract_cli.py tests/test_http_preflight_vectors.py tests/test_sast_sarif.py
```

Pour les reçus réels, suivre les procédures existantes de
[parité des scans](../security/scan-parity-contract.md) : relever les SHA
consommateurs, producteurs, profils et reçus privés, sans déclencher d'import.

## Critères d'acceptation

- Corpus HTTP canonique inchangé, refus/quota/scan partiel jamais assimilés à OK.
- Schéma OASIS effectivement fourni : aucun test de schéma sauté.
- Prouver adoption au SHA exact dans chaque consommateur et provenance des
  scans ; l'existence de marqueurs n'atteste pas l'attribution d'un finding.
- Maintenir RBAC, WAF et admissions de parseurs existants ; import/réimport,
  ACK et déduplication réclament une autorisation et une réception séparées.

## Reçu

21/12, devbox : 25 tests et 147 sous-tests PASS avec digest officiel vérifié,
zéro skip. C'est une nouvelle vérification du code déjà présent sur master,
pas une nouvelle implémentation ni une adoption prouvée chez les consommateurs.
Réception connectée NOT_RUN (devbox hors ligne). Responsable : propriétaire /
agent Workstation ; déclencheur : accès privé autorisé et SHA déployés connus.
