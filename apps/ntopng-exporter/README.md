# ntopng Exporter

Exporte les métriques de ntopng (hôtes du LAN, débit de `br0`, protocoles L7) au format
Prometheus sur `172.17.0.24:9475/metrics`, collectées par le job `ntopng` de `apps/prometheus`
puis visibles dans Grafana via Mimir.

- Image : `aauren/ntopng-exporter` (épinglée par digest), configuration `ntopng-exporter.yaml`.
- Jeton : utilisateur ntopng **non privilégié** `nabla-exporter` (réseaux du LAN seulement),
  créé par `scripts/ntopng/control.sh apply`, rangé dans `nabla/prod/ntopng-exporter`.

```bash
scripts/ntopng/control.sh apply
python3 scripts/secrets/materialize_runtime.py --app ntopng-exporter --install --ssh truenas
python3 scripts/truenas/reconcile-custom-apps.py --check
```
