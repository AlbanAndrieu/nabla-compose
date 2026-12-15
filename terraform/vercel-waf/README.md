# Vercel WAF — Bababou and nabla-site-alban (owner: nabla-compose)

**CODED / IMPORT REPORTED, NOT APPLIED** (26 November 2026). This unit declares the Vercel firewall of the existing `nabla-site-bababou` project. The Next.js application, tests and deployments remain in `nabla-site-bababou`. Production has NOT been modified by this PR.

**Incident du 22/11 :** la roadmap [H04](../../docs/roadmap.md) confirme que l'import du WAF a été effectué dans l'état Terraform et que l'apply initial a retourné `payment_required` (règles OWASP managées hors forfait). **Ne pas recommencer l'import** : l'import est attesté par la roadmap, mais l'état Garage n'a pas été consulté dans cette session. Vérifier avec `state list` avant toute modification. Le connecteur Vercel confirme le 26/11 que le WAF de production est inchangé (SQLi/XSS/RCE toujours en `log`, aucune règle de rate limiting).

## nabla-site-alban (added 27 November 2026)

[`alban.tf`](alban.tf) adopts the firewall of `nabla-site-alban` (`prj_x6leAdsVXdHRcoG1zsSiy5pngEYa`, same team) exactly as the Vercel API returned it on 27/11: firewall enabled, `bot_protection=challenge`, `gen/rce/xss/sqli=log`, no custom rule, no IP rule. Its `import` block adopts it into the same Garage state, so the first plan must read `1 to import, 0 to add, 0 to change, 0 to destroy`; anything else is a stop. The plan gate ignores that no-op import and still checks the Bababou rate-only change. No rate-limit rule yet for this site: its served hosts are `www.albanandrieu.com`, `www.dr-alban.com` and four `www.*` brand domains, and a rule is a separate reviewed change.

```bash
python3 scripts/security/check_vercel_waf.py --site alban --phase baseline --live
```

## Site Alban — chatbot support public (28 November 2026)

**CODED in PR #455, NOT APPLIED / NOT VERIFIED.** This uses the single custom
rule available for the site's Vercel Hobby WAF, scoped to only
`POST /api/support-chat` (WAF matches all methods on the path;
the app route itself only accepts POST).

| Protection | Setting |
| --- | --- |
| Per-IP quota | 6 calls / 300 s, fixed window |
| Hostnames | `www.albanandrieu.com`, `albanandrieu.com` |
| Human contact | `/api/support-contact` stays available |
| Normal action | `rate_limit`; excess is denied |
| Emergency kill switch | `alban_support_kill_switch=true` changes action to `deny` |

Before enabling, inspect the existing Garage state and live WAF settings:
`python3 scripts/security/check_vercel_waf.py --site alban --phase baseline --live`.
Then use `scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf`
to plan and apply from the LAN with the existing imported resource and state
lock; do not import a second time. Inspect the Terraform plan for **exactly one
rule on the Alban project, no Bababou or managed-ruleset drift**. The first
change is not deployed merely by merging the PR.

Emergency shutdown from the same state and workstation:

```bash
# Inspect the full plan first; apply only once approved.
scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf plan \
  -var='alban_support_kill_switch=true'
scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf apply \
  -var='alban_support_kill_switch=true'
# Restore normal rate limiting:
scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf plan \
  -var='alban_support_kill_switch=false'
scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf apply \
  -var='alban_support_kill_switch=false'
```

Verify effective WAF behavior with controlled low-volume HTTP requests,
without running a load test against a shared NAT. The application additionally
provides a server-side `SUPPORT_CHAT_ENABLED=false` switch, but changing a
Vercel environment variable requires an updated deployment.

LiteLLM support cost policy is **3 USD / 30d** for the *customer*
`site-support@albanandrieu.com` via
`scripts/truenas/reconcile-site-support-budget.py`. It is independent of
the existing shared OpenWebUI **10 USD / 30d** virtual key. Runtime enforcement
requires the customer identity to be forwarded, a working LiteLLM DB and live
verification; the policy file alone is not protection.

Langfuse v4 ingestion uses the existing Cloudflare Access service token:
the Langfuse Access application's policies have been extended in IaC, but
that change also requires a separate OpenTofu plan/apply and valid Langfuse
project API keys in the Vercel Production environment.

## Contrat commun des accès DAST — Alban, Bababou et FastAPI Sample

**15/12/2026 — audit de configuration, pas de recette runtime.** Ne pas
dupliquer une exception déjà disponible. Distinguer l'authentification
machine, la protection des déploiements, le WAF et les droits applicatifs.

| Cible canonique | Mécanisme existant (code) | Action avant tout ajout |
| --- | --- | --- |
| `www.albanandrieu.com` | `VERCEL_AUTOMATION_BYPASS_SECRET`, en-tête `x-vercel-protection-bypass` dans Nuclei et ZAP production ; OIDC de secours en Preview | Réutiliser, confirmer le préflight et inventorier le WAF |
| `www.bababou.com` | Automation Bypass / OIDC dans ZAP ; `NUCLEI_WAF_BYPASS_TOKEN` et `X-Nabla-Scan-Token` dans Nuclei | Tester d'abord le mécanisme natif dans un lot consommateur ; garder la règle custom de cette PR comme alternative non appliquée |
| `fastapi-sample.albandrieu.com` | Cloudflare Access Service Auth `zap-dast-service-auth`, secrets `CF_ACCESS_CLIENT_ID` et `CF_ACCESS_CLIENT_SECRET`, environnement GitHub `dast-truenas` | Vérifier les destinations Access, la présence du token dédié et la recette ZAP ; ne pas créer de règle Everyone/Bypass |
| `fastapi-sample.fastapicloud.dev` | ZAP Cloud public, préflight HTTP commun | Conserver sans exception tant qu'un blocage edge réel n'est pas démontré |

Sources des consommateurs : [Alban Nuclei](https://github.com/AlbanAndrieu/nabla-site-alban/blob/master/.github/workflows/nuclei-public.yml),
[Bababou Nuclei](https://github.com/AlbanAndrieu/nabla-site-bababou/blob/master/.github/workflows/security-deep.yml),
[Bababou ZAP](https://github.com/AlbanAndrieu/nabla-site-bababou/blob/master/.github/workflows/master-dast.yml),
[FastAPI ZAP](https://github.com/AlbanAndrieu/fastapi-sample/blob/master/.github/workflows/security-zap.yml),
[FastAPI Access](https://github.com/AlbanAndrieu/fastapi-sample/blob/master/docs/runbooks/zap-cloudflare-access.md).
La configuration Access reste dans [access.tofu](../cloudflare/access.tofu).

**Drift observé le 15/12 :** la lecture API du WAF actif Alban retourne une
règle custom active d'action bypass (conditions path et ip_address), absente
de l'IaC de ce module. Le WAF Bababou ne retourne aucune règle custom.
Ne pas supprimer, élargir, recopier ni accepter implicitement cette règle
Alban : réconcilier sa justification et son état dans un lot distinct avant
un plan global. Le garde-fou strict reste inchangé et doit refuser un
changement Alban dans le plan Bababou. L'inventaire ci-dessous est purement
descriptif : il ne valide ni la règle, ni les secrets d'automatisation, ni les
System Bypass Rules (API distincte), ni le runtime des scanners.

```bash
python3 scripts/security/check_vercel_waf.py --site alban --inventory --live
python3 scripts/security/check_vercel_waf.py --site bababou --inventory --live
```

Le résultat `WAF_INVENTORY_ONLY` fournit des compteurs expurgés sans nom de
règle, valeur d'en-tête, IP ni chemin. Ce n'est pas un `WAF_PREFLIGHT_PASS`.
Conserver le garde-fou de phase et celui du plan avant chaque apply.

Vercel [Protection Bypass for Automation](https://vercel.com/docs/deployment-protection/methods-to-bypass-deployment-protection/protection-bypass-automation)
documente l'évitement de Bot Protection et de certaines mitigations système,
mais pas des mitigations et limites liées à une attaque active. Ce secret
s'applique à tous les déploiements du projet : il est plus large que la
règle custom à trois conditions. Préférer un secret distinct par projet et
outil, jamais une valeur commune aux deux sites ; stocker dans Vaultwarden
et GitHub Secrets, uniquement en en-tête HTTPS vers l'origine autorisée.
Ne pas réutiliser les secrets Vercel sur FastAPI et ne pas les mettre dans
l'état Garage. Si l'accès natif couvre Nuclei Bababou, retirer la règle
custom proposée dans un lot revu avant tout apply, plutôt que cumuler les
deux exceptions. Si le custom est nécessaire, utiliser le plan borné décrit
ci-dessous ; la décision reste bloquée sans preuve du mécanisme natif.

Recette commune : préflight sans puis avec l'identité machine autorisée,
en-têtes et code HTTP évalués via `scan-contract.py http-preflight`, même
identité dans le scanner, aucun suivi de redirection avec credentials,
débit borné, rapports expurgés. Une réponse de mitigation ou un refus
d'authentification reste une couverture bloquée (NOT_RUN), pas une
vulnérabilité applicative ni un PASS. Le test négatif doit aussi vérifier
que les endpoints privés, l'autorisation OWNER, le quota du chatbot et
les contrôles WAF non concernés demeurent inchangés. Aucun changement de
facturation, de protection globale ou de droits applicatifs.

## Bypass du scan Nuclei (15 décembre 2026)

**CODED, NOT APPLIED / NOT VERIFIED.** La Bot Protection (`challenge`) bloque le scan
Nuclei planifié de `nabla-site-bababou` (préflight `WAF_BLOCKED`). Décision du
propriétaire le 15/12/2026 : contournement par **en-tête secret**, pas par IP. Côté
application, `security-deep.yml` envoie `X-Nabla-Scan-Token` quand le secret GitHub
`NUCLEI_WAF_BYPASS_TOKEN` existe (PR Draft #329 de `nabla-site-bababou`). Ici, une
règle custom d'action `bypass` sur `vercel_firewall_config.bababou`, **placée avant**
la règle de débit, avec trois conditions cumulées dans **un seul groupe** :

| Condition | Valeur |
| --- | --- |
| `host` `eq` | `www.bababou.com` |
| `header` `x-nabla-scan-token` `eq` | variable `nuclei_waf_bypass_token` (`sensitive`, sans défaut, ≥ 32 caractères) |
| `user_agent` `eq` | `Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)` |

Schéma du provider épinglé (3.15.3, lu dans la doc et `resource_firewall_config.go` du
tag `v3.15.3`) : `action.action` accepte `bypass`, `condition.type` accepte `header` et
`user_agent`, `op` accepte `eq`. Une configuration complète avec cette règle est acceptée
par `tofu plan` sur un état vide, hors réseau et avec un jeton API factice (aucun appel
à Vercel, aucun plan contre le live).

**À vérifier par le `plan` (non prouvé, ne pas supposer)** :

- Hobby documente 3 règles custom ; on ignore si la règle de débit compte dans ce quota.
- On ignore si `bypass` est accepté sur Hobby.
- On ignore si `bypass` écarte aussi l'inspection OWASP (en `log` seulement) et la Bot
  Protection ; seul le scan après `apply` le montre.
- Un `payment_required` est un **arrêt**, jamais un contournement par l'API ou un changement de forfait.

**Le jeton est en clair** dans l'état Garage, dans `tofu show -json` (champ `variables` et
valeur de la condition : le provider ne marque pas la valeur d'une condition comme
sensible) et dans un fichier de plan sauvegardé. Ne jamais les publier, les commiter ni
les rediriger vers des journaux ; supprimer le plan après l'`apply`. Le garde-fou de plan
exige que cette valeur soit la **seule** feuille sensible, ne l'affiche jamais et
n'en vérifie que la longueur (≥ 32). `check_vercel_waf.py --with-bypass` fait de même
sur la lecture live. Aucun des deux ne peut comparer le jeton à la valeur attendue.

Ordre propriétaire :

1. Générer un jeton d'au moins 32 caractères dans Vaultwarden (item dédié), sans espace en bordure.
2. Côté `nabla-site-bababou` : créer le secret GitHub `NUCLEI_WAF_BYPASS_TOKEN` avec la même valeur.
3. Exporter `TF_VAR_nuclei_waf_bypass_token` depuis cet item, étape `bw` passée par
   `bw-session run`. Jamais `-var=...` (visible dans la liste des processus), jamais affiché.
4. Contrôle hors ligne, puis `plan` sauvegardé et relu (voir « Adoption and rollout », étape 4) :
   `check_vercel_waf_plan.py` doit répondre `WAF_PLAN_ALLOWED: bypass + rate rules`, et le
   plan lisible doit montrer exactement deux règles ajoutées, la valeur du jeton en
   `(sensitive value)`. Arrêt si l'état Garage contient déjà une règle (le garde-fou
   répond `UNMANAGED_RULES_ALREADY_EXIST` : réconcilier d'abord).
5. `apply` du plan relu, puis suppression du fichier de plan.
6. Lecture seule : `python3 scripts/security/check_vercel_waf.py --phase rate-only --with-bypass --live`
   (`--phase enforced` seulement après un passage Enterprise explicite).
7. Relancer le scan Nuclei planifié : le préflight ne doit plus répondre `WAF_BLOCKED`.
   Un échec ici est un constat (bypass sans effet sur Bot Protection), pas un succès du scan.

Retour arrière : retirer la règle du HCL puis `plan` / `apply`, ou faire tourner le jeton
(nouvelle valeur dans Vaultwarden, `TF_VAR_...`, secret GitHub, `plan` / `apply`). Une
rotation est à prévoir si le fichier de plan, `tofu show -json` ou l'état ont fuité.

Limite préexistante, non traitée ici : l'état importé n'a ni `enabled` ni `managed_rulesets`
(voir la ligne H04 de `docs/runbooks/2026-11-21-roadmap-loop-state.md`), donc le garde-fou
de plan, qui compare `before` et `after`, peut refuser pour cette raison avant même la
règle bypass.

## Live configuration observed before this PR

- Vercel project: `prj_9eUAYmWQtHFIRKIOBYsumhU3QLU0`; team: `team_3vukFMXCzaUZEyGAqLAGmXaf`.
- WAF enabled; `bot_protection=challenge`; `gen/rce/xss/sqli=log`, not blocked.
- No existing custom rule, IP rule or rate limit.
- Attack status query returned no current anomalies (NOT a WAF false-positive analysis).
- Verified public custom domains: `bababou.com` (redirects to www), `www.bababou.com`, `bababou.albandrieu.com`.
- `*.vercel.app` deployments are protected separately and NOT included in the custom rate-limit rule.

## Desired policy (Hobby-safe default, Enterprise opt-in)

| Control | Desired behavior | Note |
| --- | --- | --- |
| Managed SQLi | `log` by default; `deny` if `enable_owasp_blocking=true` | `deny` requires Enterprise |
| Managed XSS | `log` by default; `deny` if `enable_owasp_blocking=true` | `deny` requires Enterprise |
| Managed RCE | `log` by default; `deny` if `enable_owasp_blocking=true` | `deny` requires Enterprise |
| Generic `gen` | `log`, active | Preserve baseline, false positives first |
| Bot Protection | `challenge`, active | Preserve existing behavior |
| Public rate limiting | **One rule**, `300 requests / 60 s / IP` (fixed-window), `deny` on excess, **without persistent action** | Hobby-compatible in principle; verify provider API/plan |
| Nuclei scan bypass | **One rule**, `bypass`: `host` + secret `x-nabla-scan-token` header + exact scan `User-Agent`, one group | See « Bypass du scan Nuclei » ; quota Hobby à confirmer par le plan |
| WAF | `enabled = true` | Cannot destroy the resource unintentionally |

The single rate-limit rule also fits Vercel Hobby. Do not add a second rate limit for `/api` while on Hobby (the bypass rule is the only other custom rule). The existing Bababou ZAP jobs throttle to **1 request/second**; the rate limit is intentionally higher, but simultaneous runners and shared NATs can still receive 429.

**Plan/entitlement gate:** the 22/11 `payment_required` already demonstrated OWASP `deny` is not available to this project. `enable_owasp_blocking=false` is intentional and must remain the default. The rate-limit-only plan should leave all OWASP actions unchanged; if Vercel still refuses a full-config update, **STOP** rather than bypass Terraform or modifying billing. OWASP `deny` is NOT claimed as achieved.

## Source of truth and state

- Config: [`main.tf`](main.tf), Vercel provider [`versions.tf`](versions.tf).
- Shared Garage S3 state: [`infrastructure/vercel-waf/terragrunt.hcl`](../../infrastructure/vercel-waf/terragrunt.hcl) → `root.hcl`; state key **`vercel-waf/tfstate.json`**.
- Use **only** `scripts/infra/terragrunt-safe.sh` from one LAN workstation. Garage lacks native distributed S3 locking; that script uses a host-local `flock` and makes state backups before apply. No simultaneous CI or second-workstation writer.
- Secrets: `VERCEL_API_TOKEN` from a secrets manager, plus `GARAGE_OPENTOFU_AWS_ACCESS_KEY_ID` and `GARAGE_OPENTOFU_AWS_SECRET_ACCESS_KEY`. Do not commit tokens, state files, plan files, request logs or private URLs. Ensure token has read/write WAF project rights.

## Read-only drift guard (new, 26 November 2026)

The Python checker makes only a GET of Vercel's active WAF when given `--live`. It prints a short PASS/FAIL code, never the raw WAF JSON, credentials or request data. It requires `VERCEL_API_TOKEN` as an environment variable (not as a command-line parameter). You may alternatively validate a private redacted JSON snapshot with `--file` or `--stdin`.

```bash
python3 -m unittest discover -s tests -p 'test_vercel_waf_preflight.py' -v
python3 scripts/security/check_vercel_waf.py --phase baseline --live
```

The `baseline` phase proves **no new custom rule**, OWASP `log`, bot `challenge` and the exact project/team. If unexpected rules have appeared, reconcile code/state first. After an independently reviewed and successful *rate-only* apply:

```bash
python3 scripts/security/check_vercel_waf.py --phase rate-only --live
```

Once the Nuclei bypass rule is applied as well, add `--with-bypass` (Bababou only, not
with `baseline`): the live WAF must then hold exactly the rate rule and the bypass rule.

The `enforced` phase applies only after Enterprise entitlement and `enable_owasp_blocking=true` have been reviewed and applied:

```bash
python3 scripts/security/check_vercel_waf.py --phase enforced --live
```

All phases are **read-only** and fail closed on policy drift. An `enforced` PASS is not a replacement for testing actual WAF response behavior.

## GitHub Actions static validation (no secrets)

The dedicated `vercel-waf-ci.yml` workflow validates `tofu fmt`, the pinned
Vercel provider schema (`tofu init -backend=false`, `tofu validate`) and the
Python policy and plan-rejection contracts on pull requests. It deliberately does **not** access
Garage, obtain a Vercel API token, import state, create a plan against live
infrastructure or call `apply`. A green workflow is necessary but not
sufficient for production acceptance.

Before any operator apply, compare the imported state, existing WAF rule IDs,
provider output and the exact reviewed plan. A full-config Vercel WAF resource
may re-submit unchanged managed-ruleset fields; if Vercel returns
`payment_required` even for the rate-only change, stop and preserve production
rather than forcing a paid capability or replacing the whole WAF via API.

## Adoption and rollout — already imported on 22/11; do not import again

1. Run the read-only `baseline` guard, inventory the live WAF and verify the operator state belongs to this exact project. If any new human-made rule exists, reconcile the HCL before proceeding.
2. From a single operator workstation with Garage access, verify `terraform`/`tofu`, `terragrunt`, credentials, and state ownership. Execute:

   ```bash
   python3 -m unittest tests.test_vercel_waf_contract -v
   python3 -m unittest discover -s tests -p 'test_vercel_waf_preflight.py' -v
   tofu -chdir=terraform/vercel-waf fmt -check
   tofu -chdir=terraform/vercel-waf init -backend=false -input=false
   tofu -chdir=terraform/vercel-waf validate

   scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf init -reconfigure
   scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf state list
   # Expected: vercel_firewall_config.bababou (already imported on 22/11)
   scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf plan -no-color
   ```

   `tofu init -backend=false` is **configuration validation only**, not Garage initialization. **Do not run `import` again** when `state list` already shows the firewall resource. State writes must never run on two workstations.

3. Examine the complete plan. With default `enable_owasp_blocking=false`, the ONLY intended change is insertion of **two** rules: the Nuclei scan bypass (host + secret header + exact User-Agent) and **one** non-persistent rate-limit rule on the three custom domains; SQLi/XSS/RCE must remain `log`. With Enterprise approval and `enable_owasp_blocking=true`, a separate future plan may additionally change SQLi/XSS/RCE `log → deny`. **STOP** if bot protection is disabled, generic detection changes, other managed classes are activated, a domain/route or unrelated rule is removed, the provider attempts a resource replacement, or a plan/entitlement requirement is unsupported.
4. **Automated local plan gate (rate-only):** generate a private plan against the
   already-imported Garage state. The checker accepts only an in-place update
   that introduces the approved Nuclei bypass rule and the **one** approved
   300/min/IP rule, while leaving OWASP, Bot Protection and every other property
   unchanged. Run it with `TF_VAR_nuclei_waf_bypass_token` exported (see
   « Bypass du scan Nuclei »): the saved plan then contains the token in clear.

   ```bash
   umask 077
   review_dir="$(mktemp -d)"
   trap 'rm -rf -- "$review_dir"' EXIT
   review_plan="$review_dir/bababou-waf.tfplan"

   scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf plan \
     -input=false -out="$review_plan"
   (cd infrastructure/vercel-waf && terragrunt show -json "$review_plan") |
     python3 scripts/security/check_vercel_waf_plan.py
   ```

   **STOP** unless the checker returns `WAF_PLAN_ALLOWED`. Its contract is
   intentionally narrow: it does not approve an Enterprise OWASP rollout or
   a provider reconciliation that changes unrelated attributes. `tofu show
   -json` includes sensitive state metadata: **never** publish its output,
   redirect it to Actions logs, or commit the plan. Review the exact
   human-readable plan separately before any apply.

5. Apply **the exact approved saved plan** only after the local gate and human review, from the **same operator shell** (before its `EXIT` cleanup trap runs), with the operator's approval:

   ```bash
   scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf apply "$review_plan"
   ```

   The wrapper backs up Garage state before apply. Never use `Vercel PUT` (whole WAF overwrite) or manual dashboard edits while Terragrunt is authoritative. If the provider requests a paid feature, stop; do not upgrade billing automatically.

## Validation after deployment

1. Run `check_vercel_waf.py --phase rate-only --with-bypass --live` (or `--phase enforced` only on Enterprise after explicit approval). Confirm bot challenge, generic log, firewall enabled, exactly one rate rule `300/60/ip/fixed_window/deny` and the Nuclei bypass rule; capture a redacted version/timestamp.
2. Smoke-test public homepage (`/fr`, `/en`), NRE, documents, PDF print and apex → www. Check preview deployment accessibility (preview auth unaffected), legal content visibility and no unexpected 403/429.
3. Observe real firewall **events**, false positives, requests behind NAT, rate-limit `429` and platform costs. Run low-rate authorized CI/ZAP; a WAF checkpoint is coverage blocked, **not** a passing scan. No high-volume or destructive production validation.
4. Rollback: revert the HCL policy only after reviewing current WAF/state drift, then use a new plan + `terragrunt-safe.sh ... apply`, or use Vercel's WAF audit restore **only as emergency break-glass**, recording drift and reconciling Terraform immediately.
5. Keep the PR draft until exact-SHA `fmt/validate`, contract tests, Garage state inspection, a clean plan and real acceptance are evidenced. `payment_required` is a hard stop, not success. No assertion of DEPLOYED based only on code or a healthy Preview.

Reference documentation:
- https://registry.terraform.io/providers/vercel/vercel/3.15.3/docs/resources/firewall_config
- https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting
- https://vercel.com/docs/vercel-firewall/vercel-waf/usage-and-pricing
- https://vercel.com/docs/vercel-firewall/vercel-waf
- https://github.com/AlbanAndrieu/nabla-site-bababou/blob/master/docs/security-zap-waf-remediation.md
