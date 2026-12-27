-- Read-only preflight for a disposable PostgreSQL >= 16 test cluster, as the
-- proposed gvmd runtime login. Never run this as a migration or grant command.
-- Results are evidence inputs, not a PASS: an empty extension or privileged
-- role other than the approved dba blocks the SQL contract. No role, database or secret names
-- are returned.
BEGIN READ ONLY;

SELECT
    current_setting('server_version_num')::integer AS server_version_num,
    current_database() = 'gvmd' AS expected_gvmd_database,
    current_user = session_user AS original_login,
    EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pg-gvm') AS pg_gvm_available,
    (SELECT default_version FROM pg_available_extensions WHERE name = 'pg-gvm') AS pg_gvm_default_version,
    (SELECT installed_version FROM pg_available_extensions WHERE name = 'pg-gvm') AS pg_gvm_installed_version;

SELECT
    rolsuper,
    rolcreaterole,
    rolcreatedb,
    rolreplication,
    rolbypassrls
FROM pg_roles
WHERE rolname = current_user;

-- NOINHERIT alone is not protection: check SET membership including indirect
-- members. This does not prove that SECURITY DEFINER functions or database
-- privileges are isolated. The approved dba has full cluster access; one
-- settable superuser is expected.
SELECT
    count(*) FILTER (WHERE rolsuper) AS settable_superusers,
    count(*) FILTER (WHERE rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls) AS settable_privileged_roles
FROM pg_roles
WHERE pg_has_role(current_user, oid, 'SET');

ROLLBACK;
