## ADDED Requirements

### Requirement: Preuves de scan

La collecte SHALL distinguer analyse complète, partielle, refus, et correction vérifiée.

#### Scenario: Réimport
- **WHEN** un résultat est identique ou un finding absent
- **THEN** les doublons ne sont pas créés et absence seule ne clôture pas le finding.

### Requirement: Inventaire crypto

Le contrôle SHALL inventorier protocoles, certificats, algorithmes et preuves de négociation, sans publier de clé.

#### Scenario: Compatibilité incertaine
- **WHEN** un durcissement risque de rompre une liaison
- **THEN** la migration reste bloquée jusqu'au canari et rollback approuvés.
