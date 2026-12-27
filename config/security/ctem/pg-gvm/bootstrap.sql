-- Run as the existing PostgreSQL administrator, connected to gvmd only.
-- The operator explicitly accepts the upstream GVM dba SUPERUSER role.
BEGIN;
DO $$
BEGIN
    IF current_database() <> 'gvmd' OR current_setting('server_version_num')::integer <> 180007 THEN
        RAISE EXCEPTION 'expected gvmd on PostgreSQL 18.7';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gvmd_runtime' AND rolcanlogin AND NOT rolsuper) THEN
        RAISE EXCEPTION 'expected dedicated gvmd_runtime login';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pg-gvm' AND default_version = '22.6') THEN
        RAISE EXCEPTION 'expected pg-gvm 22.6 extension';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dba') THEN
        CREATE ROLE dba SUPERUSER NOINHERIT NOLOGIN;
    ELSIF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dba' AND rolsuper AND NOT rolinherit AND NOT rolcanlogin) THEN
        RAISE EXCEPTION 'existing dba role has different attributes; no change made';
    END IF;
END $$;
ALTER ROLE gvmd_runtime NOSUPERUSER NOINHERIT NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT dba TO gvmd_runtime WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
CREATE EXTENSION IF NOT EXISTS "pg-gvm" SCHEMA public;
CREATE EXTENSION IF NOT EXISTS pgcrypto SCHEMA public;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp" SCHEMA public;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO gvmd_runtime;
COMMIT;
