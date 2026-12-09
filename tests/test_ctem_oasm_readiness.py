"""Offline-only checks for the resource-aware OASM candidate."""
import copy
import datetime as dt
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/security/prepare-ctem-oasm.py"
MOD = runpy.run_path(str(SCRIPT))
NOW = dt.datetime(2026, 12, 8, 12, tzinfo=dt.timezone.utc)
TEMPLATE = json.loads(MOD["TEMPLATE"].read_text())


def measured():
    evidence = copy.deepcopy(TEMPLATE)
    evidence["observed_at"] = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
    for section in MOD["SECTIONS"]:
        evidence[section].update(MOD["FLOORS"][section])
        evidence[section].update(dict.fromkeys(MOD["ATTESTATIONS"][section], True))
    return evidence


class OasmReadiness(unittest.TestCase):
    def test_blank_template_is_not_a_measurement(self):
        result = MOD["assess"](TEMPLATE, NOW)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["evidence_freshness"], "NOT_RUN")
        self.assertEqual(result["sections"]["truenas"]["status"], "NOT_RUN")
        self.assertEqual(result["additional_worker"], "DEFERRED")
        self.assertEqual(result["existing_ctem"], "KEEP_UNCHANGED")
        self.assertEqual(result["runtime"], "NOT_RUN")
        self.assertIs(result["deployment_authorized"], False)

    def test_known_source_blocker_cannot_be_overridden_by_attestations(self):
        result = MOD["assess"](measured(), NOW)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["sections"]["redis"]["blocked"],
                         ["UPSTREAM_REDIS_CACHE_DROPS_ACL_USER_AND_TLS"])
        self.assertEqual(result["sections"]["postgres"]["status"], "EVIDENCE_REVIEWABLE")
        self.assertEqual(result["sections"]["garage"]["status"], "EVIDENCE_REVIEWABLE")
        self.assertEqual(result["additional_worker"], "DEFERRED")
        self.assertFalse(result["deployment_authorized"])

    def test_future_review_does_not_depend_on_workstation(self):
        evidence = measured()
        evidence["workstation"] = copy.deepcopy(TEMPLATE["workstation"])
        # Exercise only the future policy path; the real pinned revision remains blocked.
        with patch.dict(MOD["assess"].__globals__, {"SOURCE_BLOCKERS": {}}):
            result = MOD["assess"](evidence, NOW)
            self.assertEqual(result["status"], "EVIDENCE_REVIEWABLE")
            self.assertEqual(result["additional_worker"], "DEFERRED")
            self.assertFalse(result["deployment_authorized"])
            self.assertEqual(MOD["assess"](measured(), NOW)["additional_worker"],
                             "EVIDENCE_REVIEWABLE")

    def test_every_floor_blocks_below_threshold(self):
        for section in MOD["SECTIONS"]:
            for key, floor in MOD["FLOORS"][section].items():
                evidence = measured()
                evidence[section][key] = floor - 1
                with self.subTest(section=section, key=key):
                    gate = MOD["assess"](evidence, NOW)["sections"][section]
                    self.assertIn(key, gate["blocked"])
                    self.assertEqual(gate["status"], "BLOCKED")

    def test_every_negative_or_missing_attestation(self):
        for section in MOD["SECTIONS"]:
            for key in MOD["ATTESTATIONS"][section]:
                for value in (False, None):
                    evidence = measured()
                    evidence[section][key] = value
                    with self.subTest(section=section, key=key, value=value):
                        gate = MOD["assess"](evidence, NOW)["sections"][section]
                        self.assertIn(key, gate["blocked" if value is False else "missing"])
                        self.assertNotEqual(gate["status"], "EVIDENCE_REVIEWABLE")

    def test_future_or_stale_observation_not_accepted(self):
        for offset in (dt.timedelta(hours=-48, seconds=-1), dt.timedelta(seconds=1)):
            evidence = measured()
            evidence["observed_at"] = (NOW + offset).strftime("%Y-%m-%dT%H:%M:%SZ")
            result = MOD["assess"](evidence, NOW)
            self.assertEqual(result["evidence_freshness"], "STALE_OR_FUTURE")
            self.assertIn("fresh_observation", result["sections"]["postgres"]["missing"])
            self.assertEqual(result["status"], "BLOCKED")
        evidence = measured()
        evidence["observed_at"] = (NOW - dt.timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(MOD["assess"](evidence, NOW)["evidence_freshness"], "FRESH")

    def test_rejects_unreviewed_revisions_and_bad_types(self):
        for section, key, value in (
            (None, "source_revision", "latest"),
            (None, "compose_revision", "latest"),
            (None, "schema_version", True),
            (None, "observed_at", "2026-12-08T12:00:00+00:00"),
            ("postgres", "spare_connections", True),
            ("postgres", "spare_connections", -1),
            ("truenas", "min_available_mib", 4096.0),
            ("garage", "limited_service_key", "secret fixture"),
            ("redis", "noeviction", "true"),
            ("redis", "secret", "secret fixture"),
        ):
            evidence = measured()
            fields = evidence[section] if section else evidence
            fields[key] = value
            with self.subTest(section=section, key=key), self.assertRaises(ValueError):
                MOD["assess"](evidence, NOW)
        evidence = measured()
        del evidence["redis"]["spare_mib"]
        with self.assertRaises(ValueError):
            MOD["assess"](evidence, NOW)

    def test_cli_blank_and_invalid_no_echo(self):
        def launch(*args):
            return subprocess.run([sys.executable, str(SCRIPT), *args],
                                  capture_output=True, text=True, check=False)

        checked = launch("--check")
        self.assertEqual(checked.returncode, 0)
        self.assertEqual(json.loads(checked.stdout)["runtime"], "NOT_RUN")
        blocked = launch("--plan", str(MOD["TEMPLATE"]))
        self.assertEqual(blocked.returncode, 2)
        self.assertEqual(json.loads(blocked.stdout)["status"], "BLOCKED")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.json"
            for raw in ('{"secret fixture":"secret fixture"}',
                        '{"schema_version":1,"schema_version":1}',
                        'x' * (MOD["MAX_BYTES"] + 1)):
                path.write_text(raw)
                invalid = launch("--plan", str(path))
                self.assertEqual(invalid.returncode, 2)
                self.assertEqual(invalid.stdout, "")
                self.assertEqual(invalid.stderr, "OASM preflight: invalid or unreadable evidence\n")
                self.assertNotIn("secret fixture", invalid.stderr)

    def test_pinned_poc_api_health_port_alignment(self):
        override = (ROOT / "config/security/ctem/oasm-isolated.override.yml").read_text()
        self.assertIn('PORT: "6277"', override)
        self.assertIn("http://localhost:6277/api/health", override)
        self.assertIn("127.0.0.1:6276:80", override)
        self.assertIn("127.0.0.1:16276:16276", override)
        self.assertNotIn("/var/run/docker.sock", override)


if __name__ == "__main__":
    unittest.main()
