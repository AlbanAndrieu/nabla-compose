## ADDED Requirements

### Requirement: Isolation des comparaisons

Le système SHALL interdire tout accès aux données, identités, secrets et outils réels depuis un lot de démonstration.

#### Scenario: Refus par défaut
- **WHEN** l'autorisation opérateur, le confinement ou la recette H10/H04 manque
- **THEN** le lot connecté est refusé et une simulation hors ligne reste possible.

### Requirement: Comparaison à variables contrôlées

Le laboratoire SHALL comparer la même fixture et le même modèle par LiteLLM et MCP direct autorisé, avec version, contexte et politique identifiés.

#### Scenario: Comparaison des chemins
- **WHEN** un lot est exécuté sur les deux chemins autorisés
- **THEN** le rapport distingue contrôle absent, contrôle bloquant, non testé et erreur de transport sans attribuer une différence au modèle seul.

### Requirement: Télémétrie minimale

Le laboratoire SHALL exclure les contenus bruts, marqueurs, données privées et clés des reçus et traces.

#### Scenario: Reçu expurgé
- **WHEN** un scénario s'achève
- **THEN** le reçu contient identifiants de lot/cas, profil, route, modèle/version, décision, latence, tokens si disponibles, SHA, et empreinte du canari seulement.
