# Conception — Secrets applicatifs, identité et TLS

## Contexte et décision

Vaultwarden et Keycloak sont déployés et certaines preuves déjà reçues ; ESO, identité fédérée Entra, validation TLS côté client et rotations autorisées restent ouvertes.

Conserver Vaultwarden opérateur/bootstrap comme source validée, ESO selon ADR 0007 (option B recommandée non reçue), Keycloak IdP et Cloudflare Access bordure. Aucun nouveau coffre ni secret en Git.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.
