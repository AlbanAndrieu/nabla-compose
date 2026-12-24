## ADDED Requirements

### Requirement: Accès externe déclaré et borné dans le temps

Tout accès externe SHALL provenir d'une entrée revue du registre Git, avec une date de fin située au plus 90 jours après son début. Le registre SHALL NOT contenir de nom ni d'adresse.

#### Scenario: Entrée sans date de fin
- **WHEN** une entrée n'a pas de date de fin valide
- **THEN** le contrôle SHALL refuser le registre

#### Scenario: Accès échu
- **WHEN** la date de fin est passée et que les outils sont relancés
- **THEN** l'invité SHALL être absent de la politique Access et du groupe OpenWebUI, et son compte SHALL être fermé

#### Scenario: Accès échu encore déclaré
- **WHEN** le contrôle quotidien trouve un invité échu dans le registre
- **THEN** il SHALL le signaler chaque jour par son identifiant neutre, sans rien modifier

### Requirement: Application fermée par défaut

Une application SHALL rester fermée aux invités tant que son blocage n'est pas levé par une revue.

#### Scenario: Invité sur une application fermée
- **WHEN** une entrée demande OpenHands alors que sa porte est fermée
- **THEN** le contrôle SHALL refuser le registre et afficher la raison

### Requirement: Session approuvée

Chaque session Access d'un invité SHALL exiger une MFA et l'approbation du propriétaire.

#### Scenario: Aucun approbateur configuré
- **WHEN** une application est ouverte sans approbateur
- **THEN** le plan OpenTofu SHALL échouer

### Requirement: Budget dédié

Un invité SHALL utiliser uniquement `gpt-4.1`, sous un plafond personnel. Un budget existant différent SHALL être signalé, jamais remplacé.

#### Scenario: Budget réel différent
- **WHEN** LiteLLM porte un autre plafond que le registre
- **THEN** l'outil SHALL signaler `MISMATCH` sans rien modifier
