"""Offline four-repository DefectDojo collector, GitHub App and Cron contracts."""

from __future__ import annotations

from hashlib import sha256
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SECURITY = ROOT / "scripts/security"
sys.path.insert(0, str(SECURITY))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SECURITY / file)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


producer = load("compose_trivy_export", "export-defectdojo-compose-trivy.py")
collector = load("compose_trivy_poll", "poll-defectdojo-gh-artifacts.py")
launcher = load("nabla_cron", "run-nabla-github-app-cron.py")
vault = load("nabla_app_vault", "sync-nabla-github-app-vaultwarden.py")


class AllRepositoriesContracts(unittest.TestCase):
    def test_all_four_repositories_are_mapped_to_single_collector(self):
        configured = {s["repository"] for s in collector.SOURCES.values()}
        self.assertEqual(configured, {
            "AlbanAndrieu/nabla-compose",
            "AlbanAndrieu/fastapi-sample",
            "AlbanAndrieu/nabla-site-alban",
            "AlbanAndrieu/nabla-site-bababou",
        })
        self.assertEqual(collector.SOURCES["compose"]["workflow_files"]["trivy"], "defectdojo-compose-handoff.yml")

    def test_scanner_sanitizes_secrets_and_metadata_from_all_rows(self):
        raw = {
            "ArtifactName": "/tmp/private/home",
            "Results": [{
                "Target": "apps/service/package-lock.json",
                "Class": "lang-pkgs",
                "Type": "npm",
                "Secrets": [{"value": "VERY_PRIVATE"}],
                "Vulnerabilities": [
                    {"VulnerabilityID": "CVE-2026-1111", "PkgName": "demo",
                     "InstalledVersion": "1.0.0", "Severity": "HIGH",
                     "Description": "VERY_PRIVATE"},
                    {"VulnerabilityID": "CVE-2026-2222", "PkgName": "demo",
                     "Severity": "MEDIUM"},
                ],
            }],
        }
        saved = producer.sanitize(raw)
        self.assertNotIn("VERY_PRIVATE", json.dumps(saved))
        self.assertEqual(saved["Results"][0]["Target"], "package-lock.json")
        self.assertEqual(len(saved["Results"][0]["Vulnerabilities"]), 1)

    def test_scanner_keeps_trivy_multi_branch_fixed_version(self):
        row = {"Target": "package-lock.json", "Class": "lang-pkgs", "Type": "npm",
               "Vulnerabilities": [{"VulnerabilityID": "CVE-2026-3333", "PkgName": "demo",
                                    "InstalledVersion": "6.0.0", "Severity": "HIGH",
                                    "FixedVersion": "6.24.0, 7.24.0"}]}
        saved = producer.sanitize({"Results": [row]})
        self.assertEqual(saved["Results"][0]["Vulnerabilities"][0]["FixedVersion"], "6.24.0, 7.24.0")
        for unsafe in ("6.24.0, <script>", "6.24.0,7.24.0 ", "6.24.0, ", "6.24.0 7.24.0"):
            row["Vulnerabilities"][0]["FixedVersion"] = unsafe
            with self.assertRaises(ValueError, msg=unsafe):
                producer.sanitize({"Results": [row]})
        row["Vulnerabilities"][0]["FixedVersion"] = "6.24.0"
        row["Vulnerabilities"][0]["PkgName"] = "demo, other"
        with self.assertRaises(ValueError):
            producer.sanitize({"Results": [row]})

    def test_producer_manifest_proves_source_sha_and_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            location = Path(tmp)
            raw, report, manifest = (
                location / "raw.json", location / "report.json",
                location / "manifest.json",
            )
            raw.write_text(json.dumps({
                "Results": [{
                    "Target": "uv.lock",
                    "Class": "lang-pkgs",
                    "Type": "python-pkg",
                    "Vulnerabilities": [{
                        "VulnerabilityID": "GHSA-fixture", "PkgName": "demo",
                        "Severity": "CRITICAL",
                    }],
                }],
            }))
            sha = "f" * 40
            producer.produce(raw, report, manifest, sha)
            info = json.loads(manifest.read_text())
            self.assertEqual(info["revision"], sha)
            self.assertEqual(info["report_sha256"], sha256(report.read_bytes()).hexdigest())
            self.assertTrue(collector.validate_compose_handoff({"head_sha": sha}, manifest.read_bytes(), report.read_bytes()))
            tampered = json.loads(report.read_text())
            tampered["Results"][0]["Secrets"] = [{"value": "stolen"}]
            with self.assertRaises(SystemExit):
                collector.validate_compose_handoff({"head_sha": sha}, manifest.read_bytes(), json.dumps(tampered).encode())

    def test_private_create_survives_inherited_acl_mode(self):
        real_open = collector.os.open

        def inheriting_open(path, flags, mode=0o777):
            fd = real_open(path, flags, mode)
            collector.os.chmod(path, 0o770)  # NFSv4 aclinherit=passthrough
            return fd

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.json"
            with mock.patch.object(collector.os, "open", side_effect=inheriting_open):
                fd = collector._private_create(target)
            collector.os.close(fd)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                collector._private_create(target)
        source = (SECURITY / "poll-defectdojo-gh-artifacts.py").read_text()
        self.assertEqual(source.count("0o600)"), 2)  # helper open + fchmod only

    def test_compose_stage_rejects_wrong_zip_members(self):
        run = {
            "id": 13, "name": "Source SCA Critical Gate", "head_branch": "master",
            "conclusion": "success", "status": "completed", "event": "schedule",
            "head_sha": "c" * 40,
        }
        metadata = {
            "artifacts": [{
                "id": 19, "name": "defectdojo-compose-trivy-" + run["head_sha"],
                "expired": False, "size_in_bytes": 99,
            }],
        }
        memory = BytesIO()
        with ZipFile(memory, "w") as zipped:
            zipped.writestr("extra.txt", "private")
        with (
            mock.patch.object(collector, "metadata", side_effect=[run, metadata]),
            mock.patch.object(collector, "api", return_value=memory.getvalue()),
        ):
            with self.assertRaises(SystemExit):
                collector.stage_compose_handoff("read-token", 13)

    def test_isolated_import_engagement_and_inbox_per_source(self):
        cases = {
            "compose": (
                "DEFECTDOJO_COMPOSE_ENGAGEMENT_ID",
                "/mnt/cpool/defectdojo/imports/nabla-compose/compose-13-trivy.json",
                "nabla-compose",
            ),
            "fastapi-sample": (
                "DEFECTDOJO_FASTAPI_SAMPLE_ENGAGEMENT_ID",
                "/mnt/cpool/defectdojo/imports/fastapi-sample/fastapi-13-trivy.json",
                "fastapi-sample-image",
            ),
            "bababou": (
                "DEFECTDOJO_SITE_BABABOU_ENGAGEMENT_ID",
                "/mnt/cpool/defectdojo/imports/site-bababou/site-bababou-13-zap.xml",
                "nabla-site-bababou",
            ),
        }
        for source, (env_name, expected_path, service) in cases.items():
            kind = "zap" if source == "bababou" else "trivy"
            with (
                self.subTest(source=source),
                mock.patch.dict("os.environ", {
                    "DEFECTDOJO_IMPORT_APPROVED": "YES",
                    env_name: "12",
                }, clear=True),
                mock.patch.object(collector.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
            ):
                collector.import_report(kind, 13, source=source)
                args = run.call_args.args[0]
                self.assertEqual(args[-1], expected_path)
                self.assertEqual(run.call_args.kwargs["env"]["DEFECTDOJO_SERVICE_ID"], service)
                self.assertEqual(run.call_args.kwargs["env"]["DEFECTDOJO_ENGAGEMENT_ID"], "12")

    def test_vaultwarden_bootstrap_and_cron_check_are_offline(self):
        with mock.patch.object(sys, "argv", ["vault", "--check"]):
            self.assertEqual(vault.main(), 0)
        with mock.patch.object(sys, "argv", ["cron", "--check"]):
            self.assertEqual(launcher.main(), 0)

    def test_cron_env_refuses_unlisted_keys_and_exposure(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            env = directory / ".env.secrets"
            config = directory / "github-app.json"
            key = directory / "github-app-private-key.pem"
            config.write_text("{}")
            key.write_text("fixture-only")
            env.write_text(
                f"GITHUB_APP_CONFIG_FILE={config}\n"
                f"GITHUB_APP_PRIVATE_KEY_FILE={key}\n"
                "DEFECTDOJO_FASTAPI_PULL_APPROVED=YES\n"
                "GITHUB_APP_PRIVATE_KEY_B64=not-allowed\n"
            )
            with (
                mock.patch.object(launcher, "APP", directory),
                mock.patch.object(launcher, "ENV", env),
                mock.patch.object(launcher, "CONFIG", config),
                mock.patch.object(launcher, "PEM", key),
                mock.patch.object(launcher, "verify_private"),
                mock.patch.object(launcher.os, "geteuid", return_value=0),
            ):
                with self.assertRaises(ValueError):
                    launcher.references()

    def _runtime(self, directory: Path, extra: str = "") -> mock._patch:
        env = directory / ".env.secrets"
        config = directory / "github-app.json"
        key = directory / "github-app-private-key.pem"
        config.write_text("{}")
        key.write_text("fixture-only")
        env.write_text(
            f"GITHUB_APP_CONFIG_FILE={config}\n"
            f"GITHUB_APP_PRIVATE_KEY_FILE={key}\n"
            "DEFECTDOJO_FASTAPI_PULL_APPROVED=YES\n" + extra
        )
        return mock.patch.multiple(launcher, APP=directory, ENV=env, CONFIG=config, PEM=key,
                                   verify_private=mock.DEFAULT)

    def test_cron_env_keeps_legacy_file_and_accepts_only_yes_no_import_approvals(self):
        cases = {
            "": True,
            "DEFECTDOJO_IMPORT_APPROVED=YES\nDEFECTDOJO_FASTAPI_IMPORT_APPROVED=NO\n": True,
            "DEFECTDOJO_IMPORT_APPROVED=MAYBE\n": False,
            "DEFECTDOJO_IMPORT_APPROVED=YES\nDEFECTDOJO_IMPORT_APPROVED=YES\n": False,
        }
        for extra, accepted in cases.items():
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp, \
                    self._runtime(Path(tmp), extra), \
                    mock.patch.object(launcher.os, "geteuid", return_value=0):
                if accepted:
                    self.assertIn("GITHUB_APP_CONFIG_FILE", launcher.references())
                else:
                    with self.assertRaises(ValueError):
                        launcher.references()

    def test_versioned_engagements_cover_the_four_sources_without_secrets(self):
        versioned = ROOT / "config/security/defectdojo-collector-engagements.json"
        env = launcher.engagement_env(versioned)
        self.assertEqual(env["DEFECTDOJO_SITE_ALBAN_ENGAGEMENT_ID"], "5")
        self.assertEqual(env["DEFECTDOJO_SITE_ALBAN_PRODUCT_NAME"], "nabla-site-alban")
        self.assertEqual({k.split("_ENGAGEMENT_ID")[0] for k in env if k.endswith("_ENGAGEMENT_ID")},
                         {f"DEFECTDOJO_{p}" for p in launcher.PREFIX.values()})
        bad = json.loads(versioned.read_text(encoding="utf-8"))
        for label, mutate in {
            "source absente": lambda d: d["sources"].pop("compose"),
            "identifiant booléen": lambda d: d["sources"]["alban"].update(engagementId=True),
            "nom injecté": lambda d: d["sources"]["alban"].update(engagement="x$(id)"),
        }.items():
            data = json.loads(json.dumps(bad))
            mutate(data)
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "engagements.json"
                path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    launcher.engagement_env(path)

    def test_cron_imports_only_with_the_root_only_approval(self):
        app = mock.Mock(ALLOWED_REPOSITORIES=frozenset())
        for approved, mode in (("YES", "--pull-and-import"), ("NO", "--pull")):
            refs = {"DEFECTDOJO_FASTAPI_PULL_APPROVED": "YES", "DEFECTDOJO_IMPORT_APPROVED": approved}
            with self.subTest(approved=approved), tempfile.TemporaryDirectory() as tmp, \
                    mock.patch.dict(sys.modules, {"github_app_auth": app}), \
                    mock.patch.dict(launcher.os.environ, {"DEFECTDOJO_IMPORT_APPROVED": "YES"}, clear=True), \
                    mock.patch.object(launcher, "references", return_value=refs), \
                    mock.patch.object(launcher, "engagement_env", return_value={"DEFECTDOJO_COMPOSE_ENGAGEMENT_ID": "1"}), \
                    mock.patch.object(launcher.subprocess, "run", return_value=mock.Mock(returncode=0)) as run, \
                    mock.patch.object(sys, "argv", ["cron", "--run"]):
                root = Path(tmp) / "nabla-compose/scripts/security"
                root.mkdir(parents=True)
                (root / "poll.py").write_text("")
                (root / "refresh.py").write_text("")
                with mock.patch.multiple(launcher, POLL=root / "poll.py", REFRESH=root / "refresh.py"):
                    self.assertEqual(launcher.main(), 0)
                argv, env = run.call_args_list[0].args[0], run.call_args_list[0].kwargs["env"]
                self.assertEqual(argv[-1], mode)
                # L'approbation vient du fichier root-only, jamais de l'environnement hérité du cron.
                self.assertEqual(env.get("DEFECTDOJO_IMPORT_APPROVED"), "YES" if approved == "YES" else None)
                self.assertEqual("DEFECTDOJO_COMPOSE_ENGAGEMENT_ID" in env, approved == "YES")

    def test_import_names_are_per_source_and_never_inherited(self):
        with (
            mock.patch.dict("os.environ", {
                "DEFECTDOJO_IMPORT_APPROVED": "YES",
                "DEFECTDOJO_SITE_ALBAN_ENGAGEMENT_ID": "5",
                "DEFECTDOJO_SITE_ALBAN_PRODUCT_NAME": "nabla-site-alban",
                "DEFECTDOJO_SITE_ALBAN_ENGAGEMENT_NAME": "Site Alban security (master)",
                "DEFECTDOJO_PRODUCT_NAME": "nabla-compose",
            }, clear=True),
            mock.patch.object(collector.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
        ):
            collector.import_report("nuclei", 13, source="alban")
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["DEFECTDOJO_PRODUCT_NAME"], "nabla-site-alban")
        self.assertEqual(env["DEFECTDOJO_ENGAGEMENT_NAME"], "Site Alban security (master)")


if __name__ == "__main__":
    unittest.main()
