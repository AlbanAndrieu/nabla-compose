# OpenSearch exporters

Two Prometheus Community exporters are provided:

- `opensearch-exporter` monitors the existing OpenRAG/OpenSearch instance.
- `opensearch-security-exporter` monitors the isolated OpenSearch 2.19.5 instance
  shared by Graylog and the Wazuh forwarding pipeline.

`opensearch-exporter` authenticates as the dedicated read-only account
`nabla-metrics` (role `nabla_metrics_readonly`: `cluster_monitor` and index
`monitor` actions only). Its password lives in Vaultwarden
(`nabla/prod/opensearch-exporter`, field `ES_PASSWORD`) and is materialized to
`/mnt/cpool/secrets/runtime/opensearch-exporter/.env.secrets`. Create or
re-check the account with:

```bash
sudo python3 scripts/truenas/provision-opensearch-metrics-user.py --check
sudo python3 scripts/truenas/provision-opensearch-metrics-user.py --apply
```

`opensearch-security` runs without the security plugin, so its exporter needs
no account. Both sit behind the Compose profile `security`.

Never use the OpenSearch `admin` account for monitoring.
