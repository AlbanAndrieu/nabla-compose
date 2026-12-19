> **2026-12-19 — Retired (owner decision H05, fresh start):** Sentry 26.11 runs on the shared `clickhouse` (`CLICKHOUSE_HOST: clickhouse`, database `sentry`, MergeTree settings in `apps/clickhouse/config/sentry-mergetree.xml`). This App stays stopped; `/mnt/cpool/sentry-clickhouse` is kept until the owner deletes it. The history below is archival.

> **2026-12-05 — Planned move to upstream 26.11:** the image now tracks `clickhouse/clickhouse-server:26.8.36.3` with the exact upstream release digest; the dedicated data and log paths remain unchanged. CPU AVX2 check, backups/snapshot of `/mnt/cpool/sentry-clickhouse/data`, migration/rollback rehearsal and `SnubaTSDB` are mandatory before any TrueNAS apply. The 25.3 Altinity bridge discussion below documents the **old 26.8 experience**, not the new image.

# Sentry ClickHouse compatibility bridge

This TrueNAS Custom App is a **temporary compatibility bridge** for Sentry
self-hosted 26.8.0.

The homelab target remains one shared ClickHouse. Snuba 26.8.0 cannot complete
its migrations on the shared ClickHouse 26.8.2.7 because ClickHouse 26.7+
rejects the legacy AggregatingMergeTree layout used by Snuba migration
`generic_metrics:0041_adjust_partitioning_meta_tables` unless
`allow_dimensions_outside_sorting_key=1` is enabled. Do not enable that
compatibility setting globally merely for Sentry.

The image is therefore pinned to the exact Altinity line used by upstream
Sentry self-hosted 26.8.0:

```text
altinity/clickhouse-server:25.3.6.10034.altinitystable
```

## Runtime

- Docker DNS: `sentry-clickhouse`
- native protocol: `9000/tcp` on the external `intranet` Docker network
- HTTP protocol: `8123/tcp` on the external `intranet` Docker network
- no host port is published
- data: `/mnt/cpool/sentry-clickhouse/data`
- logs: `/mnt/cpool/sentry-clickhouse/logs`
- secret file: `/mnt/cpool/sentry-clickhouse/.env.secrets`

Because no host port is published, this service can listen on container port
9000 while the shared ClickHouse also listens on container port 9000.

## Required filesystem preparation

The Altinity image runs ClickHouse as UID/GID 101. Prepare persistent paths:

```bash
sudo install -d -m 700 /mnt/cpool/sentry-clickhouse
sudo install -d -m 750 -o 101 -g 101 \
  /mnt/cpool/sentry-clickhouse/data \
  /mnt/cpool/sentry-clickhouse/logs
```

The ClickHouse XML is delivered through Docker Compose `configs:` rather than
a direct bind mount. This avoids inheriting restrictive checkout permissions
such as mode `0600`, which previously caused ClickHouse to fail with
`Access to file denied`.

If startup remains in `DEPLOYING`, inspect:

```bash
sudo docker logs --tail 200 ix-sentry-clickhouse-sentry-clickhouse-1
```

An error like:

```text
Failed to merge config ... Access to file denied
```

means ClickHouse never reached the network-listener phase. It is not a TCP/9000
port collision.

## Retirement gate

Do not delete this datastore merely because a newer shared ClickHouse exists.
Retire this app only after a future supported Sentry/Snuba release passes fresh
migrations, synthetic event ingestion, querying, restart persistence and
rollback validation against the single shared ClickHouse.

Open item (2026-11-06): replay `scripts/truenas/smoke-sentry-event.sh` end to
end (Relay → Kafka → Snuba → ClickHouse) on this bridge. Once Snuba supports the
shared ClickHouse 26.8, migrate Sentry and retire `apps/sentry-clickhouse`.
