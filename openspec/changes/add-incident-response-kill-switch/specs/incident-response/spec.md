## ADDED Requirements

### Requirement: Révocation ciblée

La réponse SHALL identifier les comptes affectés par identifiants
immuables et distinguer sessions, refresh tokens, access tokens,
cookies applicatifs et secrets machines.

#### Scenario: Compte compromis

- **WHEN** une compromission d'identité est confirmée
- **THEN** révoquer les sessions sur chaque fournisseur concerné, vérifier
  les refus et verrouiller la réauthentification sans attendre si nécessaire,
  en préservant un compte de secours indépendant.

### Requirement: Préservation et confinement

La réponse SHALL préserver les preuves et snapshots explicites avant
l'activation du kill switch lorsque le risque le permet.

#### Scenario: Destruction ou exfiltration active

- **WHEN** attendre les snapshots aggraverait l'incident
- **THEN** isoler immédiatement le périmètre compromis, consigner le motif
  et recueillir ce qui reste sans restaurer ni effacer les preuves.

### Requirement: Journal de reprise

Le kill switch SHALL réserver un journal privé avant mutation, enregistrer
les résultats incrémentaux, refuser une réactivation par-dessus un journal
existant et limiter la reprise aux services effectivement arrêtés.

#### Scenario: Arrêt partiel

- **WHEN** une action échoue ou une interruption laisse un résultat incertain
- **THEN** le journal demeure disponible, les actions réussies sont
  distinguées des incertaines, et la reprise requiert leur rapprochement
  explicite ainsi qu'une signature YubiKey.

### Requirement: Reprise contrôlée

La reprise SHALL vérifier l'identité, les secrets renouvelés, l'intégrité,
les profils TrueNAS et le canal de secours avant réouverture.

#### Scenario: Réception absente

- **WHEN** le lab n'est pas accessible ou une preuve manque
- **THEN** le statut reste NOT_RUN ou PARTIAL et aucune action réelle
  n'est déclenchée par un agent.
