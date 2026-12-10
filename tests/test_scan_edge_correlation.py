"""Synthetic, network-free tests for WAF/SIEM scan marker correlation."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/security/correlate-scan-edge-events.py"
SPEC = importlib.util.spec_from_file_location("ctem_scan_correlation", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def manifest():
    return {
        "schema_version": 1,
        "run": {
            "repository": "nabla-site-bababou", "tool": "nuclei",
            "id": "123456", "sha": "a" * 40,
            "started_at": "2026-12-09T20:00:00Z",
            "ended_at": "2026-12-09T20:10:00Z",
        },
        "scope": {"hosts": ["www.bababou.com"], "egress_ips": ["8.8.8.8"]},
    }


def event(**changes):
    result = {
        "timestamp": "2026-12-09T20:05:00Z",
        "client_ip": "8.8.8.8",
        "host": "www.bababou.com",
        "scan_marker": "nabla-site-bababou/nuclei/123456",
        "user_agent": "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)",
        "action": "allow",
    }
    result.update(changes)
    return result


def events(rows):
    return {"schema_version": 1, "events": rows}


class CorrelateScanEdgeEventsTests(unittest.TestCase):
    def test_scoped_marker_is_only_a_candidate_never_proof_of_legitimacy(self):
        actual = MODULE.correlate(manifest(), events([event(action="challenge"), event()]))
        self.assertEqual(actual["status"], "CANDIDATES_ONLY")
        self.assertEqual(actual["counts"]["correlated_candidates"], 2)
        self.assertEqual(actual["candidate_waf_actions"]["challenge"], 1)
        self.assertEqual(actual["authenticity"], "NOT_VERIFIED")
        self.assertEqual(actual["scan_completion"], "NOT_VERIFIED")
        self.assertTrue(actual["needs_independent_run_and_egress_proof"])
        self.assertNotIn("8.8.8.8", json.dumps(actual))
        self.assertNotIn("www.bababou.com", json.dumps(actual))

    def test_spoofing_wrong_egress_host_ua_or_time_requires_manual_review(self):
        rows = [
            event(),
            event(client_ip="9.9.9.9"),
            event(host="attacker.example"),
            event(timestamp="2026-12-09T20:11:00Z"),
            event(user_agent="curl/8.0"),
            event(scan_marker=None),
            event(scan_marker="nabla-site-bababou/nuclei/999"),
        ]
        actual = MODULE.correlate(manifest(), events(rows))
        self.assertEqual(actual["status"], "PARTIAL_REVIEW")
        self.assertEqual(actual["counts"], {
            "correlated_candidates": 1,
            "marked_mismatch_review": 4,
            "missing_or_conflicting_marker_review": 2,
            "unattributed": 0,
        })
        self.assertNotIn("attacker.example", json.dumps(actual))
        self.assertNotIn("9.9.9.9", json.dumps(actual))

    def test_missing_headers_and_empty_log_never_report_success(self):
        self.assertEqual(MODULE.correlate(manifest(), events([]))["status"], "NO_CORRELATION")
        actual = MODULE.correlate(manifest(), events([event(scan_marker=None)]))
        self.assertEqual(actual["status"], "NO_CORRELATION")
        self.assertEqual(actual["counts"]["missing_or_conflicting_marker_review"], 1)

    def test_invalid_identity_scope_timestamps_and_records_fail_closed(self):
        cases = [
            (lambda m: m["run"].update(id="123\r\nForged: yes"), None),
            (lambda m: m["run"].update(tool="ssh-audit"), None),
            (lambda m: m["run"].update(sha="not-an-exact-sha"), None),
            (lambda m: m["scope"].update(egress_ips=["0.0.0.0/0"]), None),
            (lambda m: m["scope"].update(hosts=["https://www.bababou.com/"]), None),
            (lambda m: m["scope"].update(egress_ips=["8.8.8.8", "8.8.8.8"]), None),
            (lambda m: m["run"].update(ended_at="2026-12-10T12:00:00Z"), None),
            (None, event(action="untrusted-action")),
            (None, event(scan_marker="scan\nspoofed")),
            (None, event(user_agent="User-Agent\r\nSecret: value")),
            (None, event(timestamp="2026-12-09T20:05:00")),
        ]
        for change, row in cases:
            with self.subTest(case=str(change or row)[:80]):
                m = manifest()
                if change:
                    change(m)
                with self.assertRaises((ValueError, TypeError)):
                    MODULE.correlate(m, events([row or event()]))
        with self.assertRaises(ValueError):
            MODULE.correlate({**manifest(), "private_payload": "secret"}, events([]))

    def test_check_mode_does_not_read_write_or_produce_network_traffic(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ok = subprocess.run(
                [sys.executable, str(SCRIPT), "--check"],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(ok.returncode, 0)
            self.assertEqual(ok.stdout.strip(), "CTEM_SCAN_CORRELATION_OFFLINE_READY")
            self.assertEqual(list(root.iterdir()), [])
            refused = subprocess.run(
                [sys.executable, str(SCRIPT), "--check",
                 "--output", str(root / "forbidden.json")],
                capture_output=True, check=False,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse((root / "forbidden.json").exists())

    def test_cli_writes_private_summary_not_raw_logs_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mpath, epath, output = (root / x for x in ("manifest.json", "events.json", "summary.json"))
            mpath.write_text(json.dumps(manifest()), encoding="utf-8")
            epath.write_text(json.dumps(events([event()])), encoding="utf-8")
            mpath.chmod(0o600)
            epath.chmod(0o600)
            args = [sys.executable, str(SCRIPT), "--manifest", str(mpath),
                    "--events", str(epath), "--output", str(output)]
            run = subprocess.run(args, text=True, capture_output=True, check=False)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("8.8.8.8", output.read_text(encoding="utf-8"))
            self.assertEqual(subprocess.run(args, capture_output=True, check=False).returncode, 3)
            # Existing output is not overwritten; additionally, public input
            # copies must be rejected even when the JSON would validate.
            output.unlink()
            epath.chmod(0o644)
            self.assertEqual(subprocess.run(
                args, capture_output=True, check=False).returncode, 3)
            self.assertFalse(output.exists())
            epath.chmod(0o600)
            epath.write_text('{"schema_version":1,"schema_version":1,"events":[]}')
            self.assertEqual(subprocess.run(args[:-1] + [str(root / "bad.json")],
                                            capture_output=True, check=False).returncode, 3)
            self.assertFalse((root / "bad.json").exists())
            epath.unlink()
            epath.symlink_to(mpath)
            self.assertEqual(subprocess.run(args[:-1] + [str(root / "link.json")],
                                            capture_output=True, check=False).returncode, 3)
            self.assertFalse((root / "link.json").exists())


    def test_traefik_projection_does_not_infer_waf_actions_or_export_raw_data(self):
        raw = {
            "ClientHost": "10.200.2.5", "request_Cf-Connecting-Ip": "8.8.8.8",
            "StartUTC": "2026-12-09T20:05:00.123456789Z",
            "RequestHost": "www.bababou.com",
            "request_User-Agent": event()["user_agent"],
            "request_X-Nabla-Scan": event()["scan_marker"],
            "DownstreamStatus": 403, "RequestPath": "/private?token=fixture",
            "request_Authorization": "private-fixture",
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            log = root / "traefik.jsonl"
            log.write_text(json.dumps(raw) + "\n", encoding="utf-8")
            log.chmod(0o600)
            projected = MODULE.read_traefik_events(log)
            self.assertEqual(projected["events"][0]["timestamp"], "2026-12-09T20:05:00.123456Z")
            actual = MODULE.correlate(manifest(), projected)
            self.assertEqual(actual["candidate_waf_actions"]["unknown"], 1)
            self.assertEqual(actual["candidate_waf_actions"]["block"], 0)
            self.assertNotIn("private-fixture", json.dumps(projected))
            self.assertNotIn("private?token", json.dumps(projected))
            mpath, output = root / "manifest.json", root / "result.json"
            mpath.write_text(json.dumps(manifest()), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--manifest", str(mpath), "--traefik-log",
                 str(log), "--output", str(output)], capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0)
            summary = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(summary["event_source"], "TRAEFIK_TRUSTED_TUNNEL_PROJECTION")
            self.assertEqual(summary["authenticity"], "NOT_VERIFIED")
            self.assertNotIn("8.8.8.8", json.dumps(summary))
            del raw["request_X-Nabla-Scan"]
            log.write_text(json.dumps(raw) + "\n", encoding="utf-8")
            missing = MODULE.correlate(manifest(), MODULE.read_traefik_events(log))
            self.assertEqual(missing["status"], "NO_CORRELATION")
            self.assertEqual(missing["counts"]["missing_or_conflicting_marker_review"], 1)

    def test_traefik_rejects_untrusted_or_unsafe_exports(self):
        row = {
            "ClientHost": "10.200.2.5", "request_Cf-Connecting-Ip": "8.8.8.8",
            "StartUTC": "2026-12-09T20:05:00Z", "RequestHost": "www.bababou.com",
        }
        for change in (
            {"ClientHost": "9.9.9.9"},
            {"request_Cf-Connecting-Ip": "127.0.0.1"},
            {"request_Cf-Connecting-Ip": "224.0.0.1"},
            {"request_Cf-Connecting-Ip": "8.8.8.8, 9.9.9.9"},
            {"StartUTC": "2026-12-09T20:05:00"},
            {"RequestHost": "https://www.bababou.com/"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                MODULE.project_traefik_row({**row, **change})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            log = root / "traefik.jsonl"
            log.write_text(json.dumps(row), encoding="utf-8")
            log.chmod(0o644)
            with self.assertRaises(ValueError):
                MODULE.read_traefik_events(log)
            log.chmod(0o600)
            link = root / "link.jsonl"
            link.symlink_to(log)
            with self.assertRaises(OSError):
                MODULE.read_traefik_events(link)
            log.write_text('{"ClientHost":"10.200.2.5","ClientHost":"9.9.9.9"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                MODULE.read_traefik_events(log)
            log.write_bytes(b"x" * (MODULE.MAX_BYTES + 1))
            with self.assertRaises(ValueError):
                MODULE.read_traefik_events(log)


if __name__ == "__main__":
    unittest.main()
