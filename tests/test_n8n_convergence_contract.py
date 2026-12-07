"""Offline contract of shared n8n database and private Traefik origin."""

from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class N8nConvergenceContract(unittest.TestCase):
    def test_postgres_tls_and_encryption_are_explicit(self):
        src = (ROOT / "apps/n8n/compose.yml").read_text()
        compose = yaml.safe_load(src)
        app = compose["services"]["n8n"]
        env = app["environment"]
        self.assertEqual(env["DB_TYPE"], "postgresdb")
        self.assertEqual(env["DB_POSTGRESDB_DATABASE"], "n8n")
        self.assertEqual(str(env["DB_POSTGRESDB_PORT"]), "5432")
        self.assertEqual(env["DB_POSTGRESDB_SSL_ENABLED"], "true")
        self.assertEqual(env["DB_POSTGRESDB_SSL_REJECT_UNAUTHORIZED"], "true")
        self.assertEqual(env["DB_POSTGRESDB_SSL_CA_FILE"], "/etc/nabla/pki/postgres-ca.crt")
        # The shared-pg cert has no localhost SAN; node-postgres checks the cert
        # against the TLS servername. Reach pg by a cert DNS SAN mapped to its IP
        # so rejectUnauthorized verification keeps passing.
        self.assertEqual(env["DB_POSTGRESDB_HOST"], "postgres.int.albandrieu.com")
        self.assertIn("postgres.int.albandrieu.com:172.17.0.24", app["extra_hosts"])
        # Encryption key and DB password are materialized from Vaultwarden via
        # env_file, never interpolated into the committed compose.
        self.assertIn("/mnt/cpool/secrets/runtime/n8n/.env.secrets", app["env_file"])
        self.assertNotIn("N8N_ENCRYPTION_KEY", env)
        self.assertNotIn("DB_POSTGRESDB_PASSWORD", env)
        self.assertNotIn("N8N_INTERNAL_API_KEY", env)
        # The n8n image ships wget, not curl.
        self.assertIn("wget", app["healthcheck"]["test"])
        self.assertNotIn("curl", app["healthcheck"]["test"])
        self.assertIn("/mnt/cpool/n8n:/home/node/.n8n", app["volumes"])
        self.assertIn("intranet", app["networks"])

    def test_traefik_origin_is_http_but_edge_https(self):
        src = (ROOT / "apps/n8n/compose.yml").read_text()
        self.assertIn("loadbalancer.server.scheme=http", src)
        self.assertIn("loadbalancer.server.port=5678", src)
        self.assertNotIn("loadbalancer.server.scheme=https", src)
        self.assertIn("traefik.http.routers.n8n.entrypoints=websecure", src)
        self.assertIn("traefik.docker.network=intranet", src)
        self.assertIn("N8N_PROTOCOL: https", src)

    def test_migration_runbook_requires_credential_backup(self):
        doc = (ROOT / "docs/runbooks/n8n-postgres-traefik-convergence-2026-12-05.md").read_text()
        for marker in ("NOT_RUN", "N8N_ENCRYPTION_KEY", "SSL_CA_FILE",
                       "SQLite", "restauration", "Cloudflare Access", "NO_GO"):
            with self.subTest(marker=marker):
                self.assertIn(marker, doc)


if __name__ == "__main__":
    unittest.main()
