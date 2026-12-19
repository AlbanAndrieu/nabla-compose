## ADDED Requirements

### Requirement: Parité et refus

Le producteur SHALL publier la même révision et distinguer challenge, refus applicatif et état inconnu.

#### Scenario: Réception inter-dépôts
- **WHEN** les consommateurs présentent une révision différente ou un challenge
- **THEN** la preuve reste NOT_VERIFIED sans déclarer la parité ou le refus.

### Requirement: Inventaire fidèle

Le catalogue SHALL joindre les actifs physiques et versions observées sans inventer de santé, LTS ou source.

#### Scenario: Version absente
- **WHEN** une preuve d'image ou de version manque
- **THEN** l'état est inconnu et n'entraîne aucun upgrade automatique.
