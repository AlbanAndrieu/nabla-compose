# Recette — route `codex` de LiteLLM et forfait ChatGPT Plus

Route `codex` (23/12/2026) : `gpt-5.3-codex` sur `NABLA_FREE_OPENAI_API_KEY`, puis
`codex-chatgpt` (fournisseur `chatgpt/` de LiteLLM, forfait ChatGPT Plus du
propriétaire, sans clé API). Groupe d'accès `codex`, jamais donné aux clés des passes.

## Une fois, par le propriétaire (connexion ChatGPT)

Sur TrueNAS (`ssht` ouvert), après déploiement de la configuration :

```bash
sudo install -d -m 0700 /mnt/cpool/secrets/runtime/litellm/chatgpt
sudo -n docker exec -it litellm python -c "from litellm.llms.chatgpt.authenticator import Authenticator; Authenticator(auth_file='/app/chatgpt/auth.json').get_access_token()"
```

La commande affiche une URL et un code d'appareil : les saisir dans le navigateur
connecté au compte ChatGPT Plus. LiteLLM écrit puis rafraîchit seul
`auth.json` ; ne jamais le copier dans Git ni l'afficher. Connexion distincte de
celle du CLI Codex de la Workstation (`~/.codex/auth.json`) : chacune garde son
propre jeton de rafraîchissement.

## Contrôle

- `GET /health?model=codex-chatgpt` avec la clé maître : `healthy_count` à 1.
- Une clé qui doit servir Codex reçoit `models: ["codex", "codex-chatgpt"]` dans
  `config/litellm/app-keys.json` (les deux, `enforce_fallback_model_access`).

## Coût

Le forfait n'est pas facturé au jeton : le prix API équivalent de `gpt-5.6-sol`
mesure l'usage et un plafond de 50 USD / 7 j évite d'épuiser les limites du forfait
(fenêtre de 5 h et plafond hebdomadaire, partagés avec ChatGPT et le CLI Codex).

Rollback : retirer les routes `codex` et `codex-chatgpt`, supprimer le dossier
`chatgpt` et révoquer la session dans les réglages de sécurité du compte ChatGPT.
