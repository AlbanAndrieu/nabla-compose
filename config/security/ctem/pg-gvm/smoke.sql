-- pgTAP on synthetic values only, as gvmd_runtime. Calling C-backed functions
-- proves more than seeing the extension in pg_available_extensions.
BEGIN;
-- hosts_contains() and max_hosts() consult gvmd's meta relation through SPI.
-- Only a temporary fixture; production schema creation belongs to gvmd.
CREATE TEMP TABLE meta (name text PRIMARY KEY, value text NOT NULL);
INSERT INTO meta (name, value) VALUES ('max_hosts', '4095');
SELECT plan(10);
SELECT is(current_user::text, 'gvmd_runtime', 'dedicated runtime login');
SELECT is(current_setting('server_version_num')::integer, 180007, 'exact PostgreSQL patch');
SELECT is((SELECT extversion FROM pg_extension WHERE extname = 'pg-gvm'), '22.6', 'pg-gvm extension API version');
SELECT ok(regexp('fixture-42', '^fixture-[0-9]+$'), 'C-backed regexp');
SELECT ok(NOT regexp('fixture-x', '^fixture-[0-9]+$'), 'C-backed regexp negative');
SELECT ok(hosts_contains('192.0.2.10,192.0.2.11', '192.0.2.10'), 'C-backed hosts_contains on documentation IPs');
SELECT is(max_hosts('192.0.2.10,192.0.2.11', ''), 2, 'C-backed max_hosts');
SELECT ok(NOT has_database_privilege(current_user, 'fixture_neighbor', 'CONNECT'), 'neighbor DB privilege denied');
SELECT throws_ok('CREATE ROLE fixture_forbidden', '42501', NULL, 'runtime cannot create roles');
SELECT ok(NOT (SELECT rolcreatedb FROM pg_roles WHERE rolname = current_user), 'runtime cannot create databases');
SELECT * FROM finish();
ROLLBACK;
