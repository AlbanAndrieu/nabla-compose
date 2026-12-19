# Proposition — AI Security Lab V3

## Why

Démontrer l'apport réel des contrôles IA sur une architecture existante, en distinguant le modèle, l'application, la passerelle LiteLLM et l'autorisation MCP.

## What Changes

Définir un contrat commun, un runbook opérateur et une matrice d'évaluation. Réutiliser LiteLLM, Langfuse, OpenWebUI, Keycloak, le réseau DECEPTION et les capteurs existants.

Contexte commun : AI Security Lab V3, sous H04 et les roadmaps existantes ; aucune activation connectée avant les preuves d'isolation, aucun affaiblissement d'un service public, données synthétiques uniquement, autorisation opérateur et rollback. Le runbook de référence est dans nabla-compose : docs/runbooks/ai-security-lab.md.

## Capabilities

### New Capabilities

- `ai-security-lab` : Démontrer l'apport réel des contrôles IA sur une architecture existante, en distinguant le modèle, l'application, la passerelle LiteLLM et l'autorisation MCP.

### Modified Capabilities

Aucune capacité OpenSpec existante : première introduction dans ce dépôt.

## Impact

`apps/litellm`, `config/litellm`, profils et réseau DECEPTION, dashboards expurgés ; aucune configuration runtime changée par ce premier lot.
