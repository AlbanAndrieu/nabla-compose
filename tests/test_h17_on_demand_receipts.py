"""Offline OWNER profile evidence; never infer public UI or runtime acceptance."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/quality/check-h17-runtime-receipts.py"
SPEC = importlib.util.spec_from_file_location("h17_on_demand_receipts", SCRIPT)
assert SPEC and SPEC.loader
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def fixtures():
    now = datetime.now(timezone.utc)
    binding = {"provider": "truenas-app", "appId": "audit", "containerService": "worker"}
    entities = [
        {"entityRef": "component:default/sentry-edge", "metadata": {"name": "sentry-edge"}},
        {
            "entityRef": "component:default/audit",
            "metadata": {"name": "audit"},
            "x-nabla": {
                "runtime": {
                    **binding,
                    "composeProfiles": ["security"],
                    "source": "apps/audit/compose.yml#services/worker",
                },
            },
        },
    ]
    canonical = json.dumps(
        sorted(entities, key=lambda e: e["entityRef"]),
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode()
    revision = "sha256:" + sha256(canonical).hexdigest()
    catalog = {"schemaVersion": 2, "model": "backstage", "catalogRevision": revision, "entities": entities}
    status = {
        "catalogRevision": revision,
        "checkedAt": now.isoformat(),
        "runtime": {"reachable": True, "stale": False},
        "driftSummary": {"bindingConflicts": 0, "onDemand": 1, "notRunning": 1, "notRunningServices": ["other"]},
        "services": [
            {"id": "sentry-edge", "reconciliation": "in_sync", "observed": {"appId": "sentry"}},
            {
                "id": "audit", "declared": True, "sourcePath": "apps/audit/compose.yml",
                "composeService": "worker", "runtimeBinding": binding,
                "reconciliation": "on_demand",
                "conditions": [{"type": "Reconciled", "status": "True", "reason": "ComposeProfile"}],
            },
        ],
    }
    return catalog, status, now


class OnDemandReceipts(unittest.TestCase):
    def test_absent_profile_has_independent_proof(self):
        catalog, status, now = fixtures()
        report = gate.verify(catalog, catalog, catalog, status, now=now)
        self.assertEqual(report["result"], "CONTRACT_PASS")
        self.assertEqual(report["onDemandVerification"], "PASS")
        self.assertEqual(report["onDemandRows"], 1)
        self.assertEqual(report["profileStoppedRows"], 0)
        self.assertEqual(report["runtimeAcceptance"], "NOT_VERIFIED")

    def test_stopped_profile_has_independent_proof(self):
        catalog, status, now = fixtures()
        status["services"][1].update(
            reconciliation="in_sync",
            observed={"appId": "audit", "appState": "STOPPED"},
            conditions=[{"type": "Running", "status": "False", "reason": "ComposeProfileStopped"}],
        )
        status["driftSummary"]["onDemand"] = 0
        report = gate.verify(catalog, catalog, catalog, status, now=now)
        self.assertEqual(report["onDemandVerification"], "PASS")
        self.assertEqual(report["profileStoppedRows"], 1)

    def test_legacy_or_no_example_is_not_verified(self):
        catalog, status, now = fixtures()
        without_example = deepcopy(status)
        without_example["services"].pop()
        without_example["driftSummary"]["onDemand"] = 0
        status["driftSummary"].pop("notRunningServices")
        for payload in (status, without_example):
            report = gate.verify(catalog, catalog, catalog, payload, now=now)
            self.assertEqual(report["result"], "CONTRACT_PASS")
            self.assertEqual(report["onDemandVerification"], "NOT_VERIFIED")

    def test_invalid_claims_are_not_accepted(self):
        catalog, original, now = fixtures()
        mutations = (
            lambda s: s["driftSummary"].update(notRunningServices=["audit"], notRunning=1),
            lambda s: s["driftSummary"].update(onDemand=0),
            lambda s: s["driftSummary"].update(notRunning=0),
            lambda s: s["services"][1].update(id="unknown"),
            lambda s: s["services"][1].update(sourcePath="wrong"),
            lambda s: s["services"][1].update(composeService="wrong"),
            lambda s: s["services"][1].update(runtimeBinding={"provider": "truenas-app"}),
            lambda s: s["services"][1].update(declared=False),
            lambda s: s["services"][1].update(conditions=[]),
            lambda s: s["services"][1].update(observed={"appId": "audit", "appState": "RUNNING"}),
            lambda s: s["services"].append(deepcopy(s["services"][1])),
        )
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                status = deepcopy(original)
                mutate(status)
                report = gate.verify(catalog, catalog, catalog, status, now=now)
                self.assertEqual(report["onDemandVerification"], "FAIL")
                self.assertEqual(report["runtimeAcceptance"], "NOT_VERIFIED")

    def test_unprofiled_entity_cannot_claim_expected_stop(self):
        catalog, status, _ = fixtures()
        catalog["entities"][1]["x-nabla"]["runtime"].pop("composeProfiles")
        report = gate.verify_on_demand(catalog["entities"], status["services"], status["driftSummary"])
        self.assertEqual(report["onDemandVerification"], "FAIL")

    def test_cli_strict_gate_and_no_private_payload(self):
        import subprocess
        import sys

        catalog, status, _ = fixtures()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            argv = [sys.executable, str(SCRIPT), "--require-on-demand"]
            for name, payload in (("compose", catalog), ("fastapi", catalog), ("site", catalog), ("status", status)):
                path = root / f"{name}.json"
                path.write_text(json.dumps(payload), encoding="utf-8")
                path.chmod(0o600)
                argv += [f"--{name}", str(path)]
            result = subprocess.run(argv, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["onDemandVerification"], "PASS")
            status["driftSummary"]["notRunningServices"] = ["audit"]
            (root / "status.json").write_text(json.dumps(status), encoding="utf-8")
            result = subprocess.run(argv, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)["onDemandVerification"], "FAIL")
            self.assertNotIn("audit", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
