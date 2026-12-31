## ADDED Requirements

### Requirement: Preuves de scan

La collecte SHALL distinguer analyse complète, partielle, refus, et correction vérifiée.

#### Scenario: Réimport
- **WHEN** un résultat est identique ou un finding absent
- **THEN** les doublons ne sont pas créés et absence seule ne clôture pas le finding.

#### Scenario: Nouveau reçu pour le même Test
- **WHEN** le marqueur ou l'ACK de l'import change, même si le Test, le run et le digest de l'artefact restent identiques
- **THEN** les compteurs indexés antérieurs deviennent inconnus jusqu'à une nouvelle vérification privée associée à cette génération ; un changement pendant la vérification interdit la publication du reçu.
- **AND** l'indexation ne confirme ni la complétude du scan ni la déduplication.

### Requirement: Inventaire crypto

Le contrôle SHALL inventorier protocoles, certificats, algorithmes et preuves de négociation, sans publier de clé.

#### Scenario: Compatibilité incertaine
- **WHEN** un durcissement risque de rompre une liaison
- **THEN** la migration reste bloquée jusqu'au canari et rollback approuvés.
