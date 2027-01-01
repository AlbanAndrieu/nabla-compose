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

### Requirement: Sonde API explicite du catalogue V2

Le catalogue SHALL déclarer `apiProbePath` seulement pour un GET en lecture seule
documenté sur le backend HTTP(S) de la route. Le chemin de readiness public,
la visibilité, le gateway et la politique Access restent indépendants. Le
consommateur SHALL conserver la compatibilité des anciens `probePath` API,
ne jamais inventer un chemin ni sonder un protocole natif comme HTTP.

#### Scenario: API sur un port distinct

- **WHEN** Dependency-Track expose son API sur 31083 et son interface sur 31084
- **THEN** seule l'entité API cible /api/version sur 31083 ; aucune ouverture WAN.

#### Scenario: API différente du contrôle HTTP public

- **WHEN** Prometheus déclare /-/ready et /api/v1/status/buildinfo
- **THEN** la sonde publique reste /-/ready et la sonde API utilise le second chemin.

#### Scenario: Réponse protégée ou non API

- **WHEN** le GET anonyme reçoit 401/403, redirection, HTML, timeout ou erreur 5xx
- **THEN** aucun faux vert API ; 401/403 signifie protection attendue (non
  fonctionnement authentifié), l'indisponibilité de preuve reste distincte
  d'une panne prouvée. Aucun secret, corps de réponse ou contournement TLS.

#### Scenario: Service externe ou protocole natif

- **WHEN** un site Vercel, Redis RESP ou Garage S3 n'offre pas de GET HTTP JSON
  déclaré sur un backend LAN HTTP(S)
- **THEN** aucune sonde API HTTP inventée ; l'état natif ou non vérifié subsiste.


### Requirement: Traces Tempo et évolution distribuée

Tempo SHALL conserver le mode monolithique sans dépendance Kafka active
tant que le pilote distribué n'est pas reçu. La configuration et les images
SHALL rester versionnées, sans obligation de sauvegarde de l'historique
des traces. Le pilote SHALL privilégier Kafka partagé et Garage S3 existants.

#### Scenario: Retour arrière sans sauvegarde des traces

- **WHEN** la migration Tempo 3 doit être annulée
- **THEN** Tempo 2 redémarre avec la configuration versionnée et un dataset
  vide distinct, sans réutiliser ni écraser les blocs 3.x ; l'historique
  n'est pas garanti.

#### Scenario: Qualification du pilote distribué

- **WHEN** un pilote Tempo microservices est étudié sur Talos
- **THEN** Kafka partagé et Garage sont qualifiés avec isolation des
  topics, groupes et buckets, rétention et quotas bornés, accès inter-réseaux
  protégé, preuve de rejeu et absence de dégradation de Sentry ; aucun
  déploiement ou changement de dépendance active implicite.
