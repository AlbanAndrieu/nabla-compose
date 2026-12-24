# H03/H09 — recevoir les clients PostgreSQL

## Item

Prérequis conditionnels H03/H09 ; préparation déjà présente dans la Draft
reprise, pas une nouvelle implémentation de cette passe. Tâches 1.6–1.9 de
`receive-secret-identity-h03-h09-h16` ouvertes.

## Préconditions

Propriétaire / Workstation, accès privé et déploiement explicitement autorisés.
Conserver les SHA précédents, AC/SAN et procédure de retour arrière du
[runbook TLS](../runbooks/postgresql-fips-tls13-vault-oauth-20261110.md).
Aucune rotation ni lecture du coffre depuis la devbox.

## Commandes

Hors ligne :

```bash
uv run pytest -q tests/test_postgres_tls_contract.py tests/test_postgres_exporter_secret_contract.py tests/test_master_readiness.py
```

Sur TrueNAS uniquement via la Workstation autorisée, avant redéploiement :

```bash
sudo bash scripts/truenas/enable-postgres-tls.sh --check
```

Suivre ensuite les tâches 1.7–1.9 existantes, une App à la fois ; ne pas
réécrire les DSN privés ni déclencher une rotation automatiquement.

## Critères d'acceptation

AC et nom serveur exigés, contrôles négatifs reçus, Apps RUNNING et sessions
TLSv1.3 ; retour arrière au SHA précédent disponible. Vérifier les éventuelles
surcharges privées sans en afficher les valeurs. postgres-exporter exige
encore une rotation du DSN pour verify-full, réservée au propriétaire.

## Reçu

24/12, devbox : 18 tests PASS, 2 skips (conditions du corpus) ; ceci ne vaut
ni handshake réel ni gate complète. Réception runtime NOT_RUN, accès privé
absent. Propriétaire / Workstation complète UTC, SHA et preuves négatives.
