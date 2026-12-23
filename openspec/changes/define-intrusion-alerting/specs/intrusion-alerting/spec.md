## ADDED Requirements

### Requirement: Couverture prouvée avant tout ajout

L'étude SHALL publier une matrice reliant chaque technique ATT&CK retenue à un actif, une source, une règle, une preuve datée et un statut, et SHALL justifier tout nouveau composant par un écart que l'existant ne peut pas combler.

#### Scenario: Source codée mais non observée

- **WHEN** une règle existe dans Git sans preuve d'événement récent
- **THEN** la matrice indique `NOT_RUN` et la technique n'est pas comptée comme couverte.

#### Scenario: Couverture minimale

- **WHEN** la matrice est soumise à revue
- **THEN** elle traite, pour le homelab et pour la workstation, l'accès initial, les identifiants, l'élévation de privilèges, la persistance, le mouvement latéral, l'exfiltration et la neutralisation des défenses
- **AND** chaque écart accepté porte un motif et une date de revue.

### Requirement: Qualification sans surestimation

Chaque alerte de sécurité SHALL porter un seul état parmi `TENTATIVE`, `INTRUSION_PROBABLE`, `INTRUSION_CONFIRMEE` et `VISIBILITE_PERDUE`, et une règle automatique SHALL NOT attribuer `INTRUSION_CONFIRMEE`.

#### Scenario: Attaque sans effet

- **WHEN** une rafale d'échecs de connexion n'est suivie d'aucun succès
- **THEN** l'état est `TENTATIVE`.

#### Scenario: Succès après une rafale

- **WHEN** une connexion réussit depuis la source d'une rafale d'échecs, dans la fenêtre définie par la règle
- **THEN** l'état est `INTRUSION_PROBABLE` et l'alerte est immédiate.

### Requirement: Alerte immédiate sur Slack

Une `INTRUSION_PROBABLE` SHALL être notifiée sur Slack en moins de 5 minutes après l'arrivée de l'événement dans la source, par Alertmanager puis Apprise, avec l'état, la règle, l'actif, l'heure et un lien vers la fiche de réponse.

#### Scenario: Événements répétés

- **WHEN** le même signal se répète pour le même actif
- **THEN** une seule notification groupée est envoyée, avec le nombre d'occurrences.

#### Scenario: Libellé manquant

- **WHEN** une règle ne fournit pas l'actif ou l'état
- **THEN** le contrôle hors ligne échoue avant publication.

### Requirement: Synthèse quotidienne sur Telegram et Slack

Le briefing OpenClaw SHALL contenir une section sécurité couvrant les dernières 24 heures, y compris les alertes déjà résolues, et la même synthèse SHALL être livrée sur Slack.

#### Scenario: Attaque nocturne terminée

- **WHEN** une alerte commence à 3 h et se termine à 4 h
- **THEN** la synthèse de 8 h la mentionne sur les deux canaux, avec ses heures de début et de fin.

#### Scenario: Aucun événement et capteurs sains

- **WHEN** aucune alerte n'est survenue et que toutes les sources attendues sont fraîches
- **THEN** la section indique « aucun signal » et le nombre de sources vérifiées.

#### Scenario: Source muette

- **WHEN** une source attendue est absente, périmée ou refusée
- **THEN** la section nomme cette source en `VISIBILITE_PERDUE` et n'affiche jamais « RAS » pour la sécurité.

#### Scenario: Un canal en échec

- **WHEN** la livraison échoue sur un canal
- **THEN** l'autre reçoit la synthèse et signale l'échec.

### Requirement: Contenu hostile neutralisé

Les notifications SHALL contenir uniquement des champs fermés produits par le collecteur et SHALL NOT inclure de journal brut, secret, nom de compte ou contenu de requête.

#### Scenario: Instruction cachée dans un journal

- **WHEN** un champ contrôlé par l'attaquant contient une instruction destinée au modèle
- **THEN** ce champ n'atteint ni le modèle, ni les canaux, et les lignes de sécurité restent identiques à celles du collecteur.

### Requirement: Chaîne d'alerte surveillée de l'extérieur

La chaîne SHALL émettre un signal de vie contrôlé hors de TrueNAS, et son interruption SHALL être notifiée en moins de 30 minutes par un chemin indépendant de TrueNAS.

#### Scenario: TrueNAS indisponible

- **WHEN** Loki, Alertmanager, Apprise et OpenClaw sont arrêtés ensemble
- **THEN** l'observateur externe notifie `VISIBILITE_PERDUE` sans transmettre de donnée de sécurité.

#### Scenario: Maintenance annoncée

- **WHEN** une maintenance bornée est déclarée
- **THEN** la notification est différée jusqu'à la fin prévue, puis la surveillance reprend seule.

### Requirement: Alertes testées et exploitables

Chaque règle SHALL disposer d'un test hors ligne positif et négatif, d'un scénario bénin de réception, d'une fiche de réponse et d'un budget de 2 fausses alertes immédiates par semaine au plus avant activation.

#### Scenario: Règle trop bruyante

- **WHEN** une règle dépasse ce budget pendant l'observation
- **THEN** elle reste limitée à la synthèse jusqu'à son réglage.

#### Scenario: Réponse humaine

- **WHEN** une alerte est reçue
- **THEN** la fiche décrit la vérification, la conservation des preuves et le confinement, dont chaque action destructive exige l'accord du propriétaire.
