# Conception

## Context

Ordre global inchangé : H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18. Préparation hors ligne possible; aucune activation sans autorisation et preuve d'isolation. ZAP/Nuclei restent les références. Cibles synthétiques explicitement autorisées uniquement. Aucun secret réel, accès aux données privées ou exposition WAN. Statuts CODED/TESTED/DEPLOYED/ACCEPTED distincts.

## Goals / Non-Goals

Réutiliser LiteLLM, Langfuse et les profils existants; alias de modèles explicites, budgets et traces expurgées. PentAGI uniquement à la demande après réception H10/H04; aucun nouveau service permanent ni exposition publique.

## Decisions

Contrat FastAPI commun; infrastructure Compose; worker workstation; projection privée Site. Réutiliser les contrôles AISEC et H13 existants. Échec fermé, limites de ressources et arrêt opérateur. Les preuves portent SHA, date UTC, environnement, scope, résultat et rollback.

## Risks / Trade-offs

Coût, faux positifs, capacité GPU et disponibilité des modèles à mesurer. Aucun résultat supposé.

## Relais Strix (décision du 21/12/2026)

Strix OSS 1.8.1 reste un CLI sur worker isolé, sans service Compose permanent ni socket Docker TrueNAS. L'alias privé `pentest` est injecté dans la configuration effective LiteLLM de TrueNAS seulement si `LITELLM_STRIX_PENTEST_ENABLED=YES`, le switch externe est on et la clé upstream dédiée est présente. Relais `openai/gpt-5.6` vers la Workstation via `LITELLM_WORKSTATION_API_BASE`. Le nom fourni par le propriétaire reste à confirmer sur le proxy réel ; aucune clé IDE/master ni fallback. Deux clés distinctes, scopes exacts, plafonds proposés de 5 USD sur 7 jours et deux requêtes parallèles ; pas de groupe chat/code. Les plafonds/prix effectifs, absence de fallback/cache, accès et expurgation des traces doivent être reçus aux deux étages avant tout scan. Aucun changement de Cloudflare/Keycloak (#705, #706 déjà fusionnées). Réutiliser le SARIF natif côté FastAPI.
