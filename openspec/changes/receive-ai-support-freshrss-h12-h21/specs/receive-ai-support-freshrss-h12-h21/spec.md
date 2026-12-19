## ADDED Requirements

### Requirement: Scopes et coûts

Le service SHALL conserver les scopes, rétention, budgets et refus propres à chaque usage.

#### Scenario: Confusion des identités
- **WHEN** une clé support tente un corpus privé
- **THEN** l'accès est refusé sans trace brute.

### Requirement: Publication fraîche

Le flux SHALL publier des sélections fraîches, sans réutiliser un lot expiré.

#### Scenario: Cron non exécuté
- **WHEN** une nuit ou un dimanche ne produit aucune preuve
- **THEN** le statut reste non reçu et aucun lot expiré n'est présenté comme frais.
