# Tâches — Secrets applicatifs, identité et TLS

## 1. Résidus H03/H09/H16/H02 résiduel

- [ ] 1.1 H03/H02 : inventorier autres Apps et consommation fichier→conteneur, permissions, refus sans identité ; rotation postgres_exporter uniquement sur décision opérateur et preuve de restauration.
- [ ] 1.2 H09 : recevoir verify-full des clients restants, CA/SAN et double confiance, rotation canari et restauration.
- [ ] 1.3 H16 après H10 : revoir ADR source ESO, chart/pin/RBAC/TLS, canari lecture/rotation/restauration ; aucun bw serve exposé ni nouveau coffre.
- [ ] 1.4 Recevoir OIDC/JWKS/issuer/audience et refus de scope étranger ; Entra/SPIRE/PKI pilote sous consentement, fédération et identité CI séparées ; événements Keycloak expurgés.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.
