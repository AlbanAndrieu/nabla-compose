# Keycloak — Talos runtime and historical TrueNAS rollback

**Current runtime (25/12/2026):** Talos, namespace `keycloak`, pinned to
`taloscp01` (`172.17.0.50`). Application NodePort `30238`; private readiness
`http://172.17.0.50:30239/health/ready` and Prometheus `/metrics` on
`30239`. The latter must never be published through the tunnel. Gatus and
Prometheus are declared against that same node; live monitoring acceptance
is still NOT_RUN in this change.

The commands below describe the **historical TrueNAS deployment only**, not
the active Talos workload. Do not re-create it to fix a probe.

This repository-managed Keycloak replaces the removed empty native TrueNAS
application while keeping the established public hostname:

```text
https://keycloak.albandrieu.com
```

The previous application had no identity data to migrate. The existing
`/mnt/cpool/keycloak` dataset is retained for runtime secrets and future
providers/themes, but **Keycloak does not run a dedicated PostgreSQL container**.

## Database contract

Keycloak uses the shared PostgreSQL service:

```text
host     172.17.0.24
port     5432
database keycloak
role     keycloak
```

Create the dedicated database and role **inside the global PostgreSQL
container**. TrueNAS does not need `psql` installed on the host.

```bash
POSTGRES_CONTAINER="$(
  docker ps \
    --filter 'label=com.docker.compose.project=ix-postgres' \
    --filter 'label=com.docker.compose.service=postgres' \
    --format '{{.Names}}' |
  head -1
)"

if [ -z "${POSTGRES_CONTAINER}" ]; then
  POSTGRES_CONTAINER="$(
    docker ps --format '{{.Names}}' |
      grep -E '^ix-postgres-postgres-[0-9]+$' |
      head -1
  )"
fi

test -n "${POSTGRES_CONTAINER}" || {
  echo 'PostgreSQL global container not found' >&2
  exit 1
}

POSTGRES_ADMIN="$(
  docker exec "${POSTGRES_CONTAINER}" \
    sh -lc 'printf "%s" "${POSTGRES_USER:-postgres}"'
)"

KEYCLOAK_DB_PASSWORD="$(openssl rand -hex 32)"

docker exec -i \
  -e KEYCLOAK_DB_PASSWORD="${KEYCLOAK_DB_PASSWORD}" \
  "${POSTGRES_CONTAINER}" \
  psql \
    --set=ON_ERROR_STOP=1 \
    -U "${POSTGRES_ADMIN}" \
    -d postgres <<'SQL'
\getenv keycloak_password KEYCLOAK_DB_PASSWORD

SELECT format(
  'CREATE ROLE keycloak LOGIN PASSWORD %L',
  :'keycloak_password'
)
WHERE NOT EXISTS (
  SELECT 1 FROM pg_roles WHERE rolname = 'keycloak'
) \gexec

SELECT format(
  'ALTER ROLE keycloak PASSWORD %L',
  :'keycloak_password'
) \gexec

SELECT 'CREATE DATABASE keycloak OWNER keycloak'
WHERE NOT EXISTS (
  SELECT 1 FROM pg_database WHERE datname = 'keycloak'
) \gexec

ALTER DATABASE keycloak OWNER TO keycloak;
SQL
```

Verify without exposing the password:

```bash
docker exec "${POSTGRES_CONTAINER}" \
  psql -U "${POSTGRES_ADMIN}" -d postgres -Atc "
    SELECT
      (SELECT count(*) FROM pg_roles WHERE rolname='keycloak')::text
      || '|' ||
      (SELECT count(*) FROM pg_database WHERE datname='keycloak')::text;
  "
```

Expected:

```text
1|1
```

Keep `KEYCLOAK_DB_PASSWORD` in the current shell only long enough to import it
into Vaultwarden or write the root-owned runtime secret file below, then
`unset KEYCLOAK_DB_PASSWORD`.

## PostgreSQL TLS 1.3 (homelab fail-closed)

Keycloak is currently not used; temporary non-availability is acceptable.
The tracked Compose configuration now sets `KC_DB_TLS_MODE=verify-server`
and `KC_DB_TLS_TRUST_STORE_FILE=/etc/nabla/pki/postgres-ca.crt`.
The public CA is mounted read-only from:

```text
/mnt/cpool/secrets/runtime/postgres/tls/ca.crt
```

This is a **certificate authority public certificate**, not a PostgreSQL
private key. Provision this PEM file and the PostgreSQL server TLS certificate
before starting Keycloak. By default the JDBC URL still connects to
`172.17.0.24:5432`, so that **IP must be present as an IP SAN** in the
server certificate. Prefer a stable internal DNS name with DNS SAN by setting
`KEYCLOAK_DB_HOST` in the Compose **project interpolation** environment.
The container's `env_file:` alone is not a source for Compose interpolation.

Expected flow: PostgreSQL `ssl=on`, `ssl_min_protocol_version=TLSv1.3`,
a certificate/chain valid for the chosen host/IP, `hostssl` rules, and a
SCRAM-protected dedicated `keycloak` role. Do not disable verification
to make a failing bootstrap pass. If the CA is missing or PostgreSQL is not
ready, the application may remain stopped until the lab PKI is provisioned.

Validation after provisioning:

```sql
SELECT a.usename, s.ssl, s.version, s.cipher
FROM pg_stat_activity a JOIN pg_stat_ssl s USING (pid)
WHERE a.usename = 'keycloak';
```

Docs: https://www.keycloak.org/server/db
and https://www.postgresql.org/docs/18/ssl-tcp.html.

## Runtime secrets

The Compose file consumes:

```text
/mnt/cpool/secrets/runtime/keycloak/.env.secrets
```

with:

```text
KC_DB_PASSWORD=<password matching the global PostgreSQL keycloak role>
KC_BOOTSTRAP_ADMIN_PASSWORD=<one-time initial administrator password>
```

The repository Vaultwarden manifest maps the migration-friendly import names
`KEYCLOAK_DB_PASSWORD` and `KEYCLOAK_BOOTSTRAP_ADMIN_PASSWORD` to those
container-facing Keycloak variables.

Render the file with:

```bash
# From the workstation, Vaultwarden unlocked; installs 0600 root on TrueNAS.
python3 scripts/secrets/materialize_runtime.py --app keycloak --install --ssh truenas
```

The bootstrap administrator password is used to create the initial local
break-glass administrator. Keep that local account until GitHub SSO is proven.

## Reverse proxy and management boundary

Application/OIDC traffic is available on:

```text
http://172.17.0.24:30238
```

with canonical external hostname:

```text
https://keycloak.albandrieu.com
```

The Keycloak management interface is bound only to the trusted LAN:

```text
http://172.17.0.24:30239
```

Do **not** expose port `30239` through Cloudflare, HAProxy or Traefik. It carries
health and metrics endpoints.

## TrueNAS Custom App

After the database and secret file exist:

```bash
KEYCLOAK_WRAPPER="$(
  cat <<'EOF'
include:
  - /mnt/cpool/compose/nabla-compose/apps/keycloak/compose.yml
EOF
)"

sudo midclt call -j app.create "$(
  jq -cn \
    --arg compose "${KEYCLOAK_WRAPPER}" \
    '{
      app_name: "keycloak",
      custom_app: true,
      custom_compose_config_string: $compose
    }'
)"
```

## Realms: `master` administration-only, `nabla` for applications

`master` is the administration realm only. The Cloudflare Tunnel refuses
`/realms/master` before publishing the production paths
(`^/(realms|resources|\.well-known)/`), following the
[Keycloak reverse-proxy recommendations](https://www.keycloak.org/server/reverseproxy).
Administer it from the LAN only (`http://172.17.0.24:30238/admin/`).

Applications use the `nabla` realm, declared in
[`config/realms/nabla.yaml`](config/realms/nabla.yaml) and imported with
[keycloak-config-cli](https://github.com/adorsys/keycloak-config-cli)
(pinned image, private `intranet` network, admin password through a 0600
env-file, never on the command line):

```bash
cd /mnt/cpool/compose/nabla-compose
sudo bash scripts/truenas/apply-keycloak-config.sh            # --check: read-only
sudo NABLA_RUNTIME_CHANGE_APPROVED=yes \
  bash scripts/truenas/apply-keycloak-config.sh --apply
curl -fsS http://172.17.0.24:30238/realms/nabla/.well-known/openid-configuration |
  jq '{issuer}'
```

Keep realm files free of secrets: inject client secrets with `$(env:NAME)`.
FastAPI Sample must use `KEYCLOAK_REALM=nabla` (or leave Keycloak unset while
it is not used); a client configured on `master` will get `404` publicly.

## Acceptance

```bash
curl -fsS http://172.17.0.24:30239/health/ready
curl -fsS http://172.17.0.24:30239/metrics | head
curl -fsS \
  http://172.17.0.24:30238/realms/master/.well-known/openid-configuration |
jq '{issuer,authorization_endpoint,token_endpoint}'
```

The issuer must resolve to `https://keycloak.albandrieu.com/realms/master`,
not the internal host/port.

Only after this is healthy should the public reverse-proxy route and GitHub
identity provider be validated.
