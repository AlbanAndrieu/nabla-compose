# Tâches — Réception WAN et capteurs publics existants

## 1. Résidus H04 résidu WAN (hors lab privé)

- [ ] 1.1 Vérifier sous périmètre autorisé les résidus Cloudflare/Traefik/WAF, contrôle négatif DNS/tunnels/Access et preuve d'absence d'exposition privée ; décision de droits WAF opérateur.
- [ ] 1.2 Conserver Project Honey Pot et CrowdSec indépendants ; réception publique passive et rollback sans contre-exploitation ; DECEPTION privé reste dans ses changements.
- [x] 1.3 Retirer le socket Docker de Traefik et de `dnsupdater`, qui le lisent désormais par le proxy en lecture seule, et refuser en CI toute nouvelle App qui le monte. **24/12, CODED/TESTED** avec les images épinglées : routes découvertes, conservées pendant une panne du proxy, mises à jour à son retour ; écritures refusées (403).
- [ ] 1.4 Redéployer Traefik (`NOT_RUN`, attend SSH). **Avant** : `sudo bash scripts/truenas/deploy-docker-socket-proxy.sh --check` montre le réseau `docker-proxy` présent et l'App en marche, sinon Traefik ne démarre pas ou reste sans route. **Après** : `traefik` et `dnsupdater` sont sur `docker-proxy`, `docker inspect` ne montre plus `docker.sock` dans leurs montages, une route `*.int` et une route publique répondent, et les enregistrements Cloudflare gérés par OpenTofu n'ont pas changé. Retour arrière : SHA précédent.
- [ ] 1.5 Portracker, dernière App à monter le socket : l'essayer avec `DOCKER_HOST` sur TrueNAS (son collecteur TrueNAS n'est pas vérifiable hors ligne) et revoir ses capacités.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.

## 3. `no-new-privileges`

- [x] 3.1 Activer l'option sur les 62 services dont l'image épinglée n'a ni binaire setuid ni capacité de fichier, ou démarre à l'identique avec elle, et refuser en CI tout nouveau service sans elle. **24/12, CODED/TESTED**. Un second lot du même jour porte le total à 99 services, comparés avec et sans l'option. Sentry, DefectDojo et NetBox n'ont pas démarré entièrement, faute de base : les surveiller de près au redéploiement.
- [ ] 3.2 Redéployer une App à la fois (`NOT_RUN`, attend SSH), en commençant par un exportateur et en finissant par Redis, MongoDB, ClickHouse, Kafka puis Vaultwarden. Attendu : `docker inspect -f '{{.HostConfig.SecurityOpt}}' <conteneur>` montre l'option et la sonde Gatus reste verte. Vérifier aussi une collecte SMART de Scrutiny. Retour arrière : SHA précédent.
- [ ] 3.3 Traiter les 9 services restants de `tests/test_no_new_privileges_contract.py`, chacun avec sa raison en commentaire : essai réel sur TrueNAS pour Pi-hole, Squid, Suricata, Portracker, Graylog et le tableau de bord Wazuh ; décision d'usage pour code-server et Obsidian, dont l'image fournit `sudo`.

## 2. Ports publiés sur la seule adresse LAN

- [x] 2.1 Lier à `172.17.0.24` les ports publiés sur toutes les adresses de TrueNAS (IPv6 comprise) quand rien ne les utilise en boucle locale, retirer le port 9600 d'OpenSearch, sans consommateur, et refuser en CI tout nouveau port non lié. **24/12, CODED/TESTED**, sans attendre le propriétaire : c'est la convention déjà suivie par la plupart des Apps.
- [ ] 2.2 **Avant** de redéployer (`NOT_RUN`, attend SSH) : `ss -tnp state established` sur TrueNAS ne montre aucun client de ces ports en boucle locale ou en IPv6. S'il y en a un, le pointer d'abord vers `172.17.0.24`.
- [ ] 2.3 Redéployer une App à la fois. Attendu : `ss -tlnp` ne montre plus `0.0.0.0` ni `[::]` pour ses ports, et sa sonde Gatus reste verte. Retour arrière : SHA précédent.
- [x] 2.4 Lier aussi les ports de Gatus, Grafana (UI, Loki, Mimir, Tempo, Alloy), Langflow, n8n, OpenRAG, Open WebUI et Prometheus, et passer les scripts qui les lisaient en boucle locale à l'adresse LAN, valable avant comme après le redéploiement. **24/12, CODED/TESTED**. La recette 2.2 et 2.3 s'applique aussi à ces Apps ; après Prometheus, lancer `scripts/truenas/reload-prometheus-rules.sh check`.
- [x] 2.5 Lier FastAPI (8091), OpenSearch (9200) et Vaultwarden (30032) au LAN et à `127.0.0.1` : leurs scripts locaux, dont celui qui porte le mot de passe admin d'OpenSearch, gardent la boucle locale. LiteLLM (4000) reçoit la même écoute `127.0.0.1`, que supposent `--native-truenas` et le tunnel SSH documenté. **24/12, CODED/TESTED.**
- [ ] 2.6 Redéployer ces quatre Apps en dernier, Vaultwarden à la fin (`NOT_RUN`, attend SSH), après le contrôle 2.2. Attendu : `ss -tlnp` montre `172.17.0.24` et `127.0.0.1` pour chaque port, aucune écoute `0.0.0.0` ni `[::]` ; `configure-bitwarden-cli-local.sh --check` et `provision-opensearch-metrics-user.py --check` passent ; une connexion Vaultwarden par son adresse HTTPS réussit.
