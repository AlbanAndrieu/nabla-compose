# Conception — Secrets applicatifs, identité et TLS

## Contexte et décision

Vaultwarden et Keycloak sont déployés et certaines preuves déjà reçues ; ESO, identité fédérée Entra, validation TLS côté client et rotations autorisées restent ouvertes.

Conserver Vaultwarden opérateur/bootstrap comme source validée, ESO selon ADR 0007 (option B recommandée non reçue), Keycloak IdP et Cloudflare Access bordure. Aucun nouveau coffre ni secret en Git.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.

## Récupération SSO H16

Conserver AzureADMyOrg, le lien explicite vers le compte existant, GitHub et les contrôles OWNER. Ne pas ajouter de compte invité ni de mot de passe local implicitement. Exiger un tenant explicite au bootstrap et vérifier la concordance du tenant, de l'application et de la configuration Vaultwarden avant toute écriture ; refuser le fallback organizations lorsque Entra est activé. Prévoir prompt=select_account lors du changement de compte, un retour au choix du fournisseur et un logout OIDC borné aux sessions concernées. FastAPI possède son UI : coordonner le bouton de récupération avec ce dépôt sans dupliquer son code. Ne pas journaliser de jeton ou secret. Retour arrière : restaurer la configuration précédente, conserver GitHub accessible et vérifier le refus des comptes étrangers.

## Diagnostic H16 du 19/12 (lecture seule, 22:10Z)

- Tenant de l'application `nabla-iam-keycloak-broker` (client ID `61aa33b4-…`, `AzureADMyOrg`) : `441414ec-…` « Répertoire par défaut », domaine `albanandrieuhotmail.onmicrosoft.com`. C'est le tenant retenu par le propriétaire les 05–06/12 et celui de `az` lors du bootstrap (compte `alban_andrieu@hotmail.fr`).
- Configuration effective concordante : Secret `keycloak/keycloak-idp` (tenant et client ID ci-dessus, secret présent), et redirection réelle de Keycloak vers `login.microsoftonline.com/441414ec-…/oauth2/v2.0/authorize` avec ce client ID, **sans paramètre `prompt`**.
- Compte utilisé à tort : `aa@AlbanAndrieu.onmicrosoft.com`, membre du tenant `b3671f18-…` (essai Entra Suite créé par erreur, non utilisé). Sans `prompt`, Microsoft reprend la session déjà ouverte dans le navigateur ; ce compte n'existe pas dans `441414ec-…`, d'où AADSTS50020.
- Cause racine : sélection automatique du compte navigateur, pas d'écart Git/runtime. Compte attendu : celui lié le 05/12 dans `441414ec-…` (`alban_andrieu@hotmail.fr`).
- Correctifs : `prompt=select_account` sur l'IdP, plus de repli `organizations`, tenant explicite vérifié avant écriture au bootstrap et à la matérialisation, URI de déconnexion OIDC exactes du client `fastapi-sample`. Parcours FastAPI (changement de compte, retour après erreur, logout OIDC) dans le dépôt fastapi-sample.
