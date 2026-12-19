# Proposition — Secrets applicatifs, identité et TLS

## Why

Vaultwarden et Keycloak sont déployés et certaines preuves déjà reçues ; ESO, identité fédérée Entra, validation TLS côté client et rotations autorisées restent ouvertes.

## What Changes

Migrer les résidus H03/H09/H16/H02 résiduel de la roadmap existante en exigences et tâches traçables. Les preuves datées et l'ordre opérateur restent dans la roadmap ; ne pas rejouer ce qui est déjà reçu.

## Capabilities

### New Capabilities

- `receive-secret-identity-h03-h09-h16` : Secrets applicatifs, identité et TLS.

### Modified Capabilities

Aucune modification de service par cette proposition.

## Impact

Conserver Vaultwarden opérateur/bootstrap comme source validée, ESO selon ADR 0007 (option B recommandée non reçue), Keycloak IdP et Cloudflare Access bordure. Aucun nouveau coffre ni secret en Git.

## Incident H16 — récupération de connexion

Le 19/12, erreur AADSTS50020 avec le compte Microsoft du propriétaire ; connexion GitHub confirmée par le propriétaire. Étendre H16 à la récupération de session et à la validation du tenant, sans élargir les droits ni créer un nouveau chantier.
