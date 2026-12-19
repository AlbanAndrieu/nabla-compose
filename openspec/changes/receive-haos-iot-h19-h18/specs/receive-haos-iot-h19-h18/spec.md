## ADDED Requirements

### Requirement: Continuité HAOS

La plateforme SHALL prouver sauvegarde restaurable, état Core/Supervisor et ancienne App inactive.

#### Scenario: Restauration non attestée
- **WHEN** un jeton ou reçu de sauvegarde manque
- **THEN** la porte reste NOT_RUN.

### Requirement: Inventaire durable

L'inventaire SHALL relier actifs et sources natives avec provenance sans créer d'équipement fictif.

#### Scenario: Identité conflictuelle
- **WHEN** deux observations ne concordent pas
- **THEN** le conflit est visible et non fusionné par défaut.
