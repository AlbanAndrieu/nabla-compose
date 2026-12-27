-- Synthetic disposable cluster only (see run.sh). No production identifiers
-- beyond the proposed gvmd database and dedicated runtime login.
CREATE ROLE gvmd_runtime LOGIN NOSUPERUSER NOINHERIT NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE fixture_neighbor_owner NOLOGIN;
CREATE DATABASE gvmd OWNER gvmd_runtime;
CREATE DATABASE fixture_neighbor OWNER fixture_neighbor_owner;

-- This models the intended isolation in a throwaway cluster. Never replay
-- these global PUBLIC ACL changes into the existing shared PostgreSQL server.
REVOKE CONNECT ON DATABASE postgres, template1, fixture_neighbor FROM PUBLIC;
REVOKE CONNECT ON DATABASE gvmd FROM PUBLIC;
GRANT CONNECT ON DATABASE gvmd TO gvmd_runtime;

\connect fixture_neighbor
CREATE TABLE public.fixture_private (marker text NOT NULL);
INSERT INTO public.fixture_private VALUES ('synthetic-neighbor');
ALTER TABLE public.fixture_private OWNER TO fixture_neighbor_owner;
REVOKE ALL ON TABLE public.fixture_private FROM PUBLIC;

\connect gvmd
-- Admin-only extension installation, never a runtime superuser membership.
CREATE EXTENSION "pg-gvm";
CREATE EXTENSION pgcrypto;
CREATE EXTENSION "uuid-ossp";
CREATE EXTENSION pgtap;
