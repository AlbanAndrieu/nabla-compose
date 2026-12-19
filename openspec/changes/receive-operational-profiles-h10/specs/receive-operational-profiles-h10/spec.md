## ADDED Requirements

### Requirement: Profils non sensibles

Le système SHALL attribuer ressources et dépendances aux profils existants et interdire toute activation non reçue.

#### Scenario: Budget inconnu
- **WHEN** le calcul ou le reçu de reprise manque
- **THEN** la sélection reste non exécutable.

### Requirement: Reprise vérifiable

La supervision SHALL vérifier l'état effectif après reboot sans réveil global.

#### Scenario: Service volontairement arrêté
- **WHEN** le profil ne prévoit pas la reprise d'une App
- **THEN** l'arrêt n'est ni panne ni autorisation de démarrage.
