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

### Requirement: Récupération de connexion fédérée H16

Le parcours SHALL permettre de changer de compte ou de fournisseur après un échec Entra sans affaiblir les contrôles single-tenant et OWNER.

#### Scenario: Mauvais compte Microsoft
- **WHEN** Microsoft refuse le compte avec AADSTS50020
- **THEN** une nouvelle tentative permet de sélectionner un autre compte ou GitHub sans boucle de redirection.

#### Scenario: Tenant incohérent
- **WHEN** Entra est activé sans tenant explicite ou avec une application appartenant à un autre tenant
- **THEN** le bootstrap refuse toute mutation et ne divulgue aucun secret.

#### Scenario: Compte non lié
- **WHEN** une identité étrangère ou non liée est présentée
- **THEN** aucun compte ni accès OWNER n'est créé automatiquement.

#### Scenario: Déconnexion et récupération
- **WHEN** le propriétaire demande un changement de compte ou une déconnexion
- **THEN** la session concernée est invalidée selon le contrat OIDC et le choix GitHub reste accessible.

### Requirement: Détection Keycloak sans preuve excessive

Le périmètre Keycloak SHALL limiter la confiance des en-têtes proxy aux sources
déclarées, conserver un audit borné sans représentation administrative, et
réutiliser Loki et Wazuh sans blocage en réponse à un signal non corrélé.

#### Scenario: Tentative non confirmée
- **WHEN** une connexion directe non autorisée, une erreur de login, un verrouillage ou une action administrative est observée
- **THEN** le signal est une observation ou tentative, pas une intrusion confirmée ; aucune réponse active n'est déclenchée.

#### Scenario: Visibilité insuffisante
- **WHEN** la source réseau, le collecteur authentifié ou la fraîcheur des événements ne sont pas prouvés
- **THEN** la recette reste NOT_RUN ou NOT_VERIFIED, sans ouvrir de route publique ni de route du lab vers le SI.
