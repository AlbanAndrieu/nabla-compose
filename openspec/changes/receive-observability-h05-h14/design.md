# Conception — Fiabilité des observations et des alertes

## Contexte et décision

H05 qualité du relais partiellement reçue ; arrêt Langfuse/ClickHouse documenté, pression IO et réception des alertes restent à mesurer. H14 métriques par App et OTLP non reçus.

Préserver Gatus/Prometheus/Alloy/Grafana/Apprise existants ; FastAPI projette, aucune sonde Cloud→LAN. H05 préflight reste prioritaire.

### Entrées d'Alloy (23/12/2026)

Décision prise sans attendre le propriétaire, car elle réduit l'exposition et s'annule par une variable :

- **Interface d'Alloy** : seules les sondes et les métriques sont servies au LAN, par `observability-gateway`. Aucun usage de l'interface depuis le LAN n'est déclaré ; l'ouvrir ponctuellement par `docker exec` ou un tunnel SSH.
- **OTLP** : publié sur la boucle locale de TrueNAS. Aucun émetteur n'est déclaré dans nabla-compose, fastapi-sample, nabla-site-alban ou ansible-workstation. Un émetteur non déclaré perdrait ses envois : la recette 2.1 le cherche avant le redéploiement.
- **Écarté** : un filtrage par adresse source, qui n'identifie pas l'émetteur et dépend de la traduction d'adresses de Docker.
- **Reste au propriétaire** : un secret pour authentifier les envois vers Loki et Mimir. Ils restent falsifiables depuis le LAN, comme le syslog UDP 1514.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.

## Relais WAN inverse (26/12/2026)

Le consommateur TrueNAS est livré désactivé explicitement (`CLOUD_EXTERNAL_STATUS_RELAY_CONSUMER_ENABLED=false`). Le producteur Cloud reste désactivé par défaut. La PR [FastAPI #666](https://github.com/AlbanAndrieu/fastapi-sample/pull/666) réutilise le POST sortant existant : après succès, un seul GET borné vers l'origine Cloud canonique, sans redirection ni route entrante TrueNAS. La preuve WAN n'écrase jamais le statut LAN et n'est projetée qu'en OWNER.

Les deux secrets `CLOUD_EXTERNAL_RELAY_READ_TOKEN` et `CLOUD_EXTERNAL_RELAY_SIGNING_KEY` sont distincts l'un de l'autre et de la clé du relais aller ; ils restent dans le fichier privé `/mnt/cpool/secrets/runtime/fastapisample/.env.secrets` matérialisé depuis Vaultwarden, et dans les secrets Cloud correspondants. Aucune valeur dans Git.

Le watermark signé est stocké sans TTL et mis à jour atomiquement avec CAS. Le consommateur requiert Redis AOF avec `appendfsync always` ; RDB seul est insuffisant contre le rejeu après crash. Ne pas modifier le Redis partagé implicitement : évaluer la durabilité et le coût I/O avant activation. La rotation de clé exige une migration contrôlée préservant le watermark. Retour arrière : conserver/remettre le flag à false, sans effacer le watermark. Réception WAN/OWNER et redémarrage Redis : NOT_RUN ; aucune configuration active n'a changé.

## Tempo 3 — stockage et évolution distribuée (01/01/2027)

Décision opérateur : les traces sont jetables, sans sauvegarde du WAL ou des
blocs. Conserver configuration et pins d'images dans Git ; revenir à Tempo 2
sur un dataset vide distinct si nécessaire, sans écrasement des données 3.x.
Le monolithe reste actif en configuration, sans Kafka. Le mode microservices
est une évolution à étudier sur Talos avec le Kafka KRaft partagé existant et
Garage S3, sans duplication de broker ni dépendance active prématurée. Exiger
un topic et un bucket distincts, une rétention bornée, une qualification
charge/lag/Sentry, un accès inter-réseaux protégé et le rejeu OTLP après
redémarrage. Un broker unique ne constitue pas de la haute disponibilité.
Voir [runbook](../../../apps/grafana/README.md#migration-majeure-tempo-210--31-h05h14).
