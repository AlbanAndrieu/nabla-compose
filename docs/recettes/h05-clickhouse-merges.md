# H05 — fusions ClickHouse en boucle (`langfuse.events_full`)

## Item

H05 P0 ; OpenSpec `receive-observability-h05-h14` 1.2 (I/O de `cpool`).

## Cause

La table porte des index texte et des lignes d'environ 20 Kio. Fusionner ses
grosses parts demande environ 1,7 Gio, alors que le serveur s'arrête à 2,02 Gio
(90 % de `mem_limit: 2304m`). La fusion échoue (code 241) et repart aussitôt.
Relevé du 29/12 dans `system.part_log` :

- 417 274 échecs depuis le 3/12, 381 Tio relus, surtout depuis le cache ;
- fusions réussies : au plus 1,00 Gio de mémoire jusqu'à 128 Mo écrits, 1,59 Gio au-delà.

Le 29/12, le pool ne lisait que 0,4 à 9 Mo/s pour 167 Mo/s lus par ClickHouse : le
lien avec la saturation de `cpool` n'est pas prouvé. Relever `/proc/pressure/io` avant et après.

Correctif : `max_bytes_to_merge_at_max_space_in_pool` à 128 Mio dans
`apps/clickhouse/config/sentry-mergetree.xml`. Il vaut pour toutes les tables du
serveur : elles gardent davantage de petites parts. À revoir avant de réactiver Sentry.

## Préconditions

[Préalables communs](README.md#avant-toute-recette) ; PR fusionnée et checkout
TrueNAS à jour. Langfuse est indisponible pendant le redémarrage.

## Commandes

Le fichier est monté en lecture seule ; un redémarrage du conteneur suffit.
Illisible par les autres utilisateurs, il empêche ClickHouse de démarrer : attendre `644`.

```sh
stat -c %a /mnt/cpool/compose/nabla-compose/apps/clickhouse/config/sentry-mergetree.xml
sudo -n docker restart ix-clickhouse-clickhouse-1
```

Vérification, en lecture seule, 15 min après :

```sh
sudo -n docker exec -i ix-clickhouse-clickhouse-1 clickhouse-client --multiquery <<'SQL'
SELECT value FROM system.merge_tree_settings WHERE name = 'max_bytes_to_merge_at_max_space_in_pool';
SELECT error, count() FROM system.part_log
WHERE event_type = 'MergeParts' AND event_time > now() - INTERVAL 10 MINUTE GROUP BY error;
SELECT partition_id, count() FROM system.parts WHERE active AND table = 'events_full' GROUP BY partition_id;
SQL
```

## Critères d'acceptation

Valeur `134217728`, aucune erreur 241, Langfuse `healthy`, moins de 100 parts
actives par partition après 24 h.

## Retour arrière

Annuler le commit, mettre le checkout à jour, redémarrer le conteneur. Aucune
donnée n'est modifiée.

## Reçu

29/12 : NOT_RUN. Valeur lue par ClickHouse 26.8.68 sur la workstation, hors données réelles.
