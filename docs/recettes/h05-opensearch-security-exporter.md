# H05 — exporteur `opensearch-security` (:9115)

## Item

H05 P0, dernière cible Prometheus `up==0`. Le 23/12 à 21 h (Prometheus LAN,
lecture seule), `opensearch-security` :9115 répond `connection refused`.
`opensearch` :9114 est `up` (6 254 séries), et `opensearch-security` :9200
accepte les connexions TCP.

## Cause

L'exporteur `opensearch-security-exporter` arrive avec #716 et #722 (22/12),
mais l'App `opensearch-exporter` n'a pas été redéployée depuis. Le cron horaire
affiche le plan de redéploiement sans jamais l'appliquer. Le code est complet,
il manque le runtime.

## Préconditions

Workstation connectée avec la connexion maître `ssht` ouverte. L'apply relève
de la skill `truenas-ops` : en mode sprint, l'agent l'exécute ; hors sprint, il
faut l'accord du propriétaire.

## Commandes

```sh
just truenas-impacted-apps-plan 032ed2b5f    # lecture seule : opensearch-exporter attendu
just truenas-impacted-apps-apply 032ed2b5f   # redéploie le fournisseur, puis les dépendants en échec
curl -s -o /dev/null -w '%{http_code}\n' http://172.17.0.24:9115/metrics   # 200 attendu
```

Ensuite, dans Prometheus : `up{job="opensearch-security"} == 1` et `count(up == 0) == 0`.

## Critère

`ACCEPTED` quand les deux requêtes ci-dessus tiennent pendant 15 min. Si
l'exporteur ne démarre pas, joindre `sudo -n docker logs opensearch-security-exporter`
(réseau externe `nabla-security` attendu).
