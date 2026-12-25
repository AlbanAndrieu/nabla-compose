# Tâches — Secrets applicatifs, identité et TLS

## 1. Résidus H03/H09/H16/H02 résiduel

- [ ] 1.1 H03/H02 : inventorier autres Apps et consommation fichier→conteneur, permissions, refus sans identité ; rotation postgres_exporter uniquement sur décision opérateur et preuve de restauration.
  - [x] Retirer aux conteneurs les secrets qu'ils ne lisent pas, sans toucher aux fichiers du coffre : `pihole-dns-sync` (Cloudflare, clés de certificats), Relay et Snuba (clé Sentry, PostgreSQL), Sentry, front Plumber, `homarr-sync`, CrowdSec. **24/12, CODED/TESTED** sur les images épinglées ; `REDIS_PASSWORD` reste commun à Sentry.
  - [ ] Après redéploiement d'une App à la fois (`NOT_RUN`, attend SSH) : `docker exec pihole-dns-sync sh -c 'cat /etc/traefik/.env.secrets | wc -c'` affiche 0 et le DNS se synchronise ; `smoke-sentry-event.sh` passe ; les sondes Gatus restent vertes. Retour arrière : SHA précédent.
  - [ ] Donner à `pihole-dns-sync` un fichier propre avec le seul `PIHOLE_PASSWORD`, puis limiter son montage à `external-services.yml` et `routes.yml`.
- [ ] 1.2 H09 : recevoir verify-full des clients restants, CA/SAN et double confiance, rotation canari et restauration.
- [ ] 1.3 H16 après H10 : revoir ADR source ESO, chart/pin/RBAC/TLS, canari lecture/rotation/restauration ; aucun bw serve exposé ni nouveau coffre.
- [ ] 1.4 Recevoir OIDC/JWKS/issuer/audience et refus de scope étranger ; Entra/SPIRE/PKI pilote sous consentement, fédération et identité CI séparées ; événements Keycloak expurgés.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

### H09 — identité du serveur PostgreSQL vérifiée par les clients

- [x] 1.5 Défaut sûr choisi sans attendre le propriétaire : DefectDojo, Joplin, NetBox, Scanopy, Sentry et SonarQube exigent l'AC locale et le bon nom ; postgres-exporter exige l'AC. **24/12, CODED/TESTED** avec les images épinglées contre trois serveurs TLS 1.3 : le bon est accepté, une autre AC et un autre nom sont refusés.
- [ ] 1.6 **Avant tout redéploiement** (`NOT_RUN`, attend SSH) : `sudo bash scripts/truenas/enable-postgres-tls.sh --check` passe en entier. Sinon s'arrêter, car ces clients refuseraient de démarrer. Noter les SHA déployés pour le retour arrière.
- [ ] 1.7 Redéployer une App à la fois : postgres-exporter, Scanopy, NetBox, SonarQube, Joplin, DefectDojo, puis Sentry. Attendu pour chacune : App `RUNNING`, sonde Gatus verte, session `TLSv1.3` dans `pg_stat_ssl`. En cas d'échec TLS, revenir au SHA précédent ; aucune donnée n'est touchée.
- [ ] 1.8 Vérifier, sans afficher de valeur, que `SONAR_JDBC_URL` n'est pas redéfini dans l'environnement de l'App et que les DSN de DefectDojo et de Scanopy ne contiennent pas `sslmode` : ces réglages l'emporteraient sur Compose.
- [ ] 1.9 Clients dont le DSN est dans le coffre, à changer par le propriétaire lors d'une rotation : LiteLLM et Langfuse (Prisma), Home Assistant, et `sslmode=verify-full` pour postgres-exporter.

## 2. H16 — incident AADSTS50020

- [x] 2.1 Identifier en lecture seule le tenant de l'application, le tenant configuré et le compte propriétaire attendu ; documenter le résultat sans secret.
- [x] 2.2 Durcir le bootstrap : tenant explicite, contrôle tenant/client ID, absence de fallback organizations si Entra actif ; tests de refus avant mutation.
- [ ] 2.3 Configurer la sélection du compte Microsoft et le retour au choix du fournisseur après erreur ; coordonner le parcours FastAPI et le logout OIDC.
- [ ] 2.4 Tester compte erroné, changement de compte, connexion GitHub, refus des comptes non liés, logout et absence de fuite de secrets.
- [ ] 2.5 Recevoir le lien Entra propriétaire sur Talos après autorisation ; vérifier rollback et preuves au SHA exact. GitHub confirmé par le propriétaire le 19/12, recette de non-régression du futur correctif NOT_RUN.

Reprise 1.3/1.4 : [reliquats ESO et Keycloak](../../../docs/recettes/h16-eso-keycloak.md) ; seul le parcours SSO reste NOT_RUN.

## 3. H16 — Détection Keycloak (25/12)

- [x] 3.1 Déclarer le proxy de confiance TrueNAS, limiter les sources NodePort,
  activer explicitement les événements et borner leur rétention à sept jours.
- [x] 3.2 Préparer détection passive Suricata, règles/décodeur Wazuh, et
  réutiliser Loki pour corrélation ; action admin et lockout restent TENTATIVE.
- [ ] 3.3 NOT_RUN : vérifier IP source réelle, écrasement des headers proxy,
  OIDC/port-forward, Gatus et scrape Prometheus ; vérifier `suricata -T`,
  collecteur Wazuh authentifié et `wazuh-logtest` positif/négatif, non-duplication,
  rollback et absence de blocage automatique. Voir
  [contrat Wazuh](../../../apps/wazuh/config/keycloak/README.md).
