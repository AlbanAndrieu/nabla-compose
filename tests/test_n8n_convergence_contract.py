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
        self.assertIn("N8N_ENCRYPTION_KEY_required", env["N8N_ENCRYPTION_KEY"])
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
