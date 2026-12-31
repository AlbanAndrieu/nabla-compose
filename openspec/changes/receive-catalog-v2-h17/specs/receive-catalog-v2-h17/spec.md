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

### Requirement: Déclaration des capacités de supervision

Le producteur SHALL générer les identifiants de moniteurs Gatus actifs et jobs
Prometheus depuis leurs seules configurations natives ; une déclaration n'est
pas une observation de disponibilité.

#### Scenario: Sonde ajoutée ou désactivée
- **WHEN** une configuration native active est ajoutée ou désactivée
- **THEN** la projection V2 reflète la capacité, sans URL ni secret, sans deuxième liste de correspondances et sans supposer la santé du service.

### Requirement: Régénération atomique après Renovate

Renovate SHALL régénérer les quatre projections V2 depuis les sources natives
après les mises à jour Docker Compose, dans la même branche et sans modifier
les identités ni relations. L'exécuteur SHALL autoriser exclusivement les
commandes de génération et de vérification épinglées ; la CI conserve son
contrôle de cohérence.

#### Scenario: Mise à jour d'image groupée

- **WHEN** Renovate modifie une ou plusieurs références Docker Compose
- **THEN** une seule régénération par branche recalcule la révision commune et
  inclut les quatre fichiers dérivés; un échec ou une incohérence bloque la
  réception, sans modifier la politique de déploiement.
