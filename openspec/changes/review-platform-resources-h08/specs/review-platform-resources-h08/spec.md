## ADDED Requirements

### Requirement: Convergence conditionnelle

La convergence SHALL être justifiée par besoin mesuré et recette de sauvegarde/restauration.

#### Scenario: Volume ou DB non attesté
- **WHEN** une dépendance ou le rollback est incertain
- **THEN** le changement reste parqué.
