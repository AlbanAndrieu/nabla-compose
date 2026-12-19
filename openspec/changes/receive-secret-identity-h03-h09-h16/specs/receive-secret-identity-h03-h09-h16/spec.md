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
