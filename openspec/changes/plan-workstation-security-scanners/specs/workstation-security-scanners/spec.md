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

Le système SHALL conserver les données persistantes sur le cluster PostgreSQL partagé TrueNAS. L'extension pg-gvm SHALL être installée uniquement dans `gvmd`. Le rôle upstream `dba SUPERUSER NOINHERIT NOLOGIN` est accepté explicitement par l'opérateur ; le login `gvmd_runtime` SHALL pouvoir SET ROLE dba, sans héritage ni option ADMIN.

#### Scenario: Extension ou privilèges non conformes
- **WHEN** pg-gvm ne passe pas la recette du major exact ou le login ne respecte pas le contrat dba accepté
- **THEN** l'activation reste bloquée ; aucun cluster supplémentaire n'est créé automatiquement.

#### Scenario: Restauration et isolation
- **WHEN** une restauration de test ou la simulation de charge de feed échoue, ou l'accès direct avant SET ROLE n'est pas conforme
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

### Requirement: Candidat de scan inerte avant réception

Le rendu du pilote SHALL exiger une image épinglée revue, un run manuel et une cible HTTPS staging privée, SHALL rester suspendu et SHALL ne pas modifier le cluster ni importer automatiquement.

#### Scenario: Candidat Wapiti hors périmètre
- **WHEN** la cible n'est pas une URL HTTPS nommée sans identifiants ni query, l'adresse n'est pas un hôte IPv4 privé, ou le digest est absent
- **THEN** le rendu est refusé et aucun workload n'est créé.

#### Scenario: Stockage et egress minimaux
- **WHEN** le candidat est rendu
- **THEN** un seul endpoint TCP /32 est permis par sa règle dédiée, DNS et ingress restent fermés, le cache est borné et les rapports restent sur un volume TrueNAS privé pré-approuvé ; aucun PVC destructible implicite.

### Requirement: Agrégats intermédiaires non qualifiants

Les projets Zeek et osquery SHALL commencer par des données agrégées sans informations d'identification, et SHALL rester distincts des reçus HP-10 acceptés.

#### Scenario: Logs Zeek manquants ou sensibles
- **WHEN** une projection privée est calculée sur la capture synthétique arrêtée
- **THEN** les journaux absents restent null, les pertes inconnues restent null, seuls les nombres sont conservés et la projection reste UNQUALIFIED jusqu'à la recette HP-10.

#### Scenario: Pack Ubuntu
- **WHEN** le pack osquery est étudié sur Ubuntu de confiance
- **THEN** ses requêtes planifiées retournent seulement des comptages, sans données brutes ni activation de Wazuh ou accès réseau par le guest.

### Requirement: Bascule Amass à producteur unique

Le canari Amass sur workstation SHALL rester suspendu sans egress ajouté et réutiliser la base assetdb avec TLS verify-full. Après enrôlement, les deux producteurs SHALL détenir le même verrou coopératif exclusif et vérifier le sélecteur avant toute découverte ; aucun repli automatique.

#### Scenario: Verrou, état ou stockage indisponible
- **WHEN** la fence est absente après enrôlement, le verrou est détenu, les métadonnées sont incorrectes ou le producteur n'est pas sélectionné
- **THEN** le producteur est refusé avant le scan et aucune base éphémère n'est substituée à assetdb sur Talos.

#### Scenario: Bascule ou retour arrière
- **WHEN** le canari ou l'ancien cron doit reprendre la production
- **THEN** le changement de sélection est réalisé sous le même verrou après preuve d'arrêt de l'autre producteur et recette NFS inter-hôtes ; en cas de doute aucun failover automatique n'a lieu.

### Requirement: Qualification Greenbone séparée du cluster partagé

La recette pg-gvm SHALL s'exécuter sur un cluster PostgreSQL 18 jetable, basé sur une image et des paquets épinglés, sans connexion ni volume de production. Elle SHALL refuser toute substitution silencieuse du PostgreSQL de référence ; aucun résultat SQL seul ne qualifie le runtime gvmd.

#### Scenario: Qualification sans accès au homelab
- **WHEN** une PR modifie le Dockerfile, le SQL ou le lanceur de qualification, ou le dispatch manuel est approuvé
- **THEN** un runner GitHub hébergé réalise seulement le build épinglé et les fixtures synthétiques sans réseau, sans secret ni volume de production ; aucun scan, push d'image ou déploiement n'est autorisé. Le verdict reste distinct du runtime gvmd.

#### Scenario: Dépendance ou privilège incompatible
- **WHEN** la recette ne conserve pas les paquets existants ou le rôle runtime n'a pas le SET ROLE dba prévu, hérite de dba ou possède d'autres privilèges inattendus via SET ou USAGE
- **THEN** la recette est refusée ; la branche cluster partagé reste non qualifiée, même si l'extension est disponible.

#### Scenario: Isolation et restauration
- **WHEN** l'extension C est testée sous le compte dédié
- **THEN** les tests pgTAP portent sur des valeurs synthétiques, une base voisine refuse la connexion directe avant SET ROLE (dba a accès au cluster) et une sauvegarde/restauration est vérifiée dans le cluster jetable ; toute preuve manquante reste NOT_RUN.

#### Scenario: Préflight Talos avant scanner
- **WHEN** le candidat de préflight est rendu pour un hôte PostgreSQL privé explicitement revu
- **THEN** un Job suspendu sur le worker autorisé effectue uniquement des lectures avec TLS verify-full et une règle egress TCP 5432 /32 ; aucun secret, scanner, Service public, PVC ou migration n'est généré. Un PASS SQL/TLS ne déverrouille pas le déploiement gvmd.
