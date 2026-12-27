#!/usr/bin/env bash
# Configure only gvmd on the existing TrueNAS PostgreSQL App.
set -euo pipefail
set +x
MODE="${1:---check}"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${ROOT}/scripts/lib/common.sh"
# shellcheck source=../lib/postgres.sh
source "${ROOT}/scripts/lib/postgres.sh"
# shellcheck source=../lib/secrets.sh
source "${ROOT}/scripts/lib/secrets.sh"
SECRET=/mnt/cpool/secrets/runtime/ctem-gvm/.env.secrets
ROLE=gvmd_runtime
DATABASE=gvmd
case "${MODE}" in --check|--apply) ;; *) fail "usage: $0 [--check|--apply]" ;; esac
require_root "TrueNAS shared PostgreSQL bootstrap requires root"
require_commands docker stat python3
container="$(postgres_shared_container)" || exit 1
admin="$(postgres_admin_role "${container}")" || exit 1
state="$(postgres_role_database_state "${container}" "${admin}" "${ROLE}" "${DATABASE}")"
printf 'CHECK: shared PostgreSQL role/database state=%s (role|database|owner)\n' "${state}"
# Do not adopt a database already owned by another service.
case "${state}" in 0\|0\|*|1\|0\|*|1\|1\|gvmd_runtime) ;; *) fail "unexpected existing gvmd database owner" ;; esac
# The server image must already contain the extension; no host package install.
ready="$(docker exec "${container}" psql -X -U "${admin}" -d postgres -Atc \
  "SELECT current_setting('server_version_num') = '180007' AND EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pg-gvm' AND default_version = '22.6') AND NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='dba' AND NOT (rolsuper AND NOT rolinherit AND NOT rolcanlogin)) AND NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='gvmd_runtime' AND (rolsuper OR NOT rolcanlogin));")"
[[ "${ready}" == t ]] || fail "PG18.7, pg-gvm 22.6 or role contract not ready"
# Inspect as the original login via SET SESSION AUTHORIZATION (no password output).
check_contract() {
  docker exec -i "${container}" psql -X -qAt -v ON_ERROR_STOP=1 -U "${admin}" -d "${DATABASE}" <<SQL
SET SESSION AUTHORIZATION gvmd_runtime;
$(cat "${ROOT}/config/security/ctem/pg-gvm-runtime-gate.sql")
SQL
}
if [[ "${MODE}" == --check ]]; then
  if [[ "${state}" == "1|1|gvmd_runtime" ]]; then
    verdict="$(check_contract)"
    printf '%s\n' "${verdict}"
    [[ "${verdict}" == SQL_CONTRACT_PASS ]] || fail "gvmd role or extension contract failed"
  else
    echo "CHECK: gvmd not provisioned"
  fi
  exit 0
fi
[[ "${CTEM_GVM_DBA_APPROVED:-}" == YES ]] || fail "CTEM_GVM_DBA_APPROVED=YES required for dba SUPERUSER membership"
secrets_assert_file "${SECRET}" GVM_DB_PASSWORD GVM_DB_USER GVM_DB_NAME || fail "private GVM PostgreSQL secret contract not met"
for pair in "GVM_DB_USER:gvmd_runtime" "GVM_DB_NAME:gvmd"; do
  key="${pair%%:*}"
  expected="${pair#*:}"
  [[ "$(secrets_get_value "${SECRET}" "${key}")" == "${expected}" ]] || fail "unexpected ${key}"
done
password="$(secrets_get_value "${SECRET}" GVM_DB_PASSWORD)"
[[ -n "${password}" && "${password}" != *[$'\r\n']* ]] || fail "invalid GVM password"
NABLA_DB_PASSWORD="${password}" postgres_ensure_role_database "${container}" "${admin}" "${ROLE}" "${DATABASE}"
unset password
docker exec -i "${container}" psql -X -v ON_ERROR_STOP=1 -U "${admin}" -d "${DATABASE}" \
  < "${ROOT}/config/security/ctem/pg-gvm/bootstrap.sql"
# Read the exact same gate used by the fixture and Talos preflight.
verdict="$(check_contract)"
[[ "${verdict}" == SQL_CONTRACT_PASS ]] || fail "gvmd role or extension contract failed"
ok "existing PostgreSQL App: gvmd and pg-gvm prepared; dba SUPERUSER approved; Talos TLS/runtime NOT_RUN"
