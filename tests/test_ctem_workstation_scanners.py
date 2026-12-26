"""Offline placement, staging scope, privacy and osquery pack contracts."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import runpy
import sqlite3
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts/security"
WAPITI = runpy.run_path(str(SCRIPT_PATH / "render-ctem-wapiti-job.py"))
with patch.object(sys, "path", [str(SCRIPT_PATH), *sys.path]):
    ZEEK = runpy.run_path(str(SCRIPT_PATH / "summarize-zeek-lab.py"))
BASE = ROOT / "kubernetes/ctem-scanners/base.json"
PACK = ROOT / "config/security/ctem/osquery-ubuntu-counts.pack.json"
IMAGE = "registry.example.invalid/security/wapiti:reviewed@sha256:" + "a" * 64
RUN = "manual-" + "a" * 32
LAB = "lab-20261226T120000Z-abcdef01"
TARGET = "https://staging.example.invalid/check/"
IP = "192.168.10.20"


def candidate(**changes):
    values = {"image": IMAGE, "target": TARGET, "address": IP, "run_id": RUN, "review": "change-1"}
    values.update(changes)
    return WAPITI["render"](**values)


def create_log(path: Path, contents: str) -> None:
    with path.open("x", encoding="utf-8") as handle:
        os.fchmod(handle.fileno(), 0o600)
        handle.write(contents)


class WorkstationScannerContracts(unittest.TestCase):
    def test_namespace_never_starts_any_scanner(self):
        manifest = json.loads(BASE.read_text(encoding="utf-8"))
        self.assertEqual(manifest["kind"], "List")
        objects = {item["kind"]: item for item in manifest["items"]}
        self.assertEqual(set(objects), {"Namespace", "ServiceAccount", "ResourceQuota", "NetworkPolicy"})
        self.assertEqual(objects["Namespace"]["metadata"]["labels"]["pod-security.kubernetes.io/enforce"], "restricted")
        self.assertFalse(objects["ServiceAccount"]["automountServiceAccountToken"])
        policy = objects["NetworkPolicy"]["spec"]
        self.assertEqual(policy, {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]})

    def test_quota_serializes_jobs_and_refuses_controllers_and_gpu(self):
        manifest = json.loads(BASE.read_text(encoding="utf-8"))
        quota = next(item["spec"]["hard"] for item in manifest["items"] if item["kind"] == "ResourceQuota")
        self.assertEqual(quota["pods"], "1")
        self.assertEqual(quota["count/jobs.batch"], "1")
        for resource in ("count/cronjobs.batch", "count/deployments.apps", "count/statefulsets.apps", "count/daemonsets.apps", "count/services", "requests.nvidia.com/gpu"):
            self.assertEqual(quota[resource], "0", resource)
        self.assertEqual(quota["limits.memory"], "3Gi")
        self.assertEqual(quota["limits.cpu"], "2")

    def test_wapiti_is_suspended_restricted_and_does_not_fallback_to_nas(self):
        policy, job = candidate()["items"]
        spec = job["spec"]
        self.assertTrue(spec["suspend"])
        self.assertEqual((spec["parallelism"], spec["completions"], spec["backoffLimit"]), (1, 1, 0))
        self.assertEqual(spec["activeDeadlineSeconds"], 300)
        self.assertNotIn("ttlSecondsAfterFinished", spec)
        pod = spec["template"]["spec"]
        self.assertEqual(pod["nodeSelector"], {"kubernetes.io/hostname": "taloswkws", "nabla-andrieu.node-restriction.kubernetes.io/ctem-scanners": "true"})
        for key in ("nodeName", "hostNetwork", "hostPID", "hostIPC", "tolerations"):
            self.assertNotIn(key, pod)
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertFalse(pod["enableServiceLinks"])
        self.assertTrue(pod["securityContext"]["runAsNonRoot"])
        [container] = pod["containers"]
        self.assertEqual(container["image"], IMAGE)
        self.assertEqual(container["resources"]["limits"]["memory"], "1Gi")
        self.assertEqual(container["securityContext"]["capabilities"], {"drop": ["ALL"]})
        self.assertFalse(container["securityContext"]["allowPrivilegeEscalation"])
        self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])
        self.assertEqual(policy["spec"]["podSelector"]["matchLabels"], spec["template"]["metadata"]["labels"])

    def test_egress_is_one_endpoint_no_dns_no_ingress(self):
        policy, job = candidate()["items"]
        self.assertEqual(policy["spec"]["policyTypes"], ["Egress"])
        self.assertEqual(policy["spec"]["egress"], [{"to": [{"ipBlock": {"cidr": f"{IP}/32"}}], "ports": [{"protocol": "TCP", "port": 443}]}])
        self.assertEqual(job["spec"]["template"]["spec"]["hostAliases"], [{"ip": IP, "hostnames": ["staging.example.invalid"]}])
        alternate = candidate(target="https://staging.example.invalid:8443/check/")["items"][0]
        self.assertEqual(alternate["spec"]["egress"][0]["ports"], [{"protocol": "TCP", "port": 8443}])

    def test_only_bounded_modules_and_private_xml_no_credentials_or_public_upload(self):
        _, job = candidate()["items"]
        pod = job["spec"]["template"]["spec"]
        [container] = pod["containers"]
        args = container["args"]
        for flag, value in (
            ("-m", "http_headers,cookieflags"),
            ("--scope", "url"),
            ("--verify-ssl", "1"),
            ("--max-scan-time", "180"),
            ("--tasks", "1"),
            ("-f", "xml"),
            ("-o", "/reports/wapiti.xml"),
        ):
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertIn("--no-bugreport", args)
        self.assertNotIn("--update", args)
        self.assertIn('exec "$@" > /reports/scanner.log 2>&1', args[0])
        self.assertIn("umask 077", args[0])
        self.assertIn('[ -z "$contents" ]', args[0])
        self.assertEqual(pod["volumes"][1], {"name": "reports", "persistentVolumeClaim": {"claimName": "ctem-scanner-reports", "readOnly": False}})
        self.assertEqual(container["volumeMounts"][1]["subPath"], RUN)
        self.assertEqual(pod["volumes"][0]["emptyDir"]["sizeLimit"], "512Mi")
        self.assertFalse(any("hostPath" in volume for volume in pod["volumes"]))

    def test_bad_scope_ip_digest_run_and_review_are_refused(self):
        for value in (
            "http://staging.example.invalid/",
            "https://user:password@staging.example.invalid/",
            "https://staging.example.invalid/?token=value",
            "https://staging.example.invalid/#fragment",
            "https://staging.example.invalid/../admin",
            "https://staging.example.invalid//admin",
            "https://staging.example.invalid:0/",
            "https://staging.example.invalid:99999/",
            "https://192.168.10.20/",
            "https://staging.example.invalid/%2e%2e",
            "https://staging.example.invalid/\n",
        ):
            with self.subTest(target=value), self.assertRaises(ValueError):
                candidate(target=value)
        for value in ("8.8.8.8", "127.0.0.1", "169.254.169.254", "192.168.10.0/24", "::1", "100.64.0.1"):
            with self.subTest(address=value), self.assertRaises(ValueError):
                candidate(address=value)
        for values in ({"image": "wapiti:latest"}, {"image": IMAGE.replace("a" * 64, "a")}, {"run_id": "../run"}, {"review": "url=https://secret.invalid"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                candidate(**values)

    def test_pg_gvm_preflight_is_read_only_and_checks_settable_superusers(self):
        source = (ROOT / "config/security/ctem/pg-gvm-preflight.sql").read_text(encoding="utf-8")
        sql = " ".join(line.strip() for line in source.splitlines() if not line.lstrip().startswith("--"))
        statements = [stmt.strip() for stmt in sql.split(";") if stmt.strip()]
        self.assertEqual(statements[0], "BEGIN READ ONLY")
        self.assertEqual(statements[-1], "ROLLBACK")
        self.assertEqual(len(statements), 5)
        self.assertTrue(all(stmt.startswith("SELECT") for stmt in statements[1:-1]))
        self.assertIn("pg_gvm_installed_version", sql)
        self.assertIn("current_user = session_user", sql)
        self.assertIn("pg_has_role(current_user, oid, 'SET')", sql)
        self.assertIn("settable_superusers", sql)

    def test_check_does_not_log_target_or_render_a_job(self):
        args = ["render-ctem-wapiti-job.py", "--check", "--image", IMAGE, "--target", TARGET, "--target-ip", IP, "--run-id", RUN, "--review-ref", "change-1"]
        stream = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(stream):
            self.assertEqual(WAPITI["main"](), 0)
        self.assertIn("SUSPENDED; RUNTIME_NOT_RUN", stream.getvalue())
        self.assertNotIn(TARGET, stream.getvalue())
        self.assertNotIn(IP, stream.getvalue())


class ZeekAndOsqueryContracts(unittest.TestCase):
    def test_zeek_counts_only_distinguish_missing_and_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            create_log(root / "conn.log", '{"ts":1,"id.orig_h":"192.168.1.1","uid":"secret-uid"}\n{"ts":2}\n')
            create_log(root / "http.log", "")
            report = ZEEK["summarize"](root, LAB)
            self.assertEqual(report["records"], {"connections": 2, "dns": None, "http": 0, "tls": None})
            self.assertIsNone(report["dropped"])
            self.assertEqual(report["status"], "UNQUALIFIED")
            self.assertNotIn("192.168.1.1", json.dumps(report))
            self.assertNotIn("secret-uid", json.dumps(report))

    def test_zeek_refuses_bad_records_public_files_links_and_oversize(self):
        for data in ('{"ts":1,"ts":2}', '{"ts":NaN}', "[1]", '{"id":"missing-timestamp"}', '{"ts":true}', "not-json"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                ZEEK["count_records"](data.encode())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "conn.log"
            create_log(path, '{"ts":1}\n')
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                ZEEK["summarize"](root, LAB)
            path.unlink()
            target = root / "target"
            create_log(target, '{"ts":1}\n')
            path.symlink_to(target)
            with self.assertRaises(OSError):
                ZEEK["summarize"](root, LAB)
            path.unlink()
            create_log(path, "x" * (ZEEK["MAX_LOG"] + 1))
            with self.assertRaises(ValueError):
                ZEEK["summarize"](root, LAB)

    def test_zeek_writes_owner_only_aggregate_and_refuses_replace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            create_log(root / "conn.log", '{"ts":1,"uid":"private-synthetic"}\n')
            out = root / "counts.json"
            args = ["summarize-zeek-lab.py", "--logs", folder, "--run-id", LAB, "--output", str(out)]
            stdout = io.StringIO()
            with patch.object(sys, "argv", args), redirect_stdout(stdout):
                self.assertEqual(ZEEK["main"](), 0)
                self.assertEqual(ZEEK["main"](), 2)
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
            self.assertNotIn("private-synthetic", out.read_text(encoding="utf-8"))
            self.assertNotIn("private-synthetic", stdout.getvalue())
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["status"], "UNQUALIFIED")

    def test_osquery_pack_only_returns_counts_from_synthetic_sqlite_tables(self):
        pack = json.loads(PACK.read_text(encoding="utf-8"))
        self.assertEqual(pack["platform"], "linux")
        self.assertEqual(pack["discovery"], ["SELECT 1 FROM os_version WHERE name LIKE 'Ubuntu%'"])
        with sqlite3.connect(":memory:") as db:
            db.executescript("""
                CREATE TABLE processes (name TEXT);
                CREATE TABLE listening_ports (port INTEGER);
                CREATE TABLE users (uid INTEGER, username TEXT);
                CREATE TABLE deb_packages (name TEXT);
                INSERT INTO processes VALUES ('synthetic-process');
                INSERT INTO listening_ports VALUES (443),(0);
                INSERT INTO users VALUES (0,'synthetic-root'),(1000,'synthetic-user');
                INSERT INTO deb_packages VALUES ('synthetic-package');
            """)
            for name, cfg in pack["queries"].items():
                with self.subTest(query=name):
                    self.assertGreaterEqual(cfg["interval"], 600)
                    self.assertTrue(cfg["snapshot"])
                    cursor = db.execute(cfg["query"])  # SQL syntax and shape only; not osquery runtime acceptance.
                    self.assertEqual([column[0] for column in cursor.description], ["count"])
                    self.assertEqual(cursor.fetchall(), [(1,)])


if __name__ == "__main__":
    unittest.main()
