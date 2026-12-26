# Proposition — Placement des scanners de sécurité sur la workstation

## Why

TrueNAS manque de mémoire ; réserver le NAS aux données, aux services de confiance et aux sauvegardes. Exploiter le worker Talos de la workstation pour les traitements CPU des scanners, sans ajouter de pression sur le GPU LiteLLM ni ouvrir le réseau du Deception Lab.

## What Changes

- Étudier le déplacement d'Amass existant, un pilote Wapiti, Zeek et osquery, puis Greenbone/OpenVAS et OASM conditionnel.
- Revoir le contrat PostgreSQL unique (extension pg-gvm, privilèges et isolation) et définir des budgets CPU/RAM, des gates de capacité, des flux de preuves et un rollback.
- Ne pas créer de second moteur d'orchestration CTEM ou SIEM. Les recettes H13, H10 et HP-10 restent dans leurs changements d'origine.

## Capabilities

### New Capabilities

- `workstation-security-scanners` : placement, isolation, capacité et sécurité des données des nouveaux scanners, ainsi que les critères de décision pour leur adoption.

### Modified Capabilities

Aucune modification de service ni activation. Proposition à revoir avant architecture ou déploiement.

## Impact

H13 (CTEM), H10 (capacité/profils), H04/HP-10 (Deception), H08 (ressources), H17 (catalogue V2). Ordre global inchangé. Le statut runtime est NOT_RUN ; aucune cible scannée, aucun accès SSH ou secret.
