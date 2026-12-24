# Proposition — Accès invités nominatifs et à échéance

## Why

Demande du propriétaire du 23/12/2026 (BB-07 de nabla-site-bababou) : pouvoir ouvrir un accès à des personnes encore inconnues, par exemple un avocat, dans Cloudflare, OpenWebUI, OpenHands, OpenRAG et les documents de nabla-site-bababou. Chaque accès a une date de fin, passe par Git et dispose d'un budget LiteLLM sur GPT-4.1 dans une équipe dédiée.

## What Changes

- un registre unique versionné, `terraform/cloudflare/guest-access.json` : identifiant neutre, rôle, dates, applications, pièces ;
- une politique Cloudflare Access par application, avec approbation de chaque session et MFA ;
- une équipe LiteLLM `external-guests` et un plafond par personne ;
- un groupe OpenWebUI `external-guests`, vidé et fermé à l'échéance ;
- une porte par application, fermée tant que son blocage n'est pas levé.

Aucun invité, aucune application ouverte, aucun `apply` dans ce changement.

## Capabilities

### New Capabilities

- `guest-access` : accorder, limiter et retirer un accès externe par une revue Git.

### Modified Capabilities

Aucune spec acceptée modifiée.

## Impact

Rattachement : H16 (identité) et H12 (OpenWebUI, OpenRAG). Ordre global inchangé.

| Dépôt | Responsabilité |
| --- | --- |
| nabla-compose | Registre, Cloudflare Access, LiteLLM, OpenWebUI, OpenRAG, OpenHands, passerelle documentaire |
| nabla-site-bababou | Références publiques des pièces et parcours de demande ([BB-07](https://github.com/AlbanAndrieu/nabla-site-bababou/blob/master/openspec/changes/prepare-private-access-gates/tasks.md)) |
