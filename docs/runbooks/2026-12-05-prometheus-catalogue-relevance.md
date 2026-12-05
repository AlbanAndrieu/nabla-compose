# Catalogue-driven Prometheus relevance — 2026-12-05

Problem: Sentry was stopped by the owner but Prometheus kept scraping its targets
and firing its alerts (e.g. `sentry-kafka` rules), and Keycloak (stopped/planned)
kept producing a down target. The catalogue knew these services were not running;
Prometheus did not. The incoming operational profiles will change which services
run, so this must be driven from the catalogue, not edited by hand each time.

## Mechanism

`config/monitoring/prometheus-relevance.yml` lists the services whose **metrics**
(scrape jobs) and **alerts** (rule files) are catalogue-toggled. For each listed
service, `scripts/truenas/reconcile-prometheus-relevance.py` keeps:

- `apps/prometheus/rules/<name>.rules.yml` ↔ `<name>.rules.disabled.yml`
- `apps/prometheus/scrape/<name>.scrape.yml` ↔ `<name>.scrape.disabled.yml`

`prometheus.yml` loads `rules/*.rules.yml` and `scrape/*.scrape.yml`, so the
`.disabled` suffix removes a file from Prometheus. Always-on infrastructure
(prometheus, node-exporter, alertmanager, grafana, loki, mimir, tempo, alloy)
stays inline in `prometheus.yml` and is never toggled.

Relevance precedence per service:

1. explicit `monitored:` in the relevance file (intentional drift the deployment
   state does not capture, e.g. Sentry stopped but still declared running);
2. `config/truenas/custom-apps.yml` `state` (`stopped` → not monitored);
3. `catalog/services.json` `status` (`disabled` / `planned` → not monitored);
4. otherwise monitored.

## Operate

```bash
# offline: report drift, change nothing (also a pre-commit gate)
python scripts/truenas/reconcile-prometheus-relevance.py --check
# offline: rename files to match the catalogue
python scripts/truenas/reconcile-prometheus-relevance.py --apply
```

Commit the renamed files. The hourly TrueNAS cron reloads Prometheus after a
rules change (`reload-prometheus-rules.sh`, which runs `promtool check` first and
keeps the loaded config if the new one is invalid — fail-safe). To add a service,
list its rule/scrape basenames in the relevance file; move its scrape job out of
`prometheus.yml` into `apps/prometheus/scrape/<job>.scrape.yml` (a file with a
top-level `scrape_configs:` list) and run `--apply`.

## Applied 2026-12-05

- `sentry` → not monitored (owner override): `sentry-kafka.rules.disabled.yml`.
- `keycloak` → not monitored (custom-apps `state: stopped`): scrape job moved to
  `apps/prometheus/scrape/keycloak.scrape.disabled.yml`.

## Extension point — operational profiles

When profiles are enforced, a non-active profile's services should also count as
not monitored at runtime. Add per-profile membership and pass the active profile
to the reconciler on the host (the committed default reflects declared status;
the profile overlay is applied at runtime, not committed), or emit a
`nabla_service_relevant` series and inhibit via Alertmanager. Fail-closed: a
service of unknown relevance stays monitored.
