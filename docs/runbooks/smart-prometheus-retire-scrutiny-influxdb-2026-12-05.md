# Remplacer Scrutiny/InfluxDB par SMART → node_exporter → Prometheus/Mimir

**Décision opérateur (05/12)** : l'historique SMART Scrutiny peut être abandonné. Selon la documentation du projet, **Scrutiny v0.10.0 utilise obligatoirement InfluxDB** ; il n'existe pas de backend PostgreSQL pris en charge. La convergence retenue est d'exposer les relevés SMART au **node_exporter déjà déployé**, via le collecteur natif `textfile`. Aucun nouveau container, base, exporter tiers, privilège de conteneur ou accès Docker n'est nécessaire.

## CODED vs opération (NOT_RUN)

- `scripts/truenas/export-smartctl-textfile.py --check` ne sonde pas l'hôte et ne modifie rien ; `--once` est une exécution root volontaire **sur TrueNAS** qui appelle son `smartctl` installé, produit un fichier texte Prometheus atomique dans l'actuel dataset `/mnt/cpool/prometheus/textfile/smartctl.prom`, filtre les chemins `/dev`, et n'expose aucun numéro de série ni secret dans les labels.
- `apps/prometheus/compose.yml` monte ce dossier en lecture seule et active le `--collector.textfile.directory` sur `node-exporter`. Prometheus scrape déjà `truenas_node`, puis transmet à Mimir/Grafana. Les règles alertent sur métriques périmées, erreurs de lecture et SMART failure. Elles ne déclenchent pas d'alerte d'absence tant que la recette d'activation n'est pas faite.
- Après recette, créer **via script versionné de réconciliation TrueNAS** un cron root toutes les 5 minutes : `python3 /mnt/cpool/compose/nabla-compose/scripts/truenas/export-smartctl-textfile.py --once`, avec sortie et retour d'erreur surveillés. `--check` n'inscrit pas de cron et ne fait aucun I/O disque.
- Recette : SMART sur les quatre disques TrueNAS actuellement répertoriés, et adaptateurs `-d` réels ; fichier mode `0644`, `node_exporter` répond sur `:9100/metrics`, règles PromQL, Grafana, alertes et pertes d'échantillons/cron. **Ne pas confondre absence de SMART JSON et disque sain.**
- Ensuite seulement arrêter l'App `scrutiny` et les collecteurs TrueNAS/Workstation, puis **si aucun autre consommateur** `influxdb` n'est actif, arrêter l'App `influxdb`. Ne pas supprimer automatiquement les datasets `/mnt/cpool/scrutiny` ou `/mnt/cpool/influxdb`; destruction des anciens historiques à faire séparément et explicitement après contrôle d'absence de consommateurs.
- Pour Workstation, son `node_exporter` est déjà scrappé ; préparer un textfile cron sur la Workstation ou garder l'ancien collector jusqu'à parité. Ne pas donner au conteneur node_exporter les capacités `SYS_RAWIO` ou l'accès brut à `/dev`.
- Conséquence catalogue : marquer Scrutiny/InfluxDB `retired` ou `disabled` seulement après constat du runtime et de la disparition des dépendances ; FastAPI Sample doit refléter l'état réel et non déclarer DOWN un composant volontairement arrêté.

Références : https://github.com/AnalogJ/scrutiny/blob/master/docs/INSTALL_MANUAL.md et https://prometheus.io/docs/instrumenting/exporters/.
