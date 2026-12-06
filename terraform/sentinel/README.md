# Microsoft Sentinel pilot — personal Nabla subscription

Owner decisions 05–06/12/2026 (tenant `441414ec` kept; the Entra Suite trial
started by mistake in the other tenant `b3671f18` is not used): use the Azure free-trial credit on **Sentinel +
Entra ID P2 trials** rather than Defender for Cloud (no Azure workload to
protect) or VMs. Tenant `441414ec-…`, subscription `6391d770-…` (offer
`FreeTrial`, spending limit **on**: Azure stops instead of billing).

## What this unit creates

| Resource | Why | Cost guard |
|---|---|---|
| `rg-nabla-sentinel` (francecentral) | container | — |
| `law-nabla-sentinel` (PerGB2018) | Log Analytics workspace | `daily_quota_gb = 1`, retention 30 days |
| Sentinel onboarding | SIEM on the workspace | 31-day trial: 10 GB/day free |
| Entra diagnostic setting `nabla-sentinel` (`entra_log_export = true`) | Entra audit, sign-in and risk logs | under the daily cap |
| 6 analytics rules `kc01`…`kc06` (`keycloak-rules.tofu`) | Keycloak broker app as Entra sees it: failure bursts, non-allowed account, other-tenant account, unexpected country, risky sign-in (P2), app credential/consent change | incidents only |
| Budget `nabla-sentinel-pilot` | e-mail at 50 % actual and 90 % forecast of 30 €/month | alerts only |

It never changes the spending limit, buys a license, or enables a paid
Defender plan (see `terraform/defender-free`).

## Apply (workstation only)

State: HCP org `nabla`, workspace `sentinel-nabla-state` (local
execution), apart from `entra-nabla-state`. CI never applies this unit: the
GitHub OIDC apps hold no Azure RBAC role, by design.

```bash
export AZURE_CONFIG_DIR="$HOME/.local/state/nabla-entra/azure-cli"   # YubiKey session
export TF_VAR_budget_contact_email="<owner e-mail>"                    # never committed
printf 'hostname = "app.terraform.io"\norganization = "nabla"\nworkspaces { name = "sentinel-nabla-state" }\n' \
  > "$HOME/.local/state/nabla-entra/bootstrap/sentinel.tfbackend"
tofu -chdir=terraform/sentinel init -lockfile=readonly -backend-config="$HOME/.local/state/nabla-entra/bootstrap/sentinel.tfbackend"
tofu -chdir=terraform/sentinel plan
```

## Keycloak rules: scope

They read Entra `SigninLogs`/`AuditLogs` for `nabla-iam-keycloak-broker`.
Keycloak's own events (GitHub logins, `LOGIN_ERROR`, admin events) stay on
Talos until a shipper sends them to the workspace (Logs Ingestion API, custom
table): not done yet.

## Entra ID P2 trial (owner, portal)

Active since 06/12/2026 (`AAD_PREMIUM_P2`, assigned to the native admin
`admin@albanandrieuhotmail.onmicrosoft.com`; the invited personal account
cannot manage licenses in the Microsoft 365 admin center). A license needs a
usage location on the user.


A license trial cannot be bought with Azure credit nor through OpenTofu:
Entra admin center → **Billing → Licenses → All products → Try / Buy →
Microsoft Entra ID P2 → Free trial → Activate**, then assign the license to
the owner account. Afterwards set `entra_log_export = true` and apply again.
The 409 `InvalidAuthenticationToken` (empty message) seen on 05–06/12 came
from the unregistered resource providers `microsoft.aadiam` and
`Microsoft.Insights`, not from the account or the license: the provider block
now registers them.

## Trial end

The credit expires 30 days after sign-up (portal: Cost Management →
Credits). With the spending limit on, Azure then disables the subscription;
nothing is billed. To keep the workspace, upgrade the subscription first, a
paid decision for the owner.
