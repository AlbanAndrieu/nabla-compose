# H11/H21 — continuité RSS et budget IA

## Item

Maintenance sans repriorisation ; tâches RSS existantes conservées.
Le signal LiteLLM du référent est une estimation glissante, pas la preuve
d'un compteur périodique épuisé ni d'une bascule effective.

## Préconditions

Propriétaire / Workstation autorisé à lire l'état réellement déployé.
Aucune hausse de budget, rotation de clé, activation GPU ou redémarrage
implicite. Conserver Langfuse/ClickHouse dans leur état décidé.

## Commandes

Hors ligne :

```bash
uv run pytest -q tests/test_litellm_weekly_model_budgets.py tests/test_freshrss_handoff_contract.py tests/test_hermes_litellm_budget_contract.py
```

Depuis la Workstation autorisée : comparer les SHA servis et les reçus
privés aux contrats versionnés et au runbook
[convergence](../runbooks/fastapi-control-plane-convergence.md).
Lire les alertes Prometheus et les compteurs périodiques LiteLLM sans
requête d'inférence payante ; vérifier la configuration de repli déployée.

## Critères d'acceptation

Cron unique et FreshRSS 24/7 effectif, nuit complète et dimanche observés,
publication Cloud datée ; refus/quota/repli attestés séparément.
Ne pas déduire une résolution d'une fusion Git. Une dépense nouvelle
exige l'accord du propriétaire.

## Reçu

24/12 devbox : 17 tests et 6 sous-tests PASS. Runtime NOT_RUN, pas d'accès
aux reçus privés. Référent : LiteLLMRouteBudgetExhausted firing depuis le
21/12 ; #756 désormais MERGED (lecture GitHub de cette passe), pas une
preuve de déploiement ni de résolution. Propriétaire / Workstation et
référent infra renseignent UTC, versions, compteur et résultat effectif.
