## ADDED Requirements

### Requirement: Isolation factory

Les workers SHALL rester sans accès hôte ni secrets réels, droits réduits et admission explicite.

#### Scenario: Demande hors périmètre
- **WHEN** un worker demande une ressource non autorisée
- **THEN** le job est refusé sans fallback.

### Requirement: Parité et gouvernance

La bascule SHALL être conditionnée par preuves de parité et rollback sans coexistence.

#### Scenario: Preuve manquante
- **WHEN** un reçu de gate ou d'arrêt des anciens writers manque
- **THEN** la bascule reste interdite.
