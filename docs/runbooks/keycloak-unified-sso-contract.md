# Keycloak comme identité commune — Cloudflare Access, FastAPI et Ubuntu

Statut : **CODED (plan IaC / non appliqué)**, décision propriétaire du 13/12/2026.
Propriétaire de la configuration Cloudflare et du realm : **nabla-compose** ;
FastAPI contrôle séparément OWNER et MCP ; Ubuntu : **ansible-workstation**.

## Frontières à préserver

| Plan | Authentification actuelle / projetée | Contrôle d'autorisation |
| --- | --- | --- |
| Cloudflare Access (homelab) | **Projeté :** Keycloak `nabla` via **Generic OIDC** | Policies Access existantes + service tokens indépendants |
| FastAPI Cloud `fastapicloud.dev` | Keycloak OIDC PKCE/session OWNER sur `/api` | CIDR/source + subject + scopes API ; **pas** Cloudflare Access |
| FastAPI `/mcp` direct | `X-MCP-Key` (`MCP_OPS_KEY`) | RoutePolicy INTERNAL/MCP ; Keycloak ne suffit **pas** |
| MCP via LiteLLM | clé virtuelle limitée au groupe `nabla-mcp`, puis clé distincte FastAPI | autorisation LiteLLM par objet/outil + upstream FastAPI |
| Workstation Ubuntu | **Option future** Canonical `authd` + broker `authd-oidc` | allowlist utilisateur explicite et compte local de secours |

**Un seul fournisseur d'identité ne signifie ni un seul jeton ni une déconnexion
globale.** Les sessions Access, Keycloak, FastAPI et authd ont leurs propres
audiences/durées et mécanismes de révocation.

## Implémentation incrémentale, sans mutation durant cette PR

1. **Préflight lecture seule** : relever le nom de team Cloudflare, les IdP
   existants, les politiques et appareils/session en vigueur, l'issuer du
   realm `https://keycloak.albandrieu.com/realms/nabla` et les URLs du
   document `/.well-known/openid-configuration` (issuer, auth, token, JWKS).
   Ne pas publier les jetons, secrets, cookies ou claims personnels.
2. **Keycloak** : prévoir le client **confidentiel distinct**
   `cloudflare-access` dans le realm `nabla` (Authorization Code, redirect
   exact `https://<TEAM>.cloudflareaccess.com/cdn-cgi/access/callback`,
   aucun wildcard, client authentication). Le propriétaire du realm
   `kubernetes/keycloak/config-cli/realms/nabla.yaml` doit implémenter cet
   état de manière reproductible avec injection du secret à l'exécution ;
   ni secret en Git, ni sortie dans les logs/PR.
3. **Cloudflare Generic OIDC** : ajouter cet IdP **sans retirer** les IdP
   et policies actuellement valides ; lier le client à l'issuer
   `nabla` et aux endpoints officiels. Préférer un script versionné
   `check` → `apply` à droits minimaux via le fournisseur, et éviter
   d'introduire `client_secret` dans un state OpenTofu non chiffré.
   Les policies restent `deny by default`, sans wildcard d'email ou
   groupe implicite. Ne toucher ni aux by-pass OIDC Keycloak, ni aux
   services tokens de ZAP/monitoring/webhooks.
4. **Réception négative** : utilisateur non autorisé, mauvais issuer,
   mauvais groupe, ancien jeton expiré, callback invalide, accès direct
   `/mcp` sans `X-MCP-Key` et requêtes depuis réseau non autorisé.
   SSO humain : 1 login Keycloak pour Access + FastAPI si sessions existantes ;
   noter que `fastapicloud.dev` n'est pas magiquement derrière Access.
   Les agents/API n'obtiennent aucun `MCP_OPS_KEY` à partir d'une
   session navigateur.
5. **Rollback** : préserver les IdP existants ; supprimer uniquement
   l'assignation du nouveau fournisseur aux applications testées,
   restaurer la police initiale, puis retirer le client et révoquer
   son secret selon la procédure contrôlée. Tester l'accès de secours
   avant de fermer la dernière session administrateur.

## Ubuntu : décision séparée

La roadmap `ansible-workstation` du 11/12 marque explicitement **authd Entra
abandonné, non installé**. Le nouveau souhait d'étudier Keycloak ne constitue
**pas** une autorisation d'altérer PAM/NSS ni de l'activer. Canonical supporte
sur Ubuntu 26.04 un broker générique `authd-oidc` pour Keycloak (Device Code).
Un pilote séparé doit isoler ce broker d'`authd-msentraid`, vérifier
l'allowlist, sauvegarder PAM/NSS et conserver un compte local sudo avec un
mot de passe vérifié et un test de déconnexion réseau / récupération TTY.

Sources :
- [Cloudflare Generic OIDC](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/generic-oidc/)
- [Canonical authd + broker OIDC Keycloak](https://ubuntu.com/docs/authd/stable-docs/howto/configure-authd/)
- [LiteLLM MCP gateway](https://docs.litellm.ai/docs/mcp_config_reference)
- [MCP Python SDK OAuth](https://py.sdk.modelcontextprotocol.io/run/authorization/)
