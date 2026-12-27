"""Offline Talos Amass candidate and cooperative fence contracts."""

import fcntl
import json
import multiprocessing
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/security"
FENCE = runpy.run_path(str(SCRIPTS / "ctem_amass_fence.py"))
RENDERER = runpy.run_path(str(SCRIPTS / "render-ctem-amass-job.py"))
RUNNER = runpy.run_path(str(SCRIPTS / "run-amass-inventory.py"))
IMAGE = "registry.example.invalid/security/amass@sha256:" + "a" * 64
REVISION = "b" * 40
RUN = "manual-" + "c" * 32


def candidate(**changes):
    values = {"image": IMAGE, "run_id": RUN, "review": "review-1", "revision": REVISION}
    return RENDERER["render"](**(values | changes))


def write_fixture(path: Path, content: bytes, mode: int):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        os.fchmod(stream.fileno(), mode)
        stream.write(content)


def competing_process(path: Path, result):
    fd = os.open(path, os.O_RDWR)
    try:
        try:
            fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            result.send("busy")
        else:
            result.send("acquired")
    finally:
        os.close(fd)
        result.close()


class AmassFenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.directory.chmod(0o750)
        self.lock = self.directory / "lock"
        self.state = self.directory / "producer"
        write_fixture(self.lock, b"", 0o660)
        write_fixture(self.state, b"workstation\n", 0o440)
        # Production still requires root:10001; fixtures run unprivileged in CI.
        identities = patch.dict(FENCE["acquire"].__globals__, OWNER_UID=os.getuid(), FENCE_GID=os.getgid())
        identities.start()
        self.addCleanup(identities.stop)

    def competing_result(self):
        # POSIX record locks are process-owned; a second open in the same
        # process would NOT test contention. Use a separate process.
        ctx = multiprocessing.get_context("fork")
        receiver, sender = ctx.Pipe(duplex=False)
        process = ctx.Process(target=competing_process, args=(self.lock, sender))
        process.start()
        sender.close()
        try:
            self.assertTrue(receiver.poll(5), "competing process did not finish")
            return receiver.recv()
        finally:
            receiver.close()
            process.join(5)
            if process.is_alive():
                process.kill()
                process.join()
            process.close()

    def test_selected_producer_holds_lock_and_other_attempt_is_refused(self):
        acquired = FENCE["acquire"](self.directory, "workstation")
        try:
            self.assertEqual(self.competing_result(), "busy")
        finally:
            os.close(acquired)
        self.assertEqual(self.competing_result(), "acquired")
        with self.assertRaises(ValueError):
            FENCE["acquire"](self.directory, "truenas")

    def test_nas_parent_holds_same_posix_lock(self):
        self.state.unlink()
        write_fixture(self.state, b"truenas\n", 0o440)
        acquired = FENCE["acquire"](self.directory, "truenas")
        try:
            self.assertEqual(self.competing_result(), "busy")
        finally:
            os.close(acquired)
        self.assertEqual(self.competing_result(), "acquired")

    def test_guard_holds_lock_during_fixed_worker_and_releases_on_exit(self):
        self.state.unlink()
        write_fixture(self.state, b"truenas\n", 0o440)

        def fake_worker(command, *, check, pass_fds):
            self.assertEqual(self.competing_result(), "busy")
            self.assertEqual(command[0], "/bin/bash")
            self.assertTrue(command[1].endswith("/run-ctem-amass-truenas-worker.sh"))
            self.assertFalse(check)
            self.assertEqual(pass_fds, (9,))
            return Mock(returncode=3)

        with patch("sys.argv", ["ctem_amass_fence.py", "--directory", str(self.directory)]):
            with patch.object(FENCE["subprocess"], "run", side_effect=fake_worker):
                self.assertEqual(FENCE["main"](), 3)
        self.assertEqual(self.competing_result(), "acquired")

    def test_refuses_missing_blocked_unsafe_or_unexpected_state(self):
        for state in (b"blocked\n", b"workstation\ntruenas\n", b"workstation", b""):
            self.state.unlink()
            write_fixture(self.state, state, 0o440)
            with self.subTest(state=state), self.assertRaises(ValueError):
                FENCE["acquire"](self.directory, "workstation")
        self.state.unlink()
        with self.assertRaises(FileNotFoundError):
            FENCE["acquire"](self.directory, "workstation")
        write_fixture(self.state, b"workstation\n", 0o644)
        with self.assertRaises(ValueError):
            FENCE["acquire"](self.directory, "workstation")

    def test_refuses_symlink_and_hardlink(self):
        self.lock.unlink()
        other = self.directory / "other"
        write_fixture(other, b"", 0o660)
        self.lock.symlink_to(other)
        with self.assertRaises(OSError):
            FENCE["acquire"](self.directory, "workstation")
        self.lock.unlink()
        os.link(other, self.lock)
        with self.assertRaises(ValueError):
            FENCE["acquire"](self.directory, "workstation")

    def test_true_nas_fence_is_checked_under_existing_lock_before_docker(self):
        shell = (SCRIPTS / "run-ctem-amass-truenas.sh").read_text()
        self.assertIn(".producer-fence-required", shell)
        guard = (SCRIPTS / "ctem_amass_fence.py").read_text()
        worker = (SCRIPTS / "run-ctem-amass-truenas-worker.sh").read_text()
        self.assertLess(shell.index("flock -n 9"), shell.index("ctem_amass_fence.py"))
        self.assertIn("run-ctem-amass-truenas-worker.sh", guard)
        self.assertIn("pass_fds=(9,)", guard)
        self.assertIn("flock -n 9", worker)
        self.assertIn("timeout 14m docker compose", worker)
        self.assertIn("fcntl.lockf", guard)


class AmassCandidateTests(unittest.TestCase):
    def test_candidate_only_suspended_job_no_egress_or_other_objects(self):
        job = candidate()
        self.assertEqual(job["kind"], "Job")
        spec = job["spec"]
        self.assertTrue(spec["suspend"])
        self.assertEqual((spec["parallelism"], spec["completions"], spec["backoffLimit"]), (1, 1, 0))
        self.assertEqual(spec["activeDeadlineSeconds"], 600)
        pod = spec["template"]["spec"]
        self.assertEqual(pod["nodeSelector"], RENDERER["NODE_SELECTOR"])
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertEqual(pod["securityContext"]["runAsUser"], 10001)
        self.assertNotIn("hostNetwork", pod)
        self.assertNotIn("tolerations", pod)
        [container] = pod["containers"]
        self.assertEqual(container["image"], IMAGE)
        self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])
        self.assertEqual(container["securityContext"]["capabilities"], {"drop": ["ALL"]})
        self.assertEqual(container["resources"]["limits"]["memory"], "2Gi")
        self.assertEqual(container["args"][container["args"].index("--mode") + 1], "passive")
        self.assertNotIn("--active", container["args"])
        self.assertNotIn("--target", container["args"])
        self.assertIn("BLOCKED_PENDING_REVIEW", json.dumps(job))

    def test_existing_private_storage_and_database_refs_only(self):
        pod = candidate()["spec"]["template"]["spec"]
        volumes = {volume["name"]: volume for volume in pod["volumes"]}
        self.assertEqual(volumes["reports"]["persistentVolumeClaim"]["claimName"], "ctem-scanner-reports")
        self.assertEqual(volumes["fence"]["persistentVolumeClaim"]["claimName"], "ctem-amass-fence")
        self.assertFalse(any("hostPath" in volume for volume in volumes.values()))
        [container] = pod["containers"]
        mounts = {mount["name"]: mount for mount in container["volumeMounts"]}
        self.assertEqual(mounts["reports"]["subPath"], RUN)
        self.assertTrue(mounts["pg-ca"]["readOnly"])
        self.assertEqual(mounts["fence"]["mountPath"], "/fence")
        env = {row["name"]: row for row in container["env"]}
        self.assertEqual(env["PGSSLMODE"]["value"], "verify-full")
        self.assertEqual(env["PGSSLROOTCERT"]["value"], env["AMASS_PG_CA"]["value"])
        self.assertEqual(env["AMASS_DB_NAME"]["value"], "assetdb")
        self.assertEqual(env["AMASS_DB_USER"]["value"], "amass")
        self.assertEqual(env["AMASS_DB_PORT"]["value"], "5432")
        self.assertEqual(env["AMASS_DB_PASSWORD"]["valueFrom"]["secretKeyRef"], {"name": "ctem-amass-db", "key": "password"})
        self.assertNotIn("value", env["AMASS_DB_PASSWORD"])
        self.assertEqual(env["NABLA_SCAN_RUN_ID"]["value"], RUN)
        self.assertEqual(env["GITHUB_SHA"]["value"], REVISION)

    def test_reject_mutable_image_and_invalid_provenance(self):
        for changes in ({"image": "amass:latest"}, {"run_id": "../run"}, {"review": "secret=abc"}, {"revision": "master"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                candidate(**changes)

    def test_workstation_runner_refuses_absent_fence_before_inventory(self):
        with patch.dict(os.environ, {"CTEM_RUNTIME": "talos-workstation"}, clear=True):
            with patch.object(RUNNER["runpy"], "run_path", return_value={"acquire": Mock(side_effect=FileNotFoundError), "WORKER_FENCE": Path("/missing")}):
                self.assertEqual(RUNNER["main"](), 75)

    def test_workstation_refuses_nondedicated_database_role(self):
        with tempfile.TemporaryDirectory() as folder:
            ca = Path(folder) / "ca.crt"
            ca.write_text("synthetic CA")
            env = {
                "CTEM_RUNTIME": "talos-workstation",
                "AMASS_DB_USER": "another_role",
                "AMASS_DB_PASSWORD": "fixture",
                "AMASS_DB_HOST": "db.example.invalid",
                "AMASS_DB_NAME": "assetdb",
                "AMASS_PG_CA": str(ca),
            }
            with self.assertRaises(ValueError):
                RUNNER["postgres_config"](env, Path(folder))

    def test_workstation_passive_refuses_ephemeral_database_before_launch(self):
        with patch.dict(os.environ, {"CTEM_RUNTIME": "talos-workstation"}, clear=True):
            with patch.dict(RUNNER["discover"].__globals__, port_in_use=lambda: False):
                self.assertEqual(RUNNER["discover"](Path("/not-a-binary"), ["example.invalid"]), ([], 0, "POSTGRES_CONFIGURATION_REQUIRED"))


if __name__ == "__main__":
    unittest.main()
