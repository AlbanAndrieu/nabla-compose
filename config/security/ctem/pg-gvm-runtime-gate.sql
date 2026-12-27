-- Machine-readable SQL-only gate for the PG18.6 qualification candidate.
-- Always run as the runtime login, never as postgres or a migration role.
-- A passing result says nothing about gvmd startup, actual TLS, HBA or feeds.
BEGIN READ ONLY;

SELECT CASE WHEN
    current_setting('server_version_num')::integer = 180006
    AND current_database() = 'gvmd'
    AND current_user = 'gvmd_runtime'
    AND session_user = current_user
    AND EXISTS (
        SELECT 1 FROM pg_extension WHERE extname = 'pg-gvm' AND extversion = '22.6'
    )
    AND EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto')
    AND EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'uuid-ossp')
    AND NOT EXISTS (
        SELECT 1
        FROM pg_roles
        WHERE (
            rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls
            OR (starts_with(rolname, 'pg_') AND rolname <> 'pg_database_owner')
        )
        AND (
            pg_has_role(current_user, oid, 'SET')
            OR pg_has_role(current_user, oid, 'USAGE')
        )
    )
    THEN 'SQL_CONTRACT_PASS'
    ELSE 'SQL_CONTRACT_REFUSED'
END;

ROLLBACK;
