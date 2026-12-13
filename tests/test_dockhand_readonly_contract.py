"""Offline source contract; real HTTP parsing and topology need connected acceptance."""
from pathlib import Path
import re
import unittest

import yaml
from tests._catalog_state import operational_state

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps/dockhand"


class DockhandBoundaryTests(unittest.TestCase):
    def test_no_direct_socket_or_shared_network_on_dockhand(self):
        document = yaml.safe_load((APP / "compose.yml").read_text())
        ui, proxy = (document["services"][name] for name in ("dockhand", "dockhand-api"))
        self.assertEqual(set(ui["networks"]), {"ui", "observer"})
        self.assertEqual(set(proxy["networks"]), {"observer", "docker-proxy"})
        self.assertIs(document["networks"]["observer"]["internal"], True)
        self.assertNotIn("ports", proxy)
        self.assertEqual(proxy["cap_drop"], ["ALL"])
        self.assertIs(proxy["read_only"], True)
        for service in (ui, proxy):
            self.assertEqual(service["restart"], "no")
            self.assertFalse(service.get("privileged", False))
            self.assertNotIn("docker.sock", str(service["volumes"]))
            self.assertNotIn("network_mode", service)
        self.assertEqual(operational_state(ui["x-nabla"]["id"]), "disabled")
        manifest = yaml.safe_load((ROOT / "config/truenas/custom-apps.yml").read_text())
        self.assertEqual(next(x for x in manifest["apps"] if x["name"] == "dockhand")["state"], "stopped")
        self.assertNotIn("dockhand", (ROOT / "config/truenas/restore-optional-apps.txt").read_text().splitlines())

    def test_path_allowlist_is_exact_not_namespace(self):
        config = (APP / "docker-api.cfg").read_text()
        regex = re.search(r"^\s*acl inventory_path path_reg (.+)$", config, re.M).group(1)
        for path in ("/_ping", "/v1.47/containers/json", "/images/json", "/networks", "/info", "/version"):
            self.assertIsNotNone(re.fullmatch(regex, path))
        for path in ("/containers/abc/json", "/containers/abc/archive", "/containers/abc/logs",
                     "/containers/abc/export", "/containers/abc/stats", "/events", "/exec/abc/json",
                     "/containers/create", "/images/create", "/containers/json/../abc/json",
                     "/containers/%6ason", "/containers/json/", "/v1X47/info", "/volumes", "/secrets"):
            self.assertIsNone(re.fullmatch(regex, path), path)
        self.assertIn("acl read_method method GET HEAD", config)
        self.assertIn("http-request deny deny_status 403 unless read_method inventory_path", config)
        self.assertIn("if has_upgrade || has_transfer", config)
        self.assertIn("if has_length !zero_length", config)
        self.assertIn("server docker-api docker-socket-proxy:2375", config)

    def test_retirement_runtime_plan_preserves_data_and_checks_guard(self):
        script = (ROOT / "scripts/truenas/retire-openhands.sh").read_text()
        delete = 'app.delete openhands \'{"remove_images": false, "remove_ix_volumes": false}\''
        self.assertIn(delete, script)
        self.assertLess(script.index("nabla_profile_guard_legacy_mutation"), script.index(delete))
        self.assertLess(script.index('if [[ "${state}" == STOPPED ]]'), script.index(delete))
        self.assertNotIn("app.stop", script)
        self.assertNotIn("zfs destroy", script)
        deploy = (ROOT / "scripts/truenas/deploy-docker-socket-proxy.sh").read_text()
        self.assertLess(deploy.index("nabla_profile_guard_legacy_mutation"), deploy.index("section \"Apply\""))


# Optional local acceptance of HAProxy's actual parser, with a fake backend.
# No Docker daemon, socket, network peers, credentials, or real API calls.
class DockhandProxyParserTests(unittest.TestCase):
    def test_exact_acl_against_local_dummy_backend(self):
        import http.client
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import shutil
        import socket
        import subprocess
        import tempfile
        import threading
        import time

        binary = shutil.which("haproxy")
        if binary is None:
            self.skipTest("HAProxy binary unavailable; run with the pinned image/binary in an isolated fixture")
        received = []

        class Dummy(BaseHTTPRequestHandler):
            def do_GET(self):
                received.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_args):
                pass

        backend = ThreadingHTTPServer(("127.0.0.1", 0), Dummy)
        worker = threading.Thread(target=backend.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(backend.server_close)
        self.addCleanup(backend.shutdown)
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "haproxy.cfg"
            config.write_text((APP / "docker-api.cfg").read_text().replace(
                "bind :2375", f"bind 127.0.0.1:{port}"
            ).replace("docker-socket-proxy:2375", f"127.0.0.1:{backend.server_port}"))
            subprocess.run([binary, "-c", "-f", str(config)], check=True, capture_output=True, timeout=10)
            with subprocess.Popen([binary, "-db", "-f", str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proxy:
                try:
                    for _ in range(50):
                        try:
                            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                                break
                        except OSError:
                            if proxy.poll() is not None:
                                self.fail("HAProxy exited before fixture became available")
                            time.sleep(0.1)
                    else:
                        self.fail("HAProxy fixture startup timed out")
                    for method, path, headers, expected in (
                        ("GET", "/v1.47/containers/json?all=true", {}, 200),
                        ("GET", "/_ping", {}, 200),
                        ("POST", "/containers/json", {}, 403),
                        ("DELETE", "/containers/json", {}, 403),
                        ("GET", "/containers/test/json", {}, 403),
                        ("GET", "/containers/test/archive?path=/fake", {}, 403),
                        ("GET", "/containers/test/logs", {}, 403),
                        ("GET", "/containers/test/export", {}, 403),
                        ("GET", "/containers/%6ason", {}, 403),
                        ("GET", "/_ping", {"Upgrade": "websocket"}, 403),
                    ):
                        with self.subTest(method=method, path=path, headers=headers):
                            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                            try:
                                conn.request(method, path, headers=headers)
                                response = conn.getresponse()
                                self.assertEqual(response.status, expected)
                                response.read()
                            finally:
                                conn.close()
                    self.assertEqual(received, ["/v1.47/containers/json?all=true", "/_ping"])
                finally:
                    proxy.terminate()
                    try:
                        proxy.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proxy.kill()
                        proxy.wait(timeout=5)
