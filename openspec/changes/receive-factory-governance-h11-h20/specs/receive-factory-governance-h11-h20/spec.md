## ADDED Requirements

### Requirement: Isolation factory

Les workers SHALL rester sans accès hôte ni secrets réels, droits réduits et admission explicite.

#### Scenario: Demande hors périmètre
- **WHEN** un worker demande une ressource non autorisée
- **THEN** le job est refusé sans fallback.

### Requirement: Parité et gouvernance

La bascule SHALL être conditionnée par preuves de parité et rollback sans coexistence.

#### Scenario: Preuve manquante
- **WHEN** un reçu de gate ou d'arrêt des anciens writers manque
- **THEN** la bascule reste interdite.

### Requirement: Routes LiteLLM et lancement OpenHands contrôlés

L'infrastructure SHALL rendre les routes GPT-4.1 documentaire et Astra code explicites, scoped et plafonnées ; la correction mécanique SHALL rester sans modèle.

#### Scenario: Alias ou profil non démontré
- **WHEN** le lanceur ne peut pas attester le modèle demandé, un alias DOC peut basculer vers Astra ou une clé sort de son scope
- **THEN** il refuse la conversation et ne modifie ni profil global, ni droits, ni clé.

#### Scenario: Deux schedulers ou rollback incomplet
- **WHEN** le nouveau déclencheur et l'ancien writer sont encore actifs, ou la recette PT-01 n'est pas reçue
- **THEN** aucun apply de bascule ni retrait du wrapper n'est autorisé ; conserver une seule planification existante et le retour arrière.

### Requirement: Qualification hermétique des préflights hôte

Les tests hors ligne du préflight TrueNAS SHALL simuler les commandes de stockage,
LAN, DNS et TCP, sans requête réseau réelle ni modification des seuils du
préflight de production. Une erreur de connectivité simulée SHALL conserver
le même verdict bloquant que la sonde réelle.

#### Scenario: Préflight hors ligne et connectivité partielle

- **WHEN** les fixtures sont saines sauf une cible TCP indisponible
- **THEN** le préflight signale la cible en échec, vérifie les autres cibles,
  retourne un statut non nul et ne tente aucune connexion réelle.
