# TrueNAS runtime layout details

## Mandatory TrueNAS service architecture

Every created or modified TrueNAS Compose service must follow `docs/truenas-runtime-layout.md`.

Whenever a service is created or materially modified, apply the runtime-layout,
shared-service reuse, secret ownership and validation gates below before publishing.

Keep the three planes separate:

```text
/mnt/cpool/compose/nabla-compose/apps/<service>/   tracked Compose/config only
/mnt/cpool/<service>/                              application-owned persistent data only
/mnt/cpool/secrets/runtime/<service>/              runtime .env materializations, root-only
/mnt/cpool/secrets/bootstrap/vaultwarden/          Vaultwarden bootstrap/break-glass only
```

Rules:

- `apps/<service>/` contains tracked Compose and non-secret configuration. Do not introduce a live `.env` or `.env.secrets` there as the long-term runtime store.
- A stateless service does **not** need `/mnt/cpool/<service>` merely because it has an app directory. Add an application dataset only when the workload owns durable local state.
- New application-owned datasets use the TrueNAS `APPS` preset through supported middleware. Shared host/repository/security datasets such as `compose`, `logs`, `model`, and `secrets` use `GENERIC` unless a reviewed workload requirement says otherwise.
- Durable application data mounts use explicit `/mnt/cpool/<service>/...` paths. Treat ixVolume/data migrations as data migrations with snapshot/rollback, not as mount rewrites.
- Runtime secret materializations use explicit absolute paths under `/mnt/cpool/secrets/runtime/<service>/`. Vaultwarden bootstrap is the only normal exception and belongs under `/mnt/cpool/secrets/bootstrap/vaultwarden/`.
- Prefer tracked defaults (`${VAR:-default}`) or tracked config files for non-secret configuration. Do not hide ordinary configuration in secret env files.
- Distinguish Compose project interpolation from container `env_file:` injection. Historical repository-local project `.env` files are migration debt; when one is still required, the canonical staged copy is `.env.compose` under the service runtime secret directory so it cannot collide with a service `env_file` named `.env`.
- Never merge two historical env files merely because they have the same basename. Migration tooling must fail on differing sources targeting the same canonical materialization.

Before publishing a new or modified service, run the read-only architecture inventory when a TrueNAS checkout is available:

```bash
sudo bash scripts/truenas/bootstrap-repository-runtime.sh --check
```

Do not delete/recreate a non-empty dataset just to change its preset. Empty unowned datasets are review candidates, not automatic cleanup targets.
