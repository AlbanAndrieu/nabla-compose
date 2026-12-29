# H05 — exporteur `opensearch-security` (:9115)

## Item

H05 P0 ; OpenSpec `receive-observability-h05-h14` 1.1. Dernière cible
Prometheus `up==0` le 23/12 : `172.17.0.24:9115`, `connection refused`.

## Cause probable

#722 (22/12) remet `opensearch-security` et son exporteur dans le démarrage par
défaut, en retirant leur profil Compose. Une App déjà en marche ne prend ce
changement qu'à son redéploiement. À confirmer par le diagnostic : sans SSH,
l'état des conteneurs n'a pas été lu.

`:9200` sur le LAN est l'OpenSearch d'OpenRAG, pas `opensearch-security`, publié
seulement sur `127.0.0.1:9201` de TrueNAS.

## Préconditions

[Préalables communs](README.md#avant-toute-recette) ; checkout TrueNAS contenant
`bfc76c5e1` ; environ 2 Gio de RAM libre (`mem_limit: 2g`). Le redéploiement
d'`opensearch` coupe OpenRAG pendant son redémarrage.

## Commandes

Diagnostic, sur TrueNAS, en lecture seule :

```sh
git merge-base --is-ancestor bfc76c5e1 HEAD && echo checkout-ok
free -g | sed -n 2p
sudo -n docker network inspect nabla-security --format '{{.Name}}'
sudo -n docker ps -a --filter name=opensearch --format '{{.Names}} {{.Status}}'
```

Redéploiement, le fournisseur d'abord, seulement si un conteneur manque :

```sh
sudo -n midclt call -j app.redeploy opensearch
curl -fsS http://127.0.0.1:9201/_cluster/health      # attendre green ou yellow
sudo -n midclt call -j app.redeploy opensearch-exporter
```

Ne pas utiliser `truenas-impacted-apps-apply` avec une révision ancienne : il
redéploierait toutes les Apps modifiées depuis.

Vérification, depuis le LAN :

```sh
curl -s -o /dev/null -w '%{http_code}\n' http://172.17.0.24:9115/metrics      # 200
curl -s http://172.17.0.24:9090/api/v1/query --data-urlencode 'query=up == 0' | jq '.data.result | length'      # 0
```

## Critères d'acceptation

`:9114` et `:9115` à `up==1` pendant 15 min, OpenRAG de nouveau sain, aucune
autre App redéployée.

## Retour arrière

`sudo -n docker stop opensearch-security-exporter opensearch-security` : Graylog
étant `disabled`, seul le pilote Wazuh peut encore consommer cette instance.
Journaux : `sudo -n docker logs --tail 50 <conteneur>`.

## Reçu

23/12 : NOT_RUN, pas d'accès SSH. Observé depuis le LAN : `:9115` refusé, `:9114` up.

28/12, 21:46 : `opensearch` puis `opensearch-exporter` redéployés. `opensearch-security` et son
exporteur n'avaient jamais été créés depuis #722. Relevé : `:9114` et `:9115` répondent, quatre
sondes Gatus OpenSearch au vert, App `RUNNING`. Environ 1,7 Gio de RAM libre après le démarrage.

29/12, 00:50 : `:9114` et `:9115` à `up==1`, `:9115` sans interruption sur 3 h ; cluster de sécurité
`green` ; `openrag-backend`, `openrag-frontend`, `langflow` et `docling` `healthy`. Les Apps
redéployées le 28/12 n'ont pas été comparées à une liste de référence.
