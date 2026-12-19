# Conception — Secrets applicatifs, identité et TLS

## Contexte et décision

Vaultwarden et Keycloak sont déployés et certaines preuves déjà reçues ; ESO, identité fédérée Entra, validation TLS côté client et rotations autorisées restent ouvertes.

Conserver Vaultwarden opérateur/bootstrap comme source validée, ESO selon ADR 0007 (option B recommandée non reçue), Keycloak IdP et Cloudflare Access bordure. Aucun nouveau coffre ni secret en Git.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.

## Récupération SSO H16

Conserver AzureADMyOrg, le lien explicite vers le compte existant, GitHub et les contrôles OWNER. Ne pas ajouter de compte invité ni de mot de passe local implicitement. Exiger un tenant explicite au bootstrap et vérifier la concordance du tenant, de l'application et de la configuration Vaultwarden avant toute écriture ; refuser le fallback organizations lorsque Entra est activé. Prévoir prompt=select_account lors du changement de compte, un retour au choix du fournisseur et un logout OIDC borné aux sessions concernées. FastAPI possède son UI : coordonner le bouton de récupération avec ce dépôt sans dupliquer son code. Ne pas journaliser de jeton ou secret. Retour arrière : restaurer la configuration précédente, conserver GitHub accessible et vérifier le refus des comptes étrangers.
