# Open WebUI — PostgreSQL partagé et pgvector (Big Bang 2026-12-05)

**CODED, runtime NOT_RUN.** Le propriétaire autorise la perte de l'ancien historique de chat/embeddings Open WebUI, pas la destruction d'autres datasets, secrets, clés LiteLLM ou documents.

- Image Open WebUI `v0.13.5` configurée avec `DATABASE_URL` obligatoire et `VECTOR_DB=pgvector` (sans Chroma/SQLite par défaut). Le serveur PostgreSQL est l'instance partagée TrueNAS, la base et l'identité `openwebui` sont dédiées. L'image du serveur doit **déjà** intégrer l'extension `vector` ; pas d'APT sur TrueNAS.
- Secret Vaultwarden `OPENWEBUI_DATABASE_URL` : matérialiser dans `/mnt/cpool/secrets/runtime/openwebui/.env.secrets` avec mode `0600`, puis fournir ce même nom à l'environnement d'interpolation Compose de TrueNAS. Attendu : URL PostgreSQL vers `172.17.0.24:5432/openwebui` (user `openwebui`) avec TLS `sslmode=verify-full` et CA `sslrootcert=/etc/nabla/pki/postgres-ca.crt`. **Ne jamais committer ou afficher l'URL réelle.**
- `sudo bash scripts/truenas/bootstrap-app-postgres.sh --check openwebui` : read-only, vérifie role/DB, connexion et extension. `--apply openwebui` : rôle/base puis `CREATE EXTENSION IF NOT EXISTS vector` dans cette base uniquement. Le package SQL ne doit pas être installé par ce script.
- Préserver `/mnt/cpool/openwebui/data` : uploads/cache et éventuels fichiers locaux peuvent rester utiles. Aucune suppression automatique des anciennes DB SQLite/Chroma. Le changement de backend initialise une nouvelle base : perte d'historique Open WebUI acceptée.
- Ajouter `openwebui` aux sauvegardes `postgresbackup` et au rôle `pgbackup` ; relancer `bootstrap-postgresbackup-role.sh --apply`, puis tester `pg_dump` et `pg_restore` sur instance de test.
- Recette après déploiement : tables Open WebUI créées, `SELECT extname FROM pg_extension WHERE extname='vector'`, import d'un document RAG, embedding LiteLLM, recherche sémantique, contrôle Cloudflare Access et refus d'API non autorisée. Sans recette : `NOT_VERIFIED`.

Documentation : https://docs.openwebui.com/reference/env-configuration/ et https://docs.openwebui.com/getting-started/advanced-topics/scaling/.
