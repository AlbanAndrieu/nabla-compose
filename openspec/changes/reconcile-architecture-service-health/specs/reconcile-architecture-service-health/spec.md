## ADDED Requirements

### Requirement: Architecture sans pfSense

Le catalogue SHALL déclarer pfSense et ses composants dérivés retirés, sans aucune relation, exposition ou sonde active vers eux, et SHALL désigner la Freebox comme unique routeur actif.

#### Scenario: Entité pfSense réactivée par erreur
- **WHEN** une entité pfSense repasse en `active` ou qu'une entité active la cible par `dependsOn`, relation ou passerelle d'exposition
- **THEN** le test de contrat échoue avant publication.

#### Scenario: Routeur principal
- **WHEN** le catalogue V2 est généré
- **THEN** `resource:default/freebox` est le seul `firewall-router` actif.

### Requirement: Raison des états inconnus

L'API de santé SHALL accompagner chaque entrée UNKNOWN d'une raison fermée, l'état déclaré du catalogue étant prioritaire sur l'observation.

#### Scenario: Preuve de relais périmée
- **WHEN** la dernière preuve relayée dépasse 900 s
- **THEN** l'entrée porte `reason: stale_evidence` et le Site l'affiche en STALE avec dernier état et âge, jamais en ok.

#### Scenario: Entité retirée
- **WHEN** une entité est `retired` ou `planned`
- **THEN** sa raison reflète cet état et le Site la masque par défaut.
