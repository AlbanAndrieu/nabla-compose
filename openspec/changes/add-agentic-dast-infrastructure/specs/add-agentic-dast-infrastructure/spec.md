## ADDED Requirements

### Requirement: Infrastructure IA et PentAGI optionnel

Le système SHALL respecter le contrat DAST-03/06 : Réutiliser LiteLLM, Langfuse et les profils existants; alias de modèles explicites, budgets et traces expurgées. PentAGI uniquement à la demande après réception H10/H04; aucun nouveau service permanent ni exposition publique.

#### Scenario: Préparation et réception contrôlées

- **WHEN** une exécution est demandée
- **THEN** les prérequis, le périmètre autorisé et les limites sont vérifiés avant activation
- **AND** les preuves sont conservées sans données sensibles

#### Scenario: Prérequis absent

- **WHEN** une autorisation ou une preuve d'isolation manque
- **THEN** l'exécution est refusée et le statut reste NOT_RUN ou DENIED sans résultat inventé.
