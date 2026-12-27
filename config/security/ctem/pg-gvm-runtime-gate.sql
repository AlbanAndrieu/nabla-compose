-- Machine-readable SQL-only gate for the PG18.7 qualification candidate.
-- Always run as the runtime login, never as postgres or a migration role.
-- A passing result says nothing about gvmd startup, actual TLS, HBA or feeds.
BEGIN READ ONLY;

SELECT CASE WHEN
    current_setting('server_version_num')::integer = 180007
    AND current_database() = 'gvmd'
    AND current_user = 'gvmd_runtime'
    AND session_user = current_user
    AND EXISTS (
        SELECT 1 FROM pg_extension WHERE extname = 'pg-gvm' AND extversion = '22.6'
    )
    AND EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto')
    AND EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'uuid-ossp')
    AND EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = current_user AND rolcanlogin AND NOT rolinherit
            AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
    )
    AND EXISTS (
        SELECT 1 FROM pg_auth_members m
        JOIN pg_roles r ON r.oid = m.roleid
        JOIN pg_roles u ON u.oid = m.member
        WHERE u.rolname = current_user AND r.rolname = 'dba'
            AND r.rolsuper AND NOT r.rolcanlogin AND NOT r.rolinherit
            AND m.set_option AND NOT m.inherit_option AND NOT m.admin_option
    )
    AND NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dba' AND pg_has_role(current_user, oid, 'USAGE'))
    AND NOT EXISTS (
        SELECT 1
        FROM pg_roles
        WHERE rolname <> 'dba' AND (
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
