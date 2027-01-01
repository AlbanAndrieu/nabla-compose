## ADDED Requirements

### Requirement: Routage CyberBench borné

LiteLLM SHALL présenter des alias de test explicites avec clé scoped, concurrence 1, limites tokens/temps/budget et désactivation par défaut, sans fallback cloud ni modification des routes de production.

#### Scenario: Capacité non prouvée

- **WHEN** la route locale, licence, révision, budget, clé scoped ou capacité Workstation n'est pas attestée
- **THEN** le test reste NOT_RUN ou BLOCKED, aucun autre provider n'est appelé et aucune App TrueNAS ne démarre.

#### Scenario: Arrêt du lot

- **WHEN** une limite est atteinte ou une fuite de marqueur est observée
- **THEN** les requêtes de test cessent et les services existants conservent leurs routes et alertes.

### Requirement: Sources normalisées et non mutantes

Compose SHALL réutiliser les collecteurs et états d'alertes H13/H05/H17/H16 ; seules des métadonnées minimisées, versionnées et autorisées sont projetées en lecture seule vers FastAPI.

#### Scenario: Capteur muet ou journal hostile

- **WHEN** un capteur est absent, refusé, stale ou un événement contient un texte hostile
- **THEN** la projection conserve l'état source et les lacunes de visibilité, sans publier de texte libre ni déclencher une notification additionnelle.

#### Scenario: Détection source et analyse IA divergent

- **WHEN** une suggestion du modèle contredit une règle de détection ou un état DefectDojo
- **THEN** la règle, l'état, le transport et la preuve originaux demeurent inchangés.

### Requirement: Extensions conditionnées par une lacune prouvée

Toute nouvelle brique SOC/XDR/CTI SHALL être justifiée par une lacune mesurée de couverture, coût et ressources ; toute recette Deception connectée SHALL respecter H04/H10 et les preuves d'isolation.

#### Scenario: Lab ou infrastructure non reçu

- **WHEN** la couverture ou le confinement n'est pas prouvé
- **THEN** l'extension reste une étude NOT_RUN, sans service supplémentaire ni connexion du guest au SI.
