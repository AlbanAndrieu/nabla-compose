## ADDED Requirements

### Requirement: Placement contraint et budget

Les scanners de calcul SHALL utiliser exclusivement le worker workstation autorisé et SHALL préserver les budgets des dépendances TrueNAS et des travaux IA.

#### Scenario: Worker indisponible
- **WHEN** la workstation est indisponible, le quota dépassé ou la mesure de capacité absente
- **THEN** le scan est différé et aucun worker TrueNAS ni control plane ne le récupère.

#### Scenario: Producteurs concurrents
- **WHEN** un scan lourd est déjà en cours ou l'ancien cron Amass est actif
- **THEN** le nouveau job est refusé jusqu'à la libération de la réservation ou la clôture du canari sans concurrence.

### Requirement: Persistance et privilèges PostgreSQL

Le système SHALL conserver les données persistantes sur TrueNAS et SHALL refuser l'extension Greenbone mutualisée tant que la compatibilité et le moindre privilège ne sont pas prouvés.

#### Scenario: Extension ou privilèges non conformes
- **WHEN** pg-gvm ne passe pas la recette du major exact ou gvmd nécessite l'appartenance à un rôle superuser partagé
- **THEN** le cluster partagé n'est pas modifié ; une instance dédiée bornée sur TrueNAS peut être proposée à l'opérateur.

#### Scenario: Restauration et isolation
- **WHEN** une restauration de test ou la simulation de charge de feed échoue ou lit une autre base
- **THEN** l'activation reste bloquée et la preuve de rollback est conservée.

### Requirement: Collecte indépendante et périmètre

Les capteurs SHALL respecter les frontières H04/HP-10, le périmètre autorisé, les schémas de preuve existants et la séparation des statuts de santé et de scan.

#### Scenario: Capture ou agent invité
- **WHEN** Zeek ou osquery observe le lab
- **THEN** les données sont synthétiques et l'export expurgé passe par un collecteur indépendant ; aucun guest ne contacte le SI.

#### Scenario: Rapport manquant ou réimporté
- **WHEN** un rapport est absent, stale, refusé ou réimporté
- **THEN** son verdict reste explicite, sans faux PASS, DOWN arbitraire ni doublon.

### Requirement: Orchestration sans accès root au runtime

La plateforme OASM SHALL rester différée tant que son gain et une exécution isolée compatibles H10 n'ont pas été démontrés.

#### Scenario: Connecteur Docker
- **WHEN** le worker OASM nécessite docker.sock ou un proxy équivalent root
- **THEN** aucun socket hôte Talos ou TrueNAS n'est exposé ; seul un POC VM dédiée isolée et approuvé peut être étudié.
