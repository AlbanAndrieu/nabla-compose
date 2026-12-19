## ADDED Requirements

### Requirement: Composants minimaux et inertes

Le système SHALL utiliser des leurres synthétiques sans accès production ni action réelle contre une source.

#### Scenario: Leurre activé
- **WHEN** un récepteur ou une fixture est utilisé dans le laboratoire
- **THEN** seuls les signaux synthétiques attribués au run sont produits et aucune action réelle n'est entreprise.

### Requirement: Export indépendant

Le système SHALL recevoir uniquement les événements normalisés et expurgés depuis un collecteur de confiance après arrêt et validation.

#### Scenario: Reçu incomplet ou brut
- **WHEN** la provenance est absente ou un corps brut est présent
- **THEN** l'import est refusé et aucune trace brute ne rejoint le SI.

### Requirement: Capacité et disponibilité

Le système SHALL vérifier la capacité et la disponibilité des composants réellement nécessaires avant la recette.

#### Scenario: Langfuse indisponible
- **WHEN** Langfuse ou son stockage n'est pas disponible ou un budget est dépassé
- **THEN** la cellule connectée de mesure reste NOT_RUN, sans redémarrage automatique ni zéro inventé.

### Requirement: Séparation des périmètres

Le système SHALL maintenir le domaine public et les capteurs de production hors du laboratoire.

#### Scenario: Demande de changement WAN
- **WHEN** le pilote privé demande une dépendance ou une exposition publique non nécessaire
- **THEN** le déploiement n'est pas autorisé dans le cadre de ce changement.
