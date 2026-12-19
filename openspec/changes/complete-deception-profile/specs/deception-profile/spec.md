## ADDED Requirements

### Requirement: Préparation complète du profil

Le système SHALL vérifier les inventaires, dépendances, budgets, acteurs de démarrage et continuité avant toute transition.

#### Scenario: Dépendance ou acteur inconnu
- **WHEN** un acteur, une ressource critique ou une dépendance n'a pas de preuve fraîche
- **THEN** le plan est non exécutable et identifie la condition manquante.

### Requirement: Transition et reprise sûres

Le système SHALL conserver un état persistant en refus fermé, protéger la transition sous verrou exclusif et permettre un retour arrière exact.

#### Scenario: Interruption ou état manquant
- **WHEN** une transition est interrompue, l'état devient invalide ou un reboot survient
- **THEN** aucune réactivation automatique n'a lieu et seule une procédure de récupération approuvée peut restaurer l'état.

### Requirement: Frontières de données et identités

Le système SHALL exiger les preuves indépendantes de séparation des datasets, identités, réseau et outils avant activation.

#### Scenario: Tentative de mélange de profils
- **WHEN** DECEPTION est sélectionné avec un autre profil ou une preuve de séparation manque
- **THEN** l'activation est refusée ; le plan indique BLOCKED.

### Requirement: Continuité et arrêt d'urgence

Le système SHALL préserver les fonctions critiques hors laboratoire et un arrêt indépendant vérifié.

#### Scenario: Échec de recette
- **WHEN** le kill switch, la restauration ou la continuité d'un service critique échoue
- **THEN** le lot s'arrête, le profil reste FAILED_SAFE et l'opérateur reçoit un reçu expurgé.
