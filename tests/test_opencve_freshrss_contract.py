"""Offline regression checks for the private OpenCVE and FreshRSS handoff."""
import importlib.util
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


installer = load("installer", "scripts/workstation/install-opencve.py")
rss = load("export", "scripts/security/export-opencve-rss.py")
keys = load("keys", "scripts/truenas/register-litellm-app-keys.py")


class OpenCVEContract(unittest.TestCase):
    def test_entrypoints_are_executable_in_git_and_checkout(self):
        """Les commandes livrées restent exécutables après un clone neuf."""
        for relative in (
            "scripts/security/export-opencve-rss.py",
            "scripts/workstation/install-opencve.py",
        ):
            with self.subTest(path=relative):
                tracked = subprocess.check_output(
                    ["git", "ls-files", "--stage", "--", relative],
                    cwd=ROOT,
                    text=True,
                )
                self.assertEqual(tracked.split()[0], "100755")
                self.assertTrue(os.access(ROOT / relative, os.X_OK))

    def test_explicit_category_and_unique_urls(self):
        manifest = json.loads((ROOT / "config/freshrss/user-config.json").read_text())["users"]["nabla"]
        self.assertEqual(manifest["categoryRenames"], {"bababou": "Bababou"})
        seen = set()
        counts = {}
        for source in manifest["opml"]:
            if not source.get("reconcileCategory"):
                continue
            root = ET.parse(ROOT / source["file"]).getroot()
            self.assertEqual(root.findtext("head/title"), source["category"])
            urls = [x.get("xmlUrl") for x in root.findall(".//outline") if x.get("xmlUrl")]
            self.assertEqual(len(urls), len(set(urls)))
            self.assertFalse(seen.intersection(urls))
            seen.update(urls)
            counts[source["category"]] = len(urls)
        self.assertEqual(counts, {"Bababou": 5, "Bababou - Droit": 10, "Bababou - Parentalité": 8,
                                  "Releases": 49, "Alertes sécurité": 3})
        self.assertIn("https://git.deuxfleurs.fr/Deuxfleurs/garage/releases.rss", seen)
        self.assertIn("https://www.postgresql.org/versions.rss", seen)

    def test_pinned_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp, "Dockerfile")
            source.write_text('RUN git clone --depth 1 -b "${OPENCVE_VERSION}" --single-branch "${OPENCVE_REPOSITORY}"\n')
            self.assertIn(installer.REVISION, installer.hardened_dockerfile(source))
            source.write_text("changed upstream")
            with self.assertRaises(installer.InstallError):
                installer.hardened_dockerfile(source)

    def test_budget_and_strict_update(self):
        manifest = json.loads((ROOT / "config/litellm/app-keys.json").read_text())
        specs = manifest if isinstance(manifest, list) else manifest["keys"]
        spec = next(row for row in specs if row["alias"] == "opencve-summary")
        policy = keys.strict_policy(spec)
        self.assertEqual(policy["max_budget"], 4)
        self.assertEqual(policy["budget_duration"], "7d")
        self.assertEqual(policy["models"], ["gpt-4.1"])
        self.assertTrue(keys.strict_policy_matches(spec, policy))
        self.assertFalse(keys.strict_policy_matches(spec, dict(policy, models=["gpt-4.1", "other"])))
        self.assertFalse(keys.strict_policy_matches(spec, dict(policy, max_budget=10)))
        with self.assertRaises(installer.InstallError):
            installer.verify_budget("x" * 24, Decimal("1"), Decimal("1.01"))
        with self.assertRaises(installer.InstallError):
            installer.verify_budget("x" * 24, Decimal("0.99"), Decimal("0.1"))
        with self.assertRaises(installer.InstallError):
            installer.verify_budget("x" * 24, Decimal("1"), None)
        with patch.object(keys, "runtime_value", return_value="not-master"), patch.object(
            keys.lib, "request", return_value=(200, {"info": dict(policy, key_alias="other")})
        ) as request:
            self.assertEqual(keys.register(spec, "master", True), 2)
            self.assertEqual(request.call_count, 1)

    def test_bounded_reports_and_safe_xml(self):
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        record = {"cve_id": "CVE-2026-1234", "updated_at": now.isoformat(),
                  "title": "<script>", "description": "<img onerror=alert(1)>"}

        def fetch(path):
            if "?" in path:
                self.assertIn("page_size=10", path)
                return {"results": [{"id": "a"}, {"id": "b"}], "next": "page2"}
            return {"cves": [record]}

        cves, truncated = rss.select_reports(fetch, "nabla", "homelab")
        self.assertTrue(truncated)
        self.assertEqual(len(cves), 1)
        data = rss.render_feed(cves, truncated, now)
        tree = ET.fromstring(data)
        self.assertIn("Fenêtre bornée", tree.findtext("channel/description"))
        self.assertEqual(len(tree.findall("channel/item")), 1)
        self.assertNotIn("<img", tree.findtext("channel/item/description"))
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp, "feed.xml")
            rss.atomic_write(dest, data)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            self.assertEqual(dest.read_bytes(), data)
        with self.assertRaises(rss.FeedError):
            rss.select_reports(lambda _: {"results": [{"id": "../unsafe"}]}, "nabla", "homelab")

    def test_docker_environment_does_not_override_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docker").mkdir()
            (root / "docker/.env").write_text("OPENCVE_PORT=127.0.0.1:18080\n")
            with patch.dict(os.environ, {"OPENCVE_PORT": "0.0.0.0:80", "COMPOSE_FILE": "other"}, clear=True):
                env = installer.docker_environment(root)
                self.assertNotIn("OPENCVE_PORT", env)
                self.assertNotIn("COMPOSE_FILE", env)
            with patch.dict(os.environ, {"DOCKER_HOST": "ssh://remote"}, clear=True):
                with self.assertRaises(installer.InstallError):
                    installer.docker_environment(root)


if __name__ == "__main__":
    unittest.main()
