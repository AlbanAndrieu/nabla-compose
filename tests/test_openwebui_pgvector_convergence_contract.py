"""Offline contracts for Open WebUI shared PostgreSQL and pgvector."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class OpenWebUiPgvectorConvergenceContract(unittest.TestCase):
    def test_openwebui_database_is_required_and_pgvector_selected(self):
        compose = source("apps/openwebui/compose.yml")
        self.assertIn("DATABASE_URL=${OPENWEBUI_DATABASE_URL:?OPENWEBUI_DATABASE_URL_required}", compose)
        self.assertIn("VECTOR_DB=pgvector", compose)
        self.assertIn("target: postgresql", compose)
        self.assertIn("type: storesIn", compose)
        self.assertIn("postgres-ca.crt", compose)
        self.assertIn("/mnt/cpool/openwebui/data:/app/backend/data", compose)

    def test_db_role_bootstrap_and_extension_are_fail_closed(self):
        bash = source("scripts/truenas/bootstrap-app-postgres.sh")
        self.assertIn('SECRET_KEY="OPENWEBUI_DATABASE_URL"', bash)
        self.assertIn('DB_USER="openwebui"', bash)
        self.assertIn('DB_NAME="openwebui"', bash)
        self.assertIn("CREATE EXTENSION IF NOT EXISTS vector;", bash)
        self.assertIn("SELECT 1 FROM pg_extension WHERE extname='vector'", bash)
        self.assertIn('if [[ "${MODE}" == "--apply" ]]', bash)
        self.assertIn("pgvector extension missing", bash)

    def test_existing_shared_backup_includes_openwebui(self):
        for path in ("apps/postgresbackup/compose.yml",
                     "scripts/truenas/bootstrap-postgresbackup-role.sh"):
            with self.subTest(path=path):
                self.assertIn("n8n openwebui sonarqube", source(path))

    def test_runbook_requires_no_truenas_package_manager(self):
        doc = source("docs/runbooks/openwebui-pgvector-convergence-2026-12-05.md")
        for marker in ("NOT_RUN", "pgvector", "sslmode=verify-full", "0600", "bootstrap-app-postgres.sh", "pg_restore", "reconcile-site-support.py", "SQLite/Chroma"):
            with self.subTest(marker=marker):
                self.assertIn(marker, doc)


if __name__ == "__main__":
    unittest.main()
