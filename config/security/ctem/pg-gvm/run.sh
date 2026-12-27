#!/usr/bin/env bash
# Executed only by the disposable qualification image; no endpoint input.
set -euo pipefail
umask 077

# Reject a host run, a writable disk-backed workdir or a networked container.
if [[ ${EUID} -ne 999 || ! -d /work || -L /work || "$(stat -f -c %T /work)" != tmpfs ||
      "$(stat -f -c %T /var/lib/postgresql)" != tmpfs || ! -r /qualification/packages.tsv ]]; then
  echo "PG_GVM_LAB_REFUSED: disposable nonroot tmpfs required" >&2
  exit 2
fi
for interface in /sys/class/net/*; do
  if [[ "${interface##*/}" != lo ]]; then
    echo "PG_GVM_LAB_REFUSED: network interface present" >&2
    exit 2
  fi
done
if [[ "$#" -ne 0 ]]; then
  echo "PG_GVM_LAB_REFUSED: no connection parameters accepted" >&2
  exit 2
fi

# Only public OS package names/versions, useful for the next pinned build.
printf 'server_package_set_sha256=%s\n' "$(sha256sum /usr/local/share/pg-gvm/packages.tsv | cut -d ' ' -f 1)"
printf 'package_set_sha256=%s\n' "$(sha256sum /qualification/packages.tsv | cut -d ' ' -f 1)"
cat /qualification/packages.tsv

work="$(mktemp -d /work/pg-gvm.XXXXXXXX)"
data="${work}/data"
socket="${work}/socket"
mkdir -m 700 "${socket}"
# All psql/pg_dump/pg_restore/pg_prove connections use the new private socket.
export PGHOST="${socket}" PGPORT=5432 PGCONNECT_TIMEOUT=5 PGDATABASE=postgres PGUSER=postgres
unset PGHOSTADDR PGPASSWORD PGPASSFILE PGSERVICE PGSERVICEFILE PGOPTIONS PGSSLMODE PGSSLROOTCERT
cleanup() {
  pg_ctl -D "${data}" -m immediate -w stop >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

initdb -D "${data}" --username=postgres --auth-local=trust --auth-host=reject > "${work}/init.log"
pg_ctl -D "${data}" -l "${work}/server.log" -w -t 25 start \
  -o "-c listen_addresses='' -c unix_socket_directories=${socket} -c unix_socket_permissions=0700 -c max_connections=16 -c shared_buffers=64MB -c work_mem=4MB -c maintenance_work_mem=32MB -c statement_timeout=15000" >/dev/null

sql() {
  psql -X -w -q -v ON_ERROR_STOP=1 "$@"
}
gate() {
  sql -At -U gvmd_runtime -d gvmd -f /qualification/pg-gvm-runtime-gate.sql
}
expect_gate() {
  if [[ "$(gate)" != "$1" ]]; then
    echo "PG_GVM_LAB_FAILED: runtime role/extension gate mismatch" >&2
    exit 3
  fi
}

sql -d postgres -f /qualification/setup.sql >/dev/null
# The pre-existing read-only preflight supplies audit counts; no production DB.
sql -U gvmd_runtime -d gvmd -f /qualification/pg-gvm-preflight.sql
expect_gate SQL_CONTRACT_PASS
pg_prove --dbname gvmd --username gvmd_runtime /qualification/smoke.sql
# The approved GVM role is required, not forbidden. Exercise actual SET ROLE.
[[ "$(sql -At -U gvmd_runtime -d gvmd -c 'SET ROLE dba; SELECT current_user; RESET ROLE;')" == dba ]]
# Prove the same login fails the contract if the required grant is missing.
sql -d postgres -c 'REVOKE dba FROM gvmd_runtime;'
expect_gate SQL_CONTRACT_REFUSED
sql -d gvmd -f /qualification/bootstrap.sql >/dev/null
expect_gate SQL_CONTRACT_PASS

# Negative controls. Both changes are isolated, synthetic, and reverted
# immediately; only the named, explicitly accepted dba membership is permitted.
sql -d postgres -c 'CREATE ROLE fixture_dba SUPERUSER NOINHERIT NOLOGIN; GRANT fixture_dba TO gvmd_runtime;'
expect_gate SQL_CONTRACT_REFUSED
sql -d postgres -c 'REVOKE fixture_dba FROM gvmd_runtime; DROP ROLE fixture_dba;'
sql -d postgres -c 'GRANT pg_read_all_data TO gvmd_runtime WITH INHERIT TRUE, SET FALSE;'
expect_gate SQL_CONTRACT_REFUSED
sql -d postgres -c 'REVOKE pg_read_all_data FROM gvmd_runtime;'
expect_gate SQL_CONTRACT_PASS

# A direct login before SET ROLE must be denied; dba itself is NOT isolated. Check the
# known synthetic DB as admin first so an absent DB is not a false PASS.
[[ "$(sql -At -d fixture_neighbor -c 'SELECT marker FROM public.fixture_private')" == synthetic-neighbor ]]
if sql -U gvmd_runtime -d fixture_neighbor -c 'SELECT 1' > "${work}/neighbor-refusal.log" 2>&1; then
  echo "PG_GVM_LAB_FAILED: neighbor database reachable" >&2
  exit 3
fi
grep -Fq 'permission denied for database "fixture_neighbor"' "${work}/neighbor-refusal.log"
[[ "$(sql -At -d fixture_neighbor -c "SELECT count(*) FROM pg_extension WHERE extname='pg-gvm'")" == 0 ]]

# Prove a minimal synthetic runtime-owned object survives a logical restore.
sql -U gvmd_runtime -d gvmd -c "CREATE TABLE public.fixture_restore (marker text PRIMARY KEY); INSERT INTO public.fixture_restore VALUES ('synthetic-gvmd');"
pg_dump -w -Fc -U postgres -d gvmd -f "${work}/gvmd.dump"
pg_restore --list "${work}/gvmd.dump" > "${work}/restore.list"
createdb -w -U postgres -O gvmd_runtime gvmd_restore
pg_restore --exit-on-error -w -U postgres -d gvmd_restore "${work}/gvmd.dump" > "${work}/restore.log"
[[ "$(sql -At -U gvmd_runtime -d gvmd_restore -c "SELECT marker FROM public.fixture_restore WHERE regexp(marker, '^synthetic-gvmd$')")" == synthetic-gvmd ]]
[[ "$(sql -At -d gvmd_restore -c "SELECT extversion FROM pg_extension WHERE extname='pg-gvm'")" == 22.6 ]]
[[ "$(sql -At -d fixture_neighbor -c 'SELECT marker FROM public.fixture_private')" == synthetic-neighbor ]]

printf 'synthetic_db_bytes=%s\n' "$(sql -At -d gvmd -c 'SELECT pg_database_size(current_database())')"
# The privilege decision is accepted; application runtime remains NOT_RUN.
echo "PG_GVM_SQL_LAB_PASS; GVMD_RUNTIME_NOT_RUN; TLS_NOT_RUN; FEED_LOAD_NOT_RUN; SHARED_CLUSTER_DBA_ACCEPTED"
