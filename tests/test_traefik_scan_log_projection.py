"""Synthetic, fully offline tests of the Traefik access-log projection boundary."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/normalize-traefik-scan-logs.py"
CORRELATOR = ROOT / "scripts/security/correlate-scan-edge-events.py"
SPEC = importlib.util.spec_from_file_location("traefik_scan_projection", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def sample(**changes):
    record = {
        "StartUTC": "2026-12-10T20:05:00.123456789Z",
        "ClientHost": "198.51.100.40",
        "RequestHost": "www.bababou.com",
        "request_X-Nabla-Scan": "nabla-site-bababou/nuclei/123456",
        "request_User-Agent": "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)",
        "request_X-Forwarded-For": "203.0.113.99",
        "request_Cookie": "private-token=KEEP_OUT",
        "RequestPath": "/private/family?access=KEEP_OUT",
        "DownstreamStatus": 403,
    }
    record.update(changes)
    return record


def manifest():
    return {
        "schema_version": 1,
        "run": {
            "repository": "nabla-site-bababou", "tool": "nuclei", "id": "123456",
            "sha": "a" * 40, "started_at": "2026-12-10T20:00:00Z",
            "ended_at": "2026-12-10T20:10:00Z",
        },
        "scope": {"hosts": ["www.bababou.com"], "egress_ips": ["198.51.100.40"]},
    }


class TraefikScanProjectionTest(unittest.TestCase):
    def test_strict_minimization_nanoseconds_proxy_and_status_are_not_trusted(self):
        projected = MODULE.normalize_record(sample())
        self.assertEqual(projected, {
            "timestamp": "2026-12-10T20:05:00.123456Z",
            "client_ip": "198.51.100.40",
            "host": "www.bababou.com",
            "scan_marker": "nabla-site-bababou/nuclei/123456",
            "user_agent": "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)",
            "action": "unknown",
        })
        evidence = json.dumps(projected)
        for private in ("KEEP_OUT", "203.0.113.99", "private/family", "403"):
            self.assertNotIn(private, evidence)

    def test_only_scan_like_traffic_is_retained_and_absent_header_not_fabricated(self):
        unrelated = sample(**{
            "request_X-Nabla-Scan": None, "request_User-Agent": "Browser/1.0" + "a" * 800
        })
        no_marker = sample(**{"request_X-Nabla-Scan": None})
        report, ignored = MODULE.normalize_bytes(
            (json.dumps(unrelated) + "\n" + json.dumps(no_marker) + "\n").encode()
        )
        self.assertEqual(ignored, 1)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(len(report["events"]), 1)
        self.assertIsNone(report["events"][0]["scan_marker"])

    def test_missing_source_fields_wrong_headers_and_duplicate_names_fail_closed(self):
        cases = [
            sample(ClientHost=None),
            sample(ClientHost="198.51.100.40:443"),
            sample(RequestHost="https://www.bababou.com"),
            sample(StartUTC="2026-12-10T20:05:00+02:00"),
            sample(**{"request_X-Nabla-Scan": ["nabla-site-bababou/nuclei/1"]}),
            sample(**{"request_User-Agent": "Nabla-Security-Scan/1.0\nInjected"}),
            sample(RequestHeaders={"x-nabla-scan": "nabla-site-bababou/nuclei/12"}),
        ]
        for row in cases:
            with self.subTest(case=str(row.get("RequestHost"))):
                with self.assertRaises((ValueError, TypeError)):
                    MODULE.normalize_record(row)
        with self.assertRaises(ValueError):
            MODULE.normalize_bytes(b'{"ClientHost":"1.2.3.4","ClientHost":"5.6.7.8"}\n')
        with self.assertRaises(ValueError):
            MODULE.normalize_bytes(b'{"bad":"' + b"x" * MODULE.MAX_LINE_BYTES + b'"}\n')

    def test_nested_headers_supported_but_conflicts_rejected(self):
        record = sample()
        record.pop("request_X-Nabla-Scan")
        record.pop("request_User-Agent")
        record["RequestHeaders"] = {
            "X-Nabla-Scan": "nabla-site-bababou/nuclei/123456",
            "User-Agent": "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)",
        }
        self.assertEqual(MODULE.normalize_record(record)["scan_marker"],
                         "nabla-site-bababou/nuclei/123456")

    def test_cli_private_output_and_existing_correlator_are_compatible(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "traefik.jsonl"
            out = root / "normalized.json"
            mpath = root / "manifest.json"
            summary = root / "summary.json"
            raw.write_text(json.dumps(sample()) + "\n", encoding="utf-8")
            raw.chmod(0o600)
            mpath.write_text(json.dumps(manifest()), encoding="utf-8")
            mpath.chmod(0o600)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(raw), "--output", str(out)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("KEEP_OUT", out.read_text(encoding="utf-8"))
            self.assertEqual(subprocess.run(
                [sys.executable, str(CORRELATOR), "--manifest", str(mpath),
                 "--events", str(out), "--output", str(summary)],
                capture_output=True, check=False,
            ).returncode, 0)
            correlated = json.loads(summary.read_text(encoding="utf-8"))
            self.assertEqual(correlated["status"], "CANDIDATES_ONLY")
            self.assertEqual(correlated["candidate_waf_actions"]["unknown"], 1)
            self.assertEqual(subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(raw), "--output", str(out)],
                capture_output=True, check=False,
            ).returncode, 3)

    def test_rejects_world_readable_input_symlink_and_corrupt_json(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "traefik.jsonl"
            raw.write_text(json.dumps(sample()), encoding="utf-8")
            output = root / "normalized.json"
            cmd = [sys.executable, str(SCRIPT), "--input", str(raw), "--output",
                   str(output)]
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 3)
            self.assertFalse(output.exists())
            raw.chmod(0o600)
            symlink = root / "link.jsonl"
            symlink.symlink_to(raw)
            self.assertEqual(subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(symlink),
                 "--output", str(output)], capture_output=True).returncode, 3)
            raw.write_text('{"bad":"\\u0000", "bad":"duplicate"}\n')
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 3)
            self.assertFalse(output.exists())

    def test_check_does_not_read_or_write_any_files(self):
        ok = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(ok.stdout.strip(), "CTEM_TRAEFIK_NORMALIZER_OFFLINE_READY")
        fail = subprocess.run(
            [sys.executable, str(SCRIPT), "--check", "--input", "/no/such/file"],
            capture_output=True, check=False,
        )
        self.assertNotEqual(fail.returncode, 0)


    def test_explicit_tunnel_mode_rejects_spoofing_and_missing_ip(self):
        row = sample(ClientHost="10.200.2.5", **{"request_Cf-Connecting-Ip": "8.8.8.8"})
        with self.assertRaises(ValueError):
            MODULE.normalize_record(row)
        projected = MODULE.normalize_record(row, "cloudflare-tunnel")
        self.assertEqual(projected["client_ip"], "8.8.8.8")
        self.assertEqual(projected["action"], "unknown")
        self.assertNotIn("10.200.2.5", json.dumps(projected))
        direct = sample(**{"request_Cf-Connecting-Ip": "8.8.8.8"})
        self.assertEqual(MODULE.normalize_record(direct)["client_ip"], "198.51.100.40")
        with self.assertRaises(ValueError):
            MODULE.normalize_record(direct, "cloudflare-tunnel")
        for value in (None, "127.0.0.1", "224.0.0.1", "8.8.8.8, 9.9.9.9", "fe80::1%eth0"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                MODULE.normalize_record({**row, "request_Cf-Connecting-Ip": value}, "cloudflare-tunnel")
        with self.assertRaises(ValueError):
            MODULE.normalize_record({**row, "RequestHeaders": {"cf-connecting-ip": "9.9.9.9"}}, "cloudflare-tunnel")
        with self.assertRaises(ValueError):
            MODULE.normalize_record(sample(**{"request_X-Nabla-Scan": "nabla-compose/" + "a" * 150}))

    def test_tunnel_cli_correlator_private_contract_and_output_bound(self):
        row = sample(ClientHost="10.200.2.5", **{"request_Cf-Connecting-Ip": "8.8.8.8"})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw, output = root / "raw.jsonl", root / "out.json"
            mpath, summary = root / "manifest.json", root / "summary.json"
            raw.write_text(json.dumps(row) + "\n", encoding="utf-8")
            raw.chmod(0o600)
            approved = manifest()
            approved["scope"]["egress_ips"] = ["8.8.8.8"]
            mpath.write_text(json.dumps(approved), encoding="utf-8")
            mpath.chmod(0o600)
            cmd = [sys.executable, str(SCRIPT), "--source-mode", "cloudflare-tunnel",
                   "--input", str(raw), "--output", str(output)]
            self.assertEqual(subprocess.run(cmd, capture_output=True, check=False).returncode, 0)
            corr = [sys.executable, str(CORRELATOR), "--manifest", str(mpath),
                    "--events", str(output), "--output", str(summary)]
            self.assertEqual(subprocess.run(corr, capture_output=True, check=False).returncode, 0)
            result = json.loads(summary.read_text(encoding="utf-8"))
            self.assertEqual(result["authenticity"], "NOT_VERIFIED")
            self.assertEqual(result["candidate_waf_actions"]["unknown"], 1)
            self.assertNotIn("8.8.8.8", json.dumps(result))
            self.assertNotIn("KEEP_OUT", output.read_text(encoding="utf-8"))
            output.unlink()
            row["request_X-Nabla-Scan"] = None
            raw.write_text(json.dumps(row) + "\n", encoding="utf-8")
            self.assertEqual(subprocess.run(cmd, capture_output=True, check=False).returncode, 0)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertIsNone(report["events"][0]["scan_marker"])
            self.assertEqual(report["events"][0]["client_ip"], "8.8.8.8")
            output.unlink()
            with patch.object(sys, "argv", cmd[1:]), patch.object(MODULE, "MAX_OUTPUT_BYTES", 10):
                self.assertEqual(MODULE.main(), 3)
            self.assertFalse(output.exists())

    def test_tunnel_boundary_matches_existing_configuration(self):
        compose = (ROOT / "apps/traefik/compose.yml").read_text(encoding="utf-8")
        parser = (ROOT / "apps/crowdsec/parsers/s02-enrich/00-nabla-traefik-cloudflare-client-ip.yaml").read_text(encoding="utf-8")
        network = str(MODULE.TRUSTED_TUNNEL_PEER)
        self.assertIn("forwardedHeaders.trustedIPs=" + network, compose)
        self.assertIn("IpInRange(evt.Meta.source_ip, " + json.dumps(network) + ")", parser)


if __name__ == "__main__":
    unittest.main()
