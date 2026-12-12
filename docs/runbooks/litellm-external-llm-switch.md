# LiteLLM : couper les LLM externes, garder le GPU

**Statut :** `CODED` / `TESTED` hors ligne (règles Prometheus chargées le 12/12). LiteLLM n'est pas `DEPLOYED` : son conteneur date du 05/12 et ne prend le filtre qu'au redéploiement ci-dessous.

## Ce que fait l'interrupteur

Le LiteLLM de TrueNAS est le passage central des clients du homelab (Open WebUI, OpenClaw, Hermes, IDE, FastAPI Sample). Une route est **locale** si `model_info.nabla_local: true` dans [`apps/litellm/config.yaml`](../../apps/litellm/config.yaml) : ollama du GPU de la workstation (`172.17.0.57:11434`), `qwen` et `embedding` du LiteLLM workstation, et le routeur `auto`. **Toute autre route est externe**, y compris une route ajoutée plus tard sans marqueur : Anthropic, OpenAI, et `gpt-4.1*` / `text-embedding-*` relayés par la workstation vers Azure.

- `off` : LiteLLM redémarre sur les seules routes locales. Les chaînes de fallback perdent leurs cibles externes, et les paliers du routeur `auto` repassent sur `bonsai`.
- `on` : LiteLLM redémarre sur `config.yaml` tel quel.

Le filtre est [`apps/litellm/external-llm-filter.py`](../../apps/litellm/external-llm-filter.py). L'entrypoint le lance avant LiteLLM, et il écrit `/tmp/litellm-config.yaml` dans le conteneur. Une valeur autre que `on`/`off` empêche LiteLLM de démarrer : une faute de frappe ne doit ni rouvrir ni couper en silence. L'état vit hors de `/mnt/cpool/secrets`, où seul le CA PostgreSQL peut être monté (`scripts/secrets/audit_consumers.py`). Le seul `env_file` de LiteLLM reste le fichier de secrets obligatoire.

## Commandes (TrueNAS, root)

```bash
sudo bash scripts/truenas/litellm-external-llm.sh check
```

```bash
sudo bash scripts/truenas/litellm-external-llm.sh off
```

```bash
sudo bash scripts/truenas/litellm-external-llm.sh on
```

`off`/`on` écrivent `off` ou `on` dans `/mnt/cpool/litellm/switch/external-llm` (non secret, monté en lecture seule, hors Git ; absent = `on`), puis lancent `app.redeploy litellm`, soit environ 100 s de démarrage. `check` affiche l'état demandé et la première ligne de la config chargée, qui liste les routes retirées.

Quand c'est coupé, les clés limitées aux routes externes (Hermes, `coder`) reçoivent une erreur. Le chat Open WebUI et les crons OpenClaw continuent sur `bonsai`.

## Déploiement (une fois, après fusion)

Le redéploiement fait passer le conteneur du 05/12 (`main-stable`) à `v1.112.2`, épinglée par digest. Cette image démarre par `/app/docker-entrypoint.sh` ; elle a été vérifiée hors ligne jusqu'à `Uvicorn running`, interrupteur sur `off` comme sans fichier. Elle peut appliquer des migrations de schéma à la base `litellm` : sauvegarder d'abord.

```bash
sudo NABLA_RUNTIME_CHANGE_APPROVED=yes bash scripts/truenas/app-ops.sh backup litellm --apply
```

```bash
sudo NABLA_RUNTIME_CHANGE_APPROVED=yes bash scripts/truenas/app-ops.sh restart litellm --apply
```

```bash
sudo bash scripts/truenas/litellm-external-llm.sh check
```

Attendu : `on: config inchangée`, puis `/health/readiness` sain. Retour arrière : restaurer la sauvegarde logique de `litellm` et redéployer l'image précédente.

## Alertes de budget

[`apps/prometheus/rules/litellm-budget.rules.yml`](../../apps/prometheus/rules/litellm-budget.rules.yml) couvre les deux types de budgets LiteLLM en usage :

| Budget | Alerte | Seuil |
| --- | --- | --- |
| Clé virtuelle (`max_budget` de la clé) | `LiteLLMKeyBudgetLow` / `LiteLLMKeyBudgetExhausted` | moins de 20 % restant / 0 |
| Route (`max_budget` + `budget_duration: 7d` dans `config.yaml`) | `LiteLLMRouteBudgetLow` / `LiteLLMRouteBudgetExhausted` | 80 % / 100 % de la dépense sur 7 jours glissants |

Le plafond par route est copié dans une règle d'enregistrement `litellm:route_max_budget_usd:7d`. `tests/test_litellm_external_llm.py` échoue si un `max_budget` de route n'y figure pas ou diffère. Au 11/12, aucun budget d'équipe, d'utilisateur ou d'organisation n'est défini dans LiteLLM (métriques vides).

## Limites

- **LiteLLM de la workstation :** il détient aussi `ANTHROPIC_API_KEY` et les clés OpenAI, et garde des routes directes (`claude-sonnet-5-5`, `gpt-5.3-codex`…). Un client qui l'appelle directement n'est pas coupé par cet interrupteur. Seuls les relais passés par TrueNAS le sont. Sa config n'est pas versionnée (ansible-workstation).
- **Les montants sont ceux de LiteLLM**, pas la facture du fournisseur. Pour plafonner chez Anthropic quel que soit l'appelant : limite de dépense ou désactivation de la clé dans la Console (aucune clé Admin API n'est enregistrée).
- **Historique :** `increase()` part du premier échantillon scrapé (12/12) ; pendant les 7 premiers jours, la dépense antérieure n'est pas comptée.
- **Fenêtre de 7 jours :** l'alerte calcule sur 7 jours glissants, alors que LiteLLM remet son compteur à zéro par tranche de 7 jours. L'alerte peut donc précéder ou suivre de peu la bascule réelle.
