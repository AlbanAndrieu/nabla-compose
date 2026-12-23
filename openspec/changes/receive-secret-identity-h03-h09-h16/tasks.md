# Tâches — Secrets applicatifs, identité et TLS

## 1. Résidus H03/H09/H16/H02 résiduel

- [ ] 1.1 H03/H02 : inventorier autres Apps et consommation fichier→conteneur, permissions, refus sans identité ; rotation postgres_exporter uniquement sur décision opérateur et preuve de restauration.
- [ ] 1.2 H09 : recevoir verify-full des clients restants, CA/SAN et double confiance, rotation canari et restauration.
- [ ] 1.3 H16 après H10 : revoir ADR source ESO, chart/pin/RBAC/TLS, canari lecture/rotation/restauration ; aucun bw serve exposé ni nouveau coffre.
- [ ] 1.4 Recevoir OIDC/JWKS/issuer/audience et refus de scope étranger ; Entra/SPIRE/PKI pilote sous consentement, fédération et identité CI séparées ; événements Keycloak expurgés.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

## 2. H16 — incident AADSTS50020

- [x] 2.1 Identifier en lecture seule le tenant de l'application, le tenant configuré et le compte propriétaire attendu ; documenter le résultat sans secret.
- [x] 2.2 Durcir le bootstrap : tenant explicite, contrôle tenant/client ID, absence de fallback organizations si Entra actif ; tests de refus avant mutation.
- [ ] 2.3 Configurer la sélection du compte Microsoft et le retour au choix du fournisseur après erreur ; coordonner le parcours FastAPI et le logout OIDC.
- [ ] 2.4 Tester compte erroné, changement de compte, connexion GitHub, refus des comptes non liés, logout et absence de fuite de secrets.
- [ ] 2.5 Recevoir le lien Entra propriétaire sur Talos après autorisation ; vérifier rollback et preuves au SHA exact. GitHub confirmé par le propriétaire le 19/12, recette de non-régression du futur correctif NOT_RUN.

Reprise 1.3/1.4 : [reliquats ESO et Keycloak](../../../docs/recettes/h16-eso-keycloak.md) ; seul le parcours SSO reste NOT_RUN.
