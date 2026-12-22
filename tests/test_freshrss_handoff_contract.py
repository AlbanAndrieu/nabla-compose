"""Offline checks for the FreshRSS/SBOM/DefectDojo integration handoff."""
import json
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [
    ROOT / "scripts/truenas/freshrss-ops.sh",
    ROOT / "scripts/security/generate-homelab-sbom.sh",
    ROOT / "scripts/security/import-scan-defectdojo.sh",
]


class FreshRSSHandoffContract(unittest.TestCase):
    def test_bash_scripts_parse_without_runtime_access(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = subprocess.run(
                    ["bash", "-n", str(script)], capture_output=True, text=True, check=False
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_manifest_and_opml_parity(self):
        manifest = json.loads(
            (ROOT / "config/freshrss/security-sources.json").read_text(encoding="utf-8")
        )
        urls = [entry["url"] for entry in manifest["sources"]]
        self.assertEqual(len(urls), 10)
        self.assertEqual(len(set(urls)), 10)
        self.assertTrue(all(url.startswith("https://") for url in urls))
        opml = ET.parse(ROOT / "config/freshrss/public-security.opml").getroot()
        subscriptions = [entry.get("xmlUrl") for entry in opml.findall(".//outline")]
        self.assertEqual(set(subscriptions), set(urls))

    def test_mcp_client_config_uses_only_local_stdio(self):
        config = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
        server = config["mcpServers"]["freshrss-security-readonly"]
        self.assertEqual(server["type"], "stdio")
        self.assertEqual(server["command"], "python3")
        self.assertEqual(server["args"], ["scripts/mcp/freshrss_readonly.py"])
        self.assertNotIn("url", server)
        self.assertNotIn("FRESHRSS_GREADER_AUTH", server.get("env", {}))

    def test_token_bootstrap_script_has_no_stdout_secrets(self):
        script = (ROOT / "scripts/security/freshrss-greader-auth.py").read_text(encoding="utf-8")
        self.assertIn("FRESHRSS_AUTH_APPROVED", script)
        self.assertIn("validate_subscriptions", script)
        self.assertIn("NoRedirect", script)
        self.assertIn("root:root 0600", script)
        self.assertNotIn("print(token)", script)

    def test_safe_defaults_for_runtime_mutations(self):
        fresh = SCRIPTS[0].read_text(encoding="utf-8")
        dojo = SCRIPTS[2].read_text(encoding="utf-8")
        sbom = SCRIPTS[1].read_text(encoding="utf-8")
        self.assertIn("FRESHRSS_APPROVE_APPLY", fresh)
        self.assertIn("FRESHRSS_ENABLE_GLOBAL_API", fresh)
        self.assertIn("securitypublic", fresh)
        self.assertIn("securityagent", fresh)
        self.assertIn("DEFECTDOJO_IMPORT_APPROVED", dojo)
        self.assertIn("close_old_findings=false", dojo)
        self.assertIn("auto_create_context=false", dojo)
        self.assertIn("/api/v2/reimport-scan/", dojo)
        # The API binds to the TrueNAS LAN address, guarded by a host identity check.
        self.assertIn("http://172.17.0.24:31085", dojo)
        self.assertIn("TrueNAS LAN address 172.17.0.24 not assigned on this host", dojo)
        self.assertIn("--noproxy", dojo)
        self.assertIn("NABLA_SBOM_APPROVED", sbom)
        self.assertIn("@sha256:", sbom)
        self.assertNotIn("/var/run/docker.sock", sbom)


    def test_import_uses_the_pinned_canonical_site_opml(self):
        # nabla-site-alban#221: the public allowlist is generated from the same 78-feed OPML.
        script = (ROOT / "scripts/truenas/freshrss-ops.sh").read_text(encoding="utf-8")
        self.assertIn('[[ "${PINNED_SHA}" == "${ACTUAL_SHA}" ]]', script)
        self.assertNotIn('opml_count', script)
        self.assertIn('[[ "${MODE}" == --enable-api ]] || verify_pinned_opml', script)
        self.assertIn('local target="/tmp/nabla-security-${user}-$$.opml"', script)

    def test_single_feed_import_is_pinned_approved_and_public_only(self):
        script = SCRIPTS[0].read_text(encoding="utf-8")
        block = script.split('if [[ "${MODE}" == --import-feed ]]; then', 1)[1].split("\nfi\n", 1)[0]
        self.assertIn("FRESHRSS_IMPORT_APPROVED", block)
        self.assertIn('import_one securitypublic "${single_opml}"', block)
        self.assertNotIn("securityagent", block)
        snippet = block.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp, "pinned.opml"), Path(tmp, "one.opml")
            source.write_text(
                '<opml version="2.0"><body>'
                '<outline type="rss" text="A" xmlUrl="https://a.example/rss.xml" category="security" />'
                '<outline type="rss" text="B" xmlUrl="https://b.example/rss.xml" />'
                "</body></opml>",
                encoding="utf-8",
            )
            run = lambda url: subprocess.run(  # noqa: E731
                ["python3", "-c", snippet, str(source), url, str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(run("https://a.example/rss.xml").returncode, 0)
            outlines = list(ET.parse(output).getroot().iter("outline"))
            self.assertEqual([o.get("xmlUrl") for o in outlines], ["https://a.example/rss.xml"])
            self.assertEqual(outlines[0].get("category"), "security")
            self.assertNotEqual(run("https://unapproved.example/rss.xml").returncode, 0)

    def test_trusted_proxy_never_prints_the_app_config(self):
        script = (ROOT / "scripts/truenas/freshrss-ops.sh").read_text(encoding="utf-8")
        block = script.split('if [[ "${MODE}" == --trusted-proxy ]]; then', 1)[1].split("\nfi\n", 1)[0]
        self.assertIn("FRESHRSS_APPROVE_APPLY", block)
        self.assertIn("capture_output=True", block)
        self.assertNotIn("print(config", block)
        self.assertIn('"TRUSTED_PROXY"', block)
        # app.update replaces the block: the current keys (passwords) must be resent.
        self.assertIn('**config["fresh_rss"]', block)

    def test_extensions_are_pinned_by_commit_and_digest(self):
        pins = json.loads((ROOT / "config/freshrss/extensions.json").read_text(encoding="utf-8"))
        self.assertEqual(pins["target"], "/mnt/cpool/freshrss/extension")
        names = [ext["name"] for ext in pins["extensions"]]
        self.assertEqual(len(names), len(set(names)))
        for ext in pins["extensions"]:
            with self.subTest(name=ext["name"]):
                self.assertRegex(ext["commit"], r"^[0-9a-f]{40}$")
                self.assertRegex(ext["sha256"], r"^[0-9a-f]{64}$")
                self.assertTrue(ext["review"].strip())
        path = ROOT / "scripts/truenas/freshrss-extensions.sh"
        parsed = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True, check=False)
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        script = path.read_text(encoding="utf-8")
        self.assertIn('actual != digest', script)
        self.assertIn('filter="data"', script)
        self.assertIn("FRESHRSS_APPROVE_APPLY", script)

    def test_user_config_keeps_secrets_out_of_the_repository(self) -> None:
        config = json.loads((ROOT / "config/freshrss/user-config.json").read_text(encoding="utf-8"))
        refs = []

        def walk(value):
            if isinstance(value, dict) and set(value) == {"secretFile", "variable"}:
                refs.append(value)
            elif isinstance(value, dict):
                for item in value.values():
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)
            elif isinstance(value, str):
                self.assertNotRegex(value, r"hooks\.slack\.com/services/|sk-[A-Za-z0-9_-]{8,}")

        walk(config)
        self.assertTrue(refs)
        for ref in refs:
            self.assertTrue(ref["secretFile"].startswith("/mnt/cpool/secrets/runtime/"))
        for user in config["users"].values():
            for source in user["opml"]:
                self.assertTrue((ROOT / source["file"]).is_file() or source["file"].startswith("apps/nabla-site-alban/"))
        path = ROOT / "scripts/truenas/freshrss-user-config.sh"
        parsed = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True, check=False)
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        script = path.read_text(encoding="utf-8")
        self.assertIn("FRESHRSS_APPROVE_APPLY", script)
        self.assertIn('settings(user, {"Webhook": False}, {})', script)

    def test_slack_gets_digests_not_per_article_alerts(self) -> None:
        # Owner decision 2026-12-06: the per-article CVE Webhook re-posted updated HN items to Slack.
        enabled = json.loads((ROOT / "config/freshrss/user-config.json").read_text(encoding="utf-8"))["users"]["nabla"]["extensions_enabled"]
        self.assertIs(enabled["Webhook"], False)
        self.assertIs(enabled["Daily Digest"], True)


    def test_declared_feeds_use_their_final_urls(self) -> None:
        # FreshRSS stores the 301 target, so a redirected URL never matches and every --apply re-imports a duplicate.
        redirected = ("https://www.cert.ssi.gouv.fr/feed/", "https://github.blog/tag/security/feed/",
                      "https://www.116000enfantsdisparus.fr/feed/")
        for path in (ROOT / "config/freshrss").rglob("*"):
            if path.suffix in (".opml", ".json"):
                text = path.read_text(encoding="utf-8")
                for url in redirected:
                    self.assertNotIn(url, text, path)

    def test_redirected_feeds_are_reported_not_reimported(self) -> None:
        # Each --apply re-imported the three 301-redirected feeds of 2026-12-07 as duplicates.
        script = (ROOT / "scripts/truenas/freshrss-user-config.sh").read_text(encoding="utf-8")
        self.assertIn("def final_url(url):", script)
        self.assertIn("REDIRECTED:", script)
        report = script.index("REDIRECTED:")
        self.assertLess(script.index("del missing[url]", report), script.index("import-for-user.php"))

if __name__ == "__main__":
    unittest.main()
