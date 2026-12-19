## ADDED Requirements

### Requirement: Observation fidèle

Les observations SHALL distinguer arrêt prévu, panne, inconnu et absence de preuve avec provenance.

#### Scenario: Relais absent
- **WHEN** une réponse est ancienne ou une App arrêtée volontairement
- **THEN** aucun faux DOWN/OK n'est produit.

### Requirement: Alertes et métriques

Les mesures SHALL être bornées et les notifications dédupliquées, sans faux zéro.

#### Scenario: Événement dupliqué
- **WHEN** plusieurs sources détectent le même incident
- **THEN** un reçu d'alerte attribué est conservé sans amplification.
