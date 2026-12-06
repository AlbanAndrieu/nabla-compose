# n8n — convergence PostgreSQL / Traefik / persistance (05/12/2026)

**CODED, runtime NOT_RUN.** Le précédent Compose déclarait les identifiants PostgreSQL sans `DB_TYPE` ni host, n'avait aucun volume `/home/node/.n8n`, et annonçait HTTPS au niveau Traefik malgré l'origin HTTP sur 5678. **Ne pas appliquer sans préflight** : le Big Bang accepte la coupure, mais pas la perte des workflows, des identifiants ou de la clé de chiffrement.

### Contrat de déploiement
- Le service utilise maintenant explicitement `DB_TYPE=postgresdb`, database `n8n`, host PostgreSQL partagé et certificat CA monté en lecture seule (`DB_POSTGRESDB_SSL_CA_FILE`). SSL activé, vérification des certificats obligatoire. Rôle et mot de passe n8n restent ceux des secrets existants, sans nouveau serveur DB.
- `N8N_ENCRYPTION_KEY` est obligatoire via le contexte d'interpolation/secret TrueNAS. Avant toute bascule, récupérer sa valeur **sans la journaliser**, et vérifier que les identifiants sont déchiffrables. Le montage ZFS `/mnt/cpool/n8n:/home/node/.n8n` est durable et doit conserver les fichiers utiles/config et correspondre à l'UID réel de l'image n8n.
- Traefik rejoint `intranet`, cible le service HTTP :5678, et conserve HTTPS côté client sur `websecure`. Ne pas élargir le bypass Cloudflare Access des webhooks ; tester le chemin public limité et un 403 sur les pages d'administration sans identité.
- Les variables Redis existantes **ne prouvent pas** le mode queue. Avant d'activer `EXECUTIONS_MODE=queue`, un worker n8n, les paramètres `QUEUE_BULL_REDIS_*` et les secrets synchronisés doivent être préparés ensemble. En mono-instance, garder le mode regular.
- Vérification requise : version réelle du n8n actif, base effective, export complet des workflows/credentials, empreinte du secret de chiffrement (sans valeur), restauration sur instance isolée et comparatif des endpoints /webhook. Si la source historique est SQLite, ne pas la perdre lors de la création de la DB PostgreSQL.
- Recette : migrations DB, exécutions actives, webhook HTTP 200 attendu et accès admin 403 sans Access, compteur `/metrics`, redémarrage/recovery de volume, facture de sauvegarde `postgresbackup` pour `n8n`. En cas de doute sur la persistance historique, **NO_GO n8n uniquement**.

Références : https://docs.n8n.io/hosting/configuration/environment-variables/database/ et https://docs.n8n.io/hosting/installation/docker/.
