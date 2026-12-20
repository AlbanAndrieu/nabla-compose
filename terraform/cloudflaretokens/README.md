# Cloudflare — jetons d'API gérés par OpenTofu

**État (22/11/2026) :** `nabla-opentofu` existe depuis le 10/11. Ses politiques
ont été alignées sur ce code le 22/11 par `PUT` d'API (OAuth du propriétaire,
pas de jeton d'amorçage) : la convergence de l'état Garage reste à prouver par
un `plan` ciblé (`NOT_RUN`). `nabla-crowdsec-cloudflare-bouncer` n'est pas créé.

Cette unité crée le jeton de compte
`nabla-opentofu` (`CLOUDFLARE_API_TOKEN_NABLA_OPENTOFU`) utilisé par
[`terraform/cloudflare`](../cloudflare/README.md) pour `plan`/`apply`. Ses droits
sont relisibles dans [`tokens.tofu`](tokens.tofu) au lieu du dashboard :

| Portée | Permission |
| --- | --- |
| Compte `bdfe00ee…` | Access: Apps and Policies Write, Cloudflare Tunnel Write, Workers Scripts Write (Worker `mta-sts`) |
| Les 20 zones du compte, listées par identifiant (hors `albandrieu.com` : enregistrements mail de [`mail.tofu`](../cloudflare/mail.tofu) seulement) | DNS Write, Workers Routes Write (domaines `mta-sts.*`), Config Settings Write (Configuration Rules `mta-sts`, 07/12) |
| Zone `albandrieu.com` seulement | Managed headers Write (Managed Transforms de [`managed-transforms.tofu`](../cloudflare/managed-transforms.tofu), 22/11 ; « Zone Transform Rules Write » reçoit un 403 sur `managed_headers`) ; Bot Management Write (Bot Fight Mode de [`bot-management.tofu`](../cloudflare/bot-management.tofu), 27/11) |
| Condition | adresses clientes de `TF_VAR_opentofu_token_client_ips` |
| Expiration | `opentofu_token_expires_on` (rotation : avancer la date) |

Le second jeton, `nabla-crowdsec-cloudflare-bouncer` (sortie
`crowdsec_bouncer_token`, 21/11/2026), sert au bouncer Worker de
[`apps/crowdsec`](../../apps/crowdsec/README.md). Il porte Turnstile Sites Write,
Workers KV Storage Write, Workers Scripts Write, Account Settings Read et Account
Analytics Read sur le compte, plus DNS Read, Workers Routes Write et Zone Read sur
albandrieu.com seulement, avec la même condition d'adresse et la même expiration.
Le plan attendu passe donc à `2 to add` tant que rien n'est appliqué, et à
`1 to add` une fois `nabla-opentofu` en place.

Le troisième jeton, `nabla-openclaw-devbox-readonly` (sortie
`openclaw_devbox_readonly_token`, 20/12/2026), sert à l'audit en lecture de la
devbox OpenClaw (contrat `readonly_tokens.cloudflare` de nabla-openclaw). Il ne
porte que des groupes **Read** : Access: Apps and Policies Read et Cloudflare
Tunnel Read sur le compte, Zone Read, DNS Read et Zone WAF Read sur les 20
zones du jeton OpenTofu, avec la même condition d'adresse et la même
expiration. Après l'apply ciblé
(`-target=cloudflare_account_token.openclaw_devbox_readonly`), sa valeur va
dans Vaultwarden (`nabla/prod/openclaw-devbox-cloudflare-readonly`, champ
`CLOUDFLARE_READONLY_TOKEN`) et dans
`/mnt/cpool/secrets/runtime/openclaw-devbox/cloudflare_readonly_token`
(`1001:1001 0400`), sans jamais passer par un terminal.

État séparé (`cloudflaretokens/tfstate.json` dans Garage) : seule cette unité
exige le droit de gérer des jetons. **La valeur du jeton est dans l'état**, et
la CI détient une clé Garage : état et plans sont donc chiffrés côté client
(`encryption`, `enforced = true`) avec `TF_VAR_state_passphrase`, conservée
dans Vaultwarden (`nabla/prod/cloudflaretokens`). Perdre cette phrase, c'est
perdre l'état : il faudrait réimporter le jeton.

## Identifiant d'amorçage (une fois)

Créer et lire des jetons exige un jeton de compte portant **Account API Tokens
Write** (ou **Edit**), idéalement de courte durée et filtré par IP, exporté en
`CLOUDFLARE_API_TOKEN` pour la seule commande. Le jeton « Read all resources »
ne suffit pas, même pour le `plan` (lecture des groupes de permissions).

## Plan, apply et stockage

```bash
export TF_VAR_opentofu_token_client_ips='["<IP WAN>/32"]'
export TF_VAR_state_passphrase="$(bw get item nabla/prod/cloudflaretokens | jq -r '.fields[] | select(.name=="TF_VAR_state_passphrase").value')"
scripts/infra/terragrunt-safe.sh infrastructure/cloudflaretokens init
scripts/infra/terragrunt-safe.sh infrastructure/cloudflaretokens plan -out=tokens.tfplan
scripts/infra/terragrunt-safe.sh infrastructure/cloudflaretokens apply tokens.tfplan
```

Attendu : `1 to add`. Une erreur « Unknown permission group names » signifie
que Cloudflare a renommé un groupe : corriger le nom dans `tokens.tofu`.
Ensuite, copier la valeur dans Vaultwarden (`nabla/prod/cloudflaretokens`, champ
`CLOUDFLARE_API_TOKEN_NABLA_OPENTOFU`) sans l'afficher, via
`tofu output -raw opentofu_token` redirigé vers `bw`, puis l'exporter dans
le shell de l'opérateur.
