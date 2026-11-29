# Speedtest Tracker — état WAN, seuils et migration Apprise

**État initial constaté le 29/11/2026, 13:05 (Europe/Paris)** :
Speedtest Tracker `RUNNING` dans TrueNAS, OpenSpeedTest `STOPPED`.
Speedtest Tracker affiche une dernière exécution à 13:01 : **100,69 Mb/s descendant,
39,01 Mb/s montant, ping 2,24 ms, 0 % perte** et la suivante à 14:06.
Ces observations ponctuelles **ne mesurent pas** la performance habituelle sur sept jours.
La route Cloudflare publique des deux outils répond HTTP 502 de l'extérieur ;
aucun 502 ne constitue une preuve que leur application TrueNAS est arrêtée.

## Choix et cadence

**Conserver Speedtest Tracker** pour la mesure planifiée, l'historique, les seuils,
l'API REST et Prometheus. **OpenSpeedTest** est seulement un serveur HTML5
de mesure manuelle client ↔ serveur, facultatif et sans historique planifié comparable ;
le classer `retired` et lui retirer la planification `night`, avec démarrage manuel uniquement, sans supprimer les données.

L'app `speedtest-tracker` est `catalog_native` ; l'entité Backstage `speedtest`
conserve `runtime.appId: speedtest-tracker`. Son étiquette
`albandrieu.com/operational-schedule: night` est opérée par
`scripts/truenas/reconcile-night-window-cron.py` :
début 01:00 lundi–samedi, fin 07:00 tous les jours ; pas de démarrage dimanche à 01:00.
Le cron interne du tracker reste actif **tant que l'application est démarrée** :
une exécution à 13:01 après démarrage manuel n'implique pas que la fenêtre TrueNAS
ait été modifiée. Ne pas confondre `SPEEDTEST_SCHEDULE` avec le cron TrueNAS.
Lancer le tracker régulièrement de préférence à une heure de faible activité, sans
multiplier les tests de débit à pleine charge inutilement.

## Diagnostic 502, en lecture seule

```bash
# Exécuter uniquement depuis la workstation sur le réseau autorisé :
curl -skS -o /dev/null -w 'Tracker LAN HTTP %{http_code}\n' --max-time 8 \
  https://172.17.0.24:30221/
curl -skS -o /dev/null -w 'OpenSpeedTest LAN HTTP %{http_code}\n' --max-time 8 \
  https://172.17.0.24:30117/
curl -sS -o /dev/null -w 'Tracker public HTTP %{http_code}\n' --max-time 8 \
  https://speedtest.albandrieu.com/
curl -sS -o /dev/null -w 'OpenSpeedTest public HTTP %{http_code}\n' --max-time 8 \
  https://open-speed-test.albandrieu.com/

# TrueNAS : vérifier runtime, état, liaisons et arrêt nocturne :
sudo midclt call app.query | jq -r '.[] | select(.name == "speedtest-tracker" or .name == "open-speed-test") | [.name,.state] | @tsv'
python3 scripts/truenas/reconcile-night-window-cron.py --check
```

Le catalogue marque ces deux routes `visibility: lan`. L'ancienne
`tunnelUrl` du catalogue v1 **n'est pas la preuve** d'une publication Cloudflare :
le tunnel IaC ne leur définit pas de route explicite publique. Si LAN fonctionne
mais public donne 502, examiner l'ingress et Access depuis un point autorisé sans
exposer de panneau admin par défaut. Ne pas supprimer Access pour masquer la panne.
Netboot.xyz est `planned` et absent de l'audit Apps du 13/11 ; ce n'est pas
un service `DOWN` ni un App à démarrer sans installation.

## Configurer les seuils

Ouvrir **Admin → Thresholds** sur
`https://172.17.0.24:30221/admin/thresholds` :

1. Activer les seuils globaux et sauvegarder.
2. Choisir les seuils absolus minimaux **download** et **upload** en Mb/s,
   et le maximum **ping** en ms ; l'UI n'évalue pas le jitter comme substitut
   au ping. Premier jeu **provisoire seulement si le résultat du 29/11 est
   représentatif** : download **70 Mb/s**, upload **25 Mb/s**, ping **15 ms**.
   Si le débit contractuel ou les résultats ordinaires sont beaucoup plus élevés,
   les ajuster après examen de 7 jours de résultats (p. ex. 75 % de la médiane
   hors incidents, ping à partir du p95 des périodes saines).
3. Sauvegarder, puis vérifier une exécution planifiée ultérieure et la colonne
   Healthy des résultats. Aucune conclusion à partir d'une unique mesure.
4. Activer uniquement **On threshold failures for scheduled speedtests** pour
   éviter des notifications toutes les heures. Si la répétition des alertes
   pose problème, traiter déduplication et suppression dans le système de
   notification, sans allonger l'intervalle de collecte à l'aveugle.

Les variables `THRESHOLD_*` initialisent les seuils **uniquement lors de la
première installation** ; pour une instance existante, la page UI est prioritaire.

## Migrer Slack → Apprise sans fuite de secrets

**Urgence :** l'ancien webhook Slack communiqué dans la conversation doit
être **révoqué immédiatement dans Slack**, puis régénéré. Ne jamais le
rejouer, l'insérer dans un fichier, une PR, un exemple, un journal ou un test.

Speedtest Tracker **n'héberge pas** Apprise. La rubrique
`Admin → Notification → Apprise` exige une **instance Apprise API**
installée séparément et accessible par le conteneur Speedtest Tracker.
La branche de cette PR déclare désormais `apps/apprise/compose.yml` et une
Custom App TrueNAS **`state: stopped`**, non installée et non démarrée.
Ne pas considérer son endpoint comme actif avant réception sur TrueNAS.

1. Revoir la Custom App **Apprise API**, image `caronc/apprise:1.5.4`
   (`digest` à figer après validation sur TrueNAS). Le serveur est volontairement
   **stateless**, ne stocke pas les webhooks Slack, et sa publication ne se fait
   que sur `172.17.0.24:38080` (pas de Tunnel Cloudflare). Le port ne doit être
   autorisé qu'au conteneur Speedtest Tracker, avec règle réseau vérifiée.
   Garder le manifest `state: stopped` tant que cette ACL n'est pas appliquée.
   Aucun service de notifications ouvert sans authentification ou restriction
   réseau forte ne doit être exposé au WAN.
2. Dans le champ **Apprise Server URL**, saisir l'URL de l'endpoint **/notify** :
   `http://apprise:8000/notify` *uniquement si les deux conteneurs partagent un
   réseau et DNS Docker* ; autrement
   `http://172.17.0.24:38080/notify` **seulement après** installation de
   l'App TrueNAS et validation de la route privée. Le port est déclaré dans
   le Compose, mais **non déployé** ; tester la résolution,
   la connectivité et l'authentification avant de saisir la valeur.
3. Dans **Notification Channels**, entrer le **nouveau** canal Slack avec la
   syntaxe Apprise `slack://tokenA/tokenB/tokenC`, correspondant à un webhook
   nouvellement émis et conservé dans le coffre de secrets ; ne pas recopier
   le webhook historique. Éviter les logs de paramètres contenant le canal.
4. Activer `Apprise`, le déclencheur d'échec de seuil et **Test Apprise**.
   Vérifier dans Slack une seule notification de test et dans Apprise le code
   d'envoi (sans afficher les secrets).
5. Désactiver l'ancien canal **Slack (deprecated)** dès confirmation et
   supprimer son secret ; vérifier au prochain test planifié réel qu'une
   seule notification arrive. L'échéance annoncée **fin janvier 2026**
   est déjà dépassée au 29/11/2026, même si l'avertissement UI subsiste.

Documentation :
- https://docs.speedtest-tracker.dev/settings/notifications/apprise
- https://docs.speedtest-tracker.dev/api/responses/results
- https://docs.speedtest-tracker.dev/settings/data-platforms/prometheus
- https://github.com/caronc/apprise-api
- https://github.com/caronc/apprise/wiki/Notify_slack

## API et surveillance futures

`GET /api/v1/results` et `GET /api/v1/results/latest` exigent un
jeton **`results:read`** et l'en-tête `Accept: application/json`.
La sortie publique ne doit jamais inclure les données IP internes ni les jetons.
L'export Prometheus documenté est `/prometheus` avec allowlist IP ;
l'activer pour la stack Prometheus/Grafana uniquement après contrôle du niveau
de risque. **Pas de serveur MCP natif Speedtest Tracker vérifié** ; une
passerelle MCP lecture seule pourrait utiliser cette API ultérieurement, avec
tokens à privilège minimal. Le MCP des **pages de documentation GitBook**
n'est pas un MCP de l'application installée.

## Retrait OpenSpeedTest (sur demande)

Les endpoints HTTP `http://172.17.0.24:30116/` et HTTPS
`https://172.17.0.24:30117/` appartiennent à **OpenSpeedTest**.
Le catalogue Backstage le marque `retired` et supprime
`operational-schedule: night` : la prochaine réconciliation ne doit donc
plus ajouter `open-speed-test` à la liste de démarrage nocturne.
L'App TrueNAS peut rester installée et arrêtée, puis être démarrée
manuellement pour mesurer le débit LAN depuis un navigateur.
La modification du catalogue ne stoppe pas une App déjà en cours,
ne change pas la politique de redémarrage du conteneur et ne modifie
pas les routes Cloudflare Tunnel. Vérifier ces points sur TrueNAS.

```bash
python3 scripts/truenas/reconcile-night-window-cron.py --check | grep '^APPS:'
sudo midclt call app.query | jq -r '.[] | select(.name == "open-speed-test" or .name == "speedtest-tracker") | [.name,.state,.version] | @tsv'
```

## Inventaire de mises à jour TrueNAS (lecture seule)

Exécuter sur **TrueNAS** après déploiement de cette PR :

```bash
cd /mnt/cpool/compose/nabla-compose
python3 scripts/truenas/audit-app-upgrades.py --json \
  > /tmp/nabla-truenas-upgrades.json
jq '.summary' /tmp/nabla-truenas-upgrades.json
jq -r '.apps[] | select(.upgrade_available == true or .image_updates_available == true) | [.name,.human_version,.latest_version,.upgrade_available,.image_updates_available,.operational_state] | @tsv' /tmp/nabla-truenas-upgrades.json
python3 -m unittest tests/test_audit_app_upgrades.py -v
```

L'API `app.query` indique si une version de catalogue ou une image peut être
mise à jour. Le champ `compatibility: not_assessed` signifie explicitement
que la compatibilité n'est **pas validée** : lire les release notes et les
changements de schéma/stockage par service, vérifier la version de TrueNAS,
prendre un snapshot/backup et tester un canari avant toute mise à jour.
Les Custom Apps/Compose et les images Docker doivent aussi être rapprochées
des PR Renovate ; ce rapport ne prétend pas contrôler leurs registres.
Ne jamais mettre à jour automatiquement les applications `retired`.

## Apprise API dans nabla-compose — réception de la Custom App

- Source : `apps/apprise/compose.yml` (image explicite `1.5.4`, `/notify`, 1 worker,
  sans configuration persistante, rootless, lecture seule et `cap_drop: ALL`).
- TrueNAS : `config/truenas/custom-apps.yml`, entrée `apprise` **stopped**.
  Aucun démarrage ni création d'application n'est impliqué par le commit Git.
- Backstage : `component:default/apprise` **planned** jusqu'à réception.
- API non protégée par mot de passe dans cette configuration de compatibilité :
  **ne pas démarrer tant qu'une ACL limite strictement le port 38080 au client
  Speedtest Tracker** ; ne pas créer de route publique/Tunnel.
- Test après autorisation et démarrage manuel dans TrueNAS :

```bash
# Sur TrueNAS, vérifier en lecture seule :
midclt call app.query | jq -r '.[] | select(.name == "apprise" or .id == "apprise") | [.name // .id,.state] | @tsv'
# Depuis un client effectivement autorisé (pas depuis Internet) :
curl --max-time 5 -fsS http://172.17.0.24:38080/status
# Un curl GET /notify ne constitue PAS un test d'envoi Slack.
```

La case **Apprise Server URL** de Speedtest Tracker reçoit alors
`http://172.17.0.24:38080/notify` (et non `http://apprise:8000/notify` sauf
réseau Docker commun vérifié). Apprise API doit être opérationnel avant
**Test Apprise**, puis vérifier un message Slack, sans exposer l'URL de canal.

**Canal Slack** : pour un *incoming webhook*, le format complet est
`slack://tokenA/tokenB/tokenC`. Le format `slack://tokenA` seul ne fonctionne
que si le token est un **OAuth token Slack valide**, et pas le seul premier segment
d'un webhook. Le webhook précédemment communiqué doit être révoqué et remplacé.

Documentation upstream :
https://github.com/caronc/apprise-api
https://github.com/caronc/apprise/wiki/Notify_slack

## FastAPI Sample — alertes Slack via Apprise

Au 29 novembre, l'opérateur indique qu'Apprise tourne sur TrueNAS. L'état
runtime **n'est pas vérifiable** depuis le runner GitHub ni depuis ChatGPT ;
utiliser les contrôles ci-dessous plutôt que de déduire une livraison Slack
de l'état `RUNNING`.

La nouvelle configuration utilise une séparation stricte :
- `/mnt/cpool/secrets/runtime/apprise/.env.secrets` contient
  `APPRISE_STATELESS_URLS=slack://tokenA/tokenB/tokenC` (les valeurs ici sont
  des placeholders, jamais de webhook réel dans Git). Le `env_file` est
  optionnel pour la compatibilité avec une instance déjà démarrée.
- `apps/sample/compose.yml` fournit seulement
  `FASTAPI_APPRISE_NOTIFY_URL=http://apprise:8000/notify`, sur le même réseau
  Docker privé `intranet` ; aucune destination Slack n'est transmise par FastAPI.
- `/mnt/cpool/secrets/runtime/fastapisample/.env.secrets` doit activer
  `FASTAPI_APPRISE_NOTIFY_ENABLED=true` et définir
  `FASTAPI_APPRISE_ALERT_SERVICE_IDS=redis,gatus,fastapi-sample` selon les
  services réellement prioritaires.
- Le stockage de transition Redis s'interdit tout envoi si l'état est
  inconnu/périmé ou si Redis est indisponible.
- Le cron `scripts/truenas/reconcile-fastapi-apprise-alert-cron.py` est
  opt-in : `--check` sans effet, `--apply` sur TrueNAS après vérification.

Contrôler la présence d'une destination **sans jamais imprimer le secret** :

```bash
docker exec apprise sh -c 'test -n "${APPRISE_STATELESS_URLS:-}" && echo CONFIGURED || echo MISSING'
docker exec fastapi-sample python -m nabla.api.apprise_notifications --check
# Envoi volontaire d'un message unique pour réception Slack :
docker exec fastapi-sample python -m nabla.api.apprise_notifications --send-test
```

Ne pas exposer `:38080` à Internet ; appliquer une ACL réseau restrictive,
l'API stateless permet sinon des notifications non authentifiées si
l'application n'est pas protégée. La réception dans Slack doit être contrôlée
indépendamment du code HTTP retourné par Apprise.

Code et tests : https://github.com/AlbanAndrieu/fastapi-sample/pull/471
