## ADDED Requirements

### Requirement: Identité et secrets

Les consommateurs SHALL utiliser des identités scoped et une source approuvée, avec refus des accès étrangers.

#### Scenario: Source ou audience incorrecte
- **WHEN** une identité ou source non autorisée est présentée
- **THEN** l'accès est refusé et aucun secret n'est journalisé.

### Requirement: Rotation sûre

Les liaisons SHALL vérifier CA/SAN et disposer d'un rollback avant changement de secret ou trust.

#### Scenario: Échec de canari
- **WHEN** un client ne valide pas la nouvelle confiance
- **THEN** aucune généralisation n'est autorisée.
