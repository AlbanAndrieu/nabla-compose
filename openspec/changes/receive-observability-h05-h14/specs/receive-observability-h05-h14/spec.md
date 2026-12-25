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

### Requirement: Entrées d'observabilité fermées par défaut

Les services d'observabilité sans authentification SHALL ne servir au LAN que les routes de sonde, de métriques, de requête et d'envoi déclarées ; la réception OTLP SHALL rester sur la boucle locale tant qu'aucun émetteur LAN authentifié n'est déclaré.

#### Scenario: Client anonyme du LAN
- **WHEN** un client du LAN demande une route d'administration de Loki, Mimir, Tempo ou Alloy
- **THEN** la passerelle répond 403 et le service continue de fonctionner.

#### Scenario: Émetteur OTLP non déclaré
- **WHEN** un hôte du LAN envoie des signaux OTLP sans être déclaré ni authentifié
- **THEN** la connexion est refusée.

### Requirement: Surveillance Keycloak sur Talos

Le catalogue et les consommateurs de surveillance SHALL utiliser l'origine applicative Talos active pour TCP et l'interface privée de gestion pour readiness et métriques, sans exposer celle-ci publiquement.

#### Scenario: Migration de l'origine Keycloak

- **WHEN** Keycloak est déclaré actif sur Talos
- **THEN** le catalogue cible le port applicatif 30238 sur taloscp01, Gatus vérifie le statut UP de /health/ready sur le port privé 30239, et Prometheus collecte /metrics avec le job keycloak sur ce même port privé.
