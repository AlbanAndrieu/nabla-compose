"""Offline PG18 qualification, privilege boundary and suspended preflight contracts."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "config/security/ctem/pg-gvm"
GATE = ROOT / "config/security/ctem/pg-gvm-runtime-gate.sql"
SCRIPTS = ROOT / "scripts/security"
RENDERER = runpy.run_path(str(SCRIPTS / "render-gvm-db-preflight-job.py"))
HOST = "db.example.invalid"
IP = "192.168.10.20"
RUN = "manual-" + "a" * 32
IMAGE_ID = "sha256:" + "b" * 64


def candidate(**changes):
    values = {"host": HOST, "address": IP, "run_id": RUN, "review": "review-1"}
    return RENDERER["render"](**(values | changes))


class PgGvmQualificationTests(unittest.TestCase):
    def test_hadolint_compact_log_reports_rule_without_message(self) -> None:
        gate = (ROOT / "scripts" / "agent-quality-gate.sh").read_text(encoding="utf-8")
        functions = gate[gate.index("print_bounded_log_lines() {") : gate.index("run_compact() {")]
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "lint.log"
            log.write_text(
                "- hook id: hadolint\n"
                "config/security/ctem/pg-gvm/Dockerfile:37 DL4006 warning: private fixture text\n"
                "config/security/ctem/pg-gvm/Dockerfile:37 DL4006 warning: duplicate fixture text\n"
                "  Dockerfile:4 SC2016 info: another private fixture text\n"
                "Dockerfile:5:3: private fixture text\n"
                "docker: private fixture text\n",
                encoding="utf-8",
            )
            result = subprocess.run(  # noqa: S603 - fixed repository functions and a synthetic log
                ["/bin/bash", "-c", "LOG_LINE_MAX=300; QUALITY_VERBOSE=0; " + functions + '\nprint_compact_log "$1"', "bash", str(log)],
                capture_output=True,
                text=True,
                check=True,
            )
        self.assertIn("config/security/ctem/pg-gvm/Dockerfile:37 DL4006", result.stderr)
        self.assertIn("Dockerfile:4 SC2016", result.stderr)
        self.assertIn("Dockerfile:5:3: DL1000 (parse error)", result.stderr)
        self.assertIn("Docker execution failed", result.stderr)
        self.assertEqual(result.stderr.count("DL4006"), 1)
        self.assertNotIn("fixture text", result.stderr)

    def test_hadolint_excludes_ignore_patterns_not_dockerfiles(self):
        config = (ROOT / ".pre-commit-config.yaml").read_text()
        hook = config.split("- id: hadolint\n", 1)[1].split("\n  # GitHub Actions", 1)[0]
        self.assertIn("mise --no-config exec hadolint@2.15.1 -- hadolint", hook)
        pattern = re.search(r"exclude: '([^']+)'", hook)
        self.assertIsNotNone(pattern)
        regex = re.compile(pattern.group(1))
        self.assertIsNotNone(regex.search("config/security/ctem/pg-gvm/Dockerfile.dockerignore"))
        self.assertIsNone(regex.search("config/security/ctem/pg-gvm/Dockerfile"))
        self.assertIsNone(regex.search("Dockerfile.prod"))

    def test_build_uses_exact_existing_pg_base_and_never_upgrades_installed_packages(self):
        dockerfile = (LAB / "Dockerfile").read_text()
        backup = (ROOT / "apps/postgresbackup/compose.yml").read_text()
        base = next(line.split()[1] for line in dockerfile.splitlines() if line.startswith("FROM "))
        self.assertIn("image: postgres:18.", backup)
        self.assertEqual(base, RENDERER["IMAGE"].removeprefix("docker.io/library/"))
        self.assertIn("18.7-trixie@sha256:07315615d76e42127d2030b527f049d8a0af49e64f2b6fe6fcde26f9ce4bf786", base)
        installer = (LAB / "install-packages.sh").read_text()
        self.assertIn("18.7-1.pgdg13+5", installer)
        self.assertIn("postgresql-18-pg-gvm=22.6.18-1.pgdg13+2", installer)
        self.assertIn("postgresql-18-pgtap=1.3.4-2.pgdg13+1", installer)
        self.assertIn("--no-upgrade --no-remove", installer)
        self.assertIn("apt-mark hold", installer)
        self.assertIn("apt-mark unhold", installer)
        self.assertLess(installer.index("apt-mark hold"), installer.index("apt-get install"))
        self.assertIn("comm -23", installer)
        self.assertIn('[[ -s "${work}/changed.tsv" ]]', installer)
        self.assertIn("EXPECTED_PACKAGE_SET_SHA256", dockerfile)
        self.assertIn("sha256sum --check --status", installer)
        self.assertNotIn("apt-key", dockerfile)
        self.assertNotIn("trusted=yes", dockerfile)
        self.assertIn("USER 999:999", dockerfile)
        self.assertIn('"/usr/bin/env", "-i"', dockerfile)

    def test_server_target_is_not_a_fixture_and_bootstrap_is_scoped(self):
        dockerfile = (LAB / "Dockerfile").read_text()
        server, fixture = dockerfile.split("FROM server AS qualification", 1)
        self.assertIn(" AS server", server)
        self.assertNotIn("postgresql-18-pgtap", server)
        self.assertNotIn("ENTRYPOINT [", server)
        self.assertIn("pg-gvm-install.sh qualification", fixture)
        self.assertIn("pg-gvm-install.sh server", server)
        self.assertIn("!pg-gvm/install-packages.sh", (LAB / "Dockerfile.dockerignore").read_text())
        for stage in (server, fixture):
            # Hadolint DL4006 resets SHELL state on every FROM, even when
            # Docker inherits the shell from a previous named stage.
            self.assertIn('SHELL ["/bin/bash", "-o", "pipefail", "-c"]', stage)
            self.assertLess(stage.index("SHELL "), stage.index("RUN "))
            self.assertIn('version="18.7.0"', stage)
            self.assertIn("LABEL name=", stage)
        self.assertTrue((LAB / "run.sh").stat().st_mode & 0o100)
        script = (ROOT / "scripts/truenas/bootstrap-ctem-gvm-db.sh").read_text()
        self.assertIn("postgres_shared_container", script)
        self.assertIn("CTEM_GVM_DBA_APPROVED", script)
        self.assertIn("postgres_ensure_role_database", script)
        self.assertIn("pg-gvm-runtime-gate.sql", script)
        self.assertNotIn("docker run", script)

    def test_gate_is_read_only_checks_actual_login_extension_and_set_or_inherit(self):
        source = GATE.read_text()
        sql = " ".join(line.strip() for line in source.splitlines() if not line.lstrip().startswith("--"))
        statements = [line.strip() for line in sql.split(";") if line.strip()]
        self.assertEqual(len(statements), 3)
        self.assertEqual(statements[0], "BEGIN READ ONLY")
        self.assertTrue(statements[1].startswith("SELECT CASE"))
        self.assertEqual(statements[-1], "ROLLBACK")
        for value in ("180007", "current_database() = 'gvmd'", "current_user = 'gvmd_runtime'", "session_user = current_user", "extversion = '22.6'"):
            self.assertIn(value, sql)
        self.assertIn("pg_has_role(current_user, oid, 'SET')", sql)
        self.assertIn("pg_has_role(current_user, oid, 'USAGE')", sql)
        self.assertIn("starts_with(rolname, 'pg_')", sql)
        self.assertIn("r.rolname = 'dba'", sql)
        self.assertIn("r.rolsuper AND NOT r.rolcanlogin AND NOT r.rolinherit", sql)
        self.assertIn("m.set_option AND NOT m.inherit_option AND NOT m.admin_option", sql)
        self.assertIn("rolname <> 'dba'", sql)
        self.assertIn("ELSE 'SQL_CONTRACT_REFUSED'", sql)

    def test_fixture_includes_real_c_functions_negative_db_and_backup_restore(self):
        smoke = (LAB / "smoke.sql").read_text()
        setup = (LAB / "setup.sql").read_text()
        runtime = (LAB / "run.sh").read_text()
        bootstrap = (LAB / "bootstrap.sql").read_text()
        self.assertIn('CREATE EXTENSION IF NOT EXISTS "pg-gvm"', bootstrap)
        self.assertIn("CREATE ROLE dba SUPERUSER NOINHERIT NOLOGIN", bootstrap)
        self.assertIn("GRANT dba TO gvmd_runtime WITH ADMIN FALSE, INHERIT FALSE, SET TRUE", bootstrap)
        self.assertIn(r"\ir bootstrap.sql", setup)
        self.assertIn("CREATE EXTENSION pgtap", setup)
        self.assertIn("NOSUPERUSER NOINHERIT NOCREATEDB NOCREATEROLE", setup)
        self.assertIn("SELECT plan(10)", smoke)
        self.assertIn("CREATE TEMP TABLE meta", smoke)
        self.assertIn("VALUES ('max_hosts', '4095')", smoke)
        self.assertNotIn("CREATE TABLE meta", bootstrap)
        for token in ("regexp(", "hosts_contains(", "max_hosts(", "throws_ok(", "has_database_privilege"):
            self.assertIn(token, smoke)
        self.assertIn("initdb", runtime)
        self.assertIn("--auth-host=reject", runtime)
        self.assertIn("listen_addresses=''", runtime)
        self.assertIn("pg_prove --dbname gvmd --username gvmd_runtime", runtime)
        self.assertIn("GRANT fixture_dba TO gvmd_runtime", runtime)
        self.assertIn("WITH INHERIT TRUE, SET FALSE", runtime)
        self.assertEqual(runtime.count("expect_gate SQL_CONTRACT_REFUSED"), 3)
        self.assertIn("SET ROLE dba; SELECT current_user; RESET ROLE;", runtime)
        self.assertIn('permission denied for database "fixture_neighbor"', runtime)
        self.assertIn("server_package_set_sha256=", runtime)
        self.assertIn("pg_dump -w -Fc", runtime)
        self.assertIn("pg_restore --exit-on-error", runtime)
        self.assertIn("GVMD_RUNTIME_NOT_RUN; TLS_NOT_RUN; FEED_LOAD_NOT_RUN; SHARED_CLUSTER_DBA_ACCEPTED", runtime)

    def test_launcher_requires_approval_and_never_pulls_or_mounts_host_data(self):
        # A fake executable only records local CLI arguments; no Docker daemon,
        # container, scanner, image or network is touched by these tests.
        launcher = SCRIPTS / "run-pg-gvm-qualification.sh"
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "docker"
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n', encoding="utf-8")
            fake.chmod(0o700)
            base_env = {"PATH": f"{folder}:/usr/bin:/bin", "DOCKER_HOST": "tcp://example.invalid:2375"}

            def run(args, **env):
                return subprocess.run(  # noqa: S603 - fixed local Bash script, synthetic arguments and fake docker
                    ["/bin/bash", str(launcher), *args],
                    env=base_env | env,
                    capture_output=True,
                    text=True,
                    check=False,
                )

            result = run(["--check"])
            self.assertEqual(result.returncode, 0)
            self.assertIn("SQL-only PASS", result.stdout)
            self.assertEqual(run(["--run", IMAGE_ID]).returncode, 2)
            self.assertEqual(run(["--run", IMAGE_ID], PG_GVM_QUALIFICATION_APPROVED="YES").returncode, 2)
            self.assertEqual(run(["--run", "postgres:latest"], PG_GVM_QUALIFICATION_APPROVED="YES", AGENT_EXECUTION_MODE="workstation").returncode, 2)
            result = run(["--run", IMAGE_ID], PG_GVM_QUALIFICATION_APPROVED="YES", AGENT_EXECUTION_MODE="workstation")
            self.assertEqual(result.returncode, 0, result.stderr)
            for event in ("pull_request", "workflow_dispatch"):
                hosted = run(["--run", IMAGE_ID], PG_GVM_QUALIFICATION_APPROVED="YES", GITHUB_ACTIONS="true", GITHUB_EVENT_NAME=event)
                self.assertEqual(hosted.returncode, 0, hosted.stderr)
                self.assertEqual(hosted.stdout, result.stdout)
            for event in ("push", "schedule", "pull_request_target"):
                denied = run(["--run", IMAGE_ID], PG_GVM_QUALIFICATION_APPROVED="YES", GITHUB_ACTIONS="true", GITHUB_EVENT_NAME=event)
                self.assertEqual(denied.returncode, 2)
            args = result.stdout.splitlines()
            for flag, value in (("--host", "unix:///var/run/docker.sock"), ("--network", "none"), ("--user", "999:999"), ("--memory", "1g")):
                self.assertEqual(args[args.index(flag) + 1], value)
            for flag in ("--rm", "--pull=never", "--read-only", "--cap-drop"):
                self.assertIn(flag, args)
            self.assertNotIn("--mount", args)
            self.assertNotIn("--volume", args)
            self.assertNotIn("-v", args)
            self.assertNotIn("--publish", args)
            self.assertEqual(args[-1], IMAGE_ID)
            self.assertNotIn("example.invalid", result.stdout)

    def test_workflow_qualifies_only_relevant_prs_or_approved_dispatch(self):
        workflow = (ROOT / ".github/workflows/pg-gvm-qualification.yml").read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("if: github.event_name == 'pull_request' || inputs.approve", workflow)
        self.assertIn("pull_request:\n    paths:", workflow)
        for path in ("config/security/ctem/pg-gvm/**", "config/security/ctem/pg-gvm-runtime-gate.sql", "scripts/security/run-pg-gvm-qualification.sh"):
            self.assertIn(path, workflow)
        self.assertIn("runs-on: ubuntu-latest", workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("persist-credentials: false", workflow)
        for forbidden in ("pull_request_target:", "schedule:", "self-hosted\n", "secrets.", "kubectl", "docker push"):
            self.assertNotIn(forbidden, workflow)


class PgGvmKubernetesPreflightTests(unittest.TestCase):
    def test_candidate_suspended_isolation_and_only_reviewed_workstation(self):
        config, policy, job = candidate()["items"]
        self.assertEqual([config["kind"], policy["kind"], job["kind"]], ["ConfigMap", "NetworkPolicy", "Job"])
        self.assertTrue(config["immutable"])
        self.assertEqual(config["data"]["gate.sql"], GATE.read_text())
        spec = job["spec"]
        self.assertTrue(spec["suspend"])
        self.assertEqual((spec["parallelism"], spec["completions"], spec["backoffLimit"]), (1, 1, 0))
        self.assertEqual(spec["activeDeadlineSeconds"], 60)
        pod = spec["template"]["spec"]
        self.assertEqual(pod["nodeSelector"]["kubernetes.io/hostname"], "taloswkws")
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertTrue(pod["securityContext"]["runAsNonRoot"])
        self.assertNotIn("hostNetwork", pod)
        self.assertNotIn("tolerations", pod)
        self.assertEqual(policy["spec"]["podSelector"]["matchLabels"], spec["template"]["metadata"]["labels"])
        self.assertEqual(policy["spec"]["egress"], [{"to": [{"ipBlock": {"cidr": f"{IP}/32"}}], "ports": [{"protocol": "TCP", "port": 5432}]}])

    def test_fixed_database_login_tls_and_no_raw_results(self):
        _, _, job = candidate()["items"]
        pod = job["spec"]["template"]["spec"]
        [container] = pod["containers"]
        self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])
        self.assertEqual(container["securityContext"]["capabilities"], {"drop": ["ALL"]})
        env = {item["name"]: item for item in container["env"]}
        for key, value in (
            ("PGHOST", HOST),
            ("PGHOSTADDR", IP),
            ("PGDATABASE", "gvmd"),
            ("PGUSER", "gvmd_runtime"),
            ("PGSSLMODE", "verify-full"),
            ("PGGSSENCMODE", "disable"),
            ("PGSSLROOTCERT", "/pg-ca/ca.crt"),
        ):
            self.assertEqual(env[key]["value"], value)
        self.assertIn("default_transaction_read_only=on", env["PGOPTIONS"]["value"])
        self.assertEqual(env["PGPASSWORD"]["valueFrom"]["secretKeyRef"], {"name": "ctem-gvmd-db", "key": "password"})
        self.assertNotIn("value", env["PGPASSWORD"])
        self.assertTrue(all(mount["readOnly"] for mount in container["volumeMounts"]))
        self.assertFalse(any("hostPath" in volume for volume in pod["volumes"]))
        command = container["args"][0]
        self.assertIn("pg_stat_ssl", command)
        self.assertIn("SQL_CONTRACT_PASS", command)
        self.assertIn("SHARED_CLUSTER_DBA_ACCEPTED", command)
        self.assertIn("2>/dev/null", command)
        self.assertTrue(shlex.split(command))

    def test_tls_wrapper_requires_both_observed_tls_and_sql_pass(self):
        # Exercise the fixed shell logic without connecting to any database.
        wrapper = RENDERER["WRAPPER"]
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "psql"
            for output, status, expected in (
                ("t\nSQL_CONTRACT_PASS", 0, 0),
                ("f\nSQL_CONTRACT_PASS", 0, 3),
                ("t\nSQL_CONTRACT_REFUSED", 0, 3),
                ("private error", 1, 3),
            ):
                fake.write_text(f"#!/bin/sh\nprintf '%s\\n' {shlex.quote(output)}\nexit {status}\n")
                fake.chmod(0o700)
                with self.subTest(output=output):
                    result = subprocess.run(  # noqa: S603 - fixed wrapper and controlled fixture executable
                        ["/bin/sh", "-ec", wrapper],
                        env={"PATH": f"{folder}:/usr/bin:/bin"},
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertNotIn("private error", result.stdout)
                    self.assertIn("SHARED_CLUSTER_DBA_ACCEPTED" if expected == 0 else "REFUSED", result.stdout)

    def test_bad_endpoint_run_and_review_ref_refused(self):
        for changes in (
            {"host": "https://db.example.invalid"},
            {"host": "192.168.10.20"},
            {"host": "db.example.invalid\n"},
            {"address": "8.8.8.8"},
            {"address": "192.168.10.20/24"},
            {"address": "::1"},
            {"run_id": "../run"},
            {"review": "secret=abc"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                candidate(**changes)

    def test_check_does_not_echo_private_endpoint_or_render_objects(self):
        args = ["render-gvm-db-preflight-job.py", "--check", "--db-host", HOST, "--db-ip", IP, "--run-id", RUN, "--review-ref", "review-1"]
        out = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(out):
            self.assertEqual(RENDERER["main"](), 0)
        self.assertIn("SUSPENDED; RUNTIME_NOT_RUN", out.getvalue())
        self.assertNotIn(HOST, out.getvalue())
        self.assertNotIn(IP, out.getvalue())
        self.assertNotIn("Job", out.getvalue())

    def test_renderer_reuses_same_postgres_image_and_no_raw_secrets(self):
        manifest = json.dumps(candidate())
        self.assertIn(RENDERER["IMAGE"], manifest)
        self.assertIn("docker.io/library/postgres:18.7-trixie@sha256:", RENDERER["IMAGE"])
        self.assertNotIn("privileged", manifest)
        self.assertNotIn("hostPath", manifest)


if __name__ == "__main__":
    unittest.main()
