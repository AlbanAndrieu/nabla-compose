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

### Requirement: Alias pentest explicite et isolé

Le proxy SHALL exposer `pentest` uniquement après opt-in et utiliser exclusivement la route Workstation `gpt-5.6` avec deux clés dédiées sans groupe partagé ni fallback.

#### Scenario: Opt-in absent ou switch externe off

- **WHEN** la route n'est pas activée ou les LLM externes sont coupés
- **THEN** la configuration effective ne contient pas pentest.

#### Scenario: Clé upstream absente

- **WHEN** l'opérateur active pentest avec le switch externe on sans clé dédiée
- **THEN** la génération de configuration échoue sans divulguer de valeur ni utiliser une autre clé.
