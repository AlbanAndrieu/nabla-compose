# Tâches — Convergence CTEM, scanners et crypto-agilité

## 1. Résidus H13/CRYPTO-03a–08

- [ ] 1.1 Adopter CLI commune sur consommateurs, éprouver corpus HTTP 38 cas et provenance des scans ZAP/Nuclei/Trivy/Prowler/SAST/CodeQL ; valider jetons scoped via mécanismes natifs, aucun contournement de WAF. **31/12 :** FastAPI #672 fusionnée, profils périmètre/fixture isolée et preuves ZAP séparées ; 429 rate_limited, 40018 FAIL maintenu. Recette des scans réels et de l’import NOT_RUN.
- [ ] 1.2 Recevoir deux scans natifs autorisés, SARIF validé, import/réimport DefectDojo avec ACK, déduplication et réouverture ; Devbox findings non vérifiés restent tels.
- [ ] 1.3 Inventorier CBOM/TLS/SSH/PQC sur chaque liaison Cloudflare/cloudflared/Traefik/Postgres/SSH/PKI et autres CRYPTO-03a–08 ; absence inconnue ; canari négociation, chaîne CA/SAN, P-256 et renouvellement/rollback selon ADR et échéances existantes.
- [ ] 1.4 Recetter trajectoire Sentry couplée, Wazuh et pilote forwarding sans retrait de l'indexeur natif ni nouveau scan permanent ; OASM conditionnel après H10.

- [ ] 1.5 Réceptionner la centralisation TrueNAS sous `/mnt/cpool/nabla-ops/reports` (CTEM, Amass, checkdmarc, scans Trivy, SBOM, Prowler, ClamAV, audit FastAPI) et `logs/cron/<user>`. Vérifier droits ACL, présence du rapport frais dans le montage FastAPI et historique conservé. CODED ; OWNER/LAN NOT_RUN. Aucun scan supplémentaire, import, ni déplacement/destruction de l'historique.
- [ ] 1.6 Joindre les compteurs Critical/High indexés par DefectDojo à une preuve privée fraîche de Test + run + digest ; distinguer indexation et complétude du scan. Ne jamais présenter l'absence de reçu comme zéro. **CODED/TESTED (30/12, fixtures) :** lier aussi le reçu au marqueur et à l'ACK de la génération d'import courante ; un réimport du même Test, même artefact, invalide l'ancien comptage. Reçu antérieur sans empreinte = inconnu jusqu'à nouvelle vérification privée. Vérification réelle, réimport/dédoublonnage et fraîcheur du dashboard NOT_RUN.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

Reprise 1.1 : [réception de la CLI de scans](../../../docs/recettes/h13-scan-contract.md). Réception connectée NOT_RUN.
