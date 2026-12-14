"""Synthetic tests for the crypto receipt adapter."""
import importlib.util
from hashlib import sha256
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "crypto_evidence", Path(__file__).resolve().parents[1] /
    "scripts/security/crypto-scan-evidence.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

TEST_CATALOG = {"revision": "abc", "active_refs": {"component:default/example"}}


class CryptoEvidenceTest(unittest.TestCase):
    def test_shared_private_read_preserves_allow_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "report"
            path.touch(mode=0o600)
            self.assertEqual(MODULE.read_private(path, allow_empty=True), b"")
            with self.assertRaises(ValueError):
                MODULE.read_private(path)
            path.write_bytes(b"fixture")
            self.assertEqual(MODULE.read_private(path, 7), b"fixture")
            with self.assertRaises(ValueError):
                MODULE.read_private(path, 6)
            os.link(path, root / "alias")
            with self.assertRaises(ValueError):
                MODULE.read_private(path)

    def test_formats(self):
        self.assertEqual(MODULE.shape("ssh-audit", {"kex": [{"name": "dummy"}]}),
                         "SSH_KEX_LIST_PRESENT")
        self.assertEqual(MODULE.shape("pqcscan-tls", [{"dummy": True}]),
                         "PQC_JSON_UNVALIDATED")
        self.assertEqual(MODULE.shape("cbomkit-theia", {"bomFormat": "CycloneDX",
                         "specVersion": "1.6", "components": []}), "CBOM_ENVELOPE_ONLY")
        for scanner in MODULE.SCANNERS:
            with self.assertRaises(ValueError):
                MODULE.shape(scanner, {})

    def test_stage_and_failed_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receipts = root / "receipts"
            receipts.mkdir(mode=0o700)
            raw = root / "ssh.json"
            raw.write_text(json.dumps({"kex": [{"name": "dummy-secret"}]}))
            raw.chmod(0o600)
            kwargs = dict(entity="component:default/example", revision="abc",
                          catalog=TEST_CATALOG, segment="lan-ssh", version="3.0",
                          observed_at=datetime.now(timezone.utc).isoformat())
            for exit_code, expected in [(0, "STAGED_NOT_VALIDATED"), (2, "INCOMPLETE")]:
                receipt = MODULE.stage("ssh-audit", raw, receipts, exit_code=exit_code, **kwargs)
                self.assertEqual(receipt["status"], expected)
                self.assertNotIn("dummy-secret", json.dumps(receipt))
                report = MODULE.summarize(receipts, datetime.now(timezone.utc), catalog=TEST_CATALOG)
                self.assertIsNone(report["findings"])
                self.assertEqual(report["controls"][0]["coverage"], expected)
                self.assertEqual(report["controls"][1]["coverage"], "NOT_RUN")
            raw.chmod(0o644)
            with self.assertRaises(ValueError):
                MODULE.read_private(raw)

    def test_failure_without_report_supersedes_success(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receipts = root / "receipts"
            receipts.mkdir(mode=0o700)
            raw = root / "ssh.json"
            raw.write_text(json.dumps({"kex": [{"name": "dummy"}]}))
            raw.chmod(0o600)
            kwargs = dict(entity="component:default/example", revision="abc",
                          catalog=TEST_CATALOG, segment="lan-ssh", version="3.0",
                          observed_at=datetime.now(timezone.utc).isoformat())
            MODULE.stage("ssh-audit", raw, receipts, exit_code=0, **kwargs)
            raw.unlink()
            result = MODULE.stage("ssh-audit", raw, receipts, exit_code=124, **kwargs)
            self.assertIsNone(result["sha256"])
            self.assertEqual(result["format_check"], "NO_REPORT")
            self.assertEqual(MODULE.summarize(receipts, datetime.now(timezone.utc), catalog=TEST_CATALOG)
                             ["controls"][0]["coverage"], "INCOMPLETE")

    def test_policy_distinguishes_kex_signature_mac_and_unknown(self):
        value = MODULE.policy_projection("ssh-audit", {
            "kex": [{"name": "mlkem768x25519-sha256"}, {"name": "curve25519-sha256"},
                    {"name": "curve25519-sha256"}],
            "key": [{"name": "ssh-ed25519"}],
            "enc": [{"name": "aes128-ctr"}],
            "mac": [{"name": "hmac-sha1"}, {"name": "untrusted-dummy"}],
        })
        self.assertEqual(value["counts"]["FIPS203_HYBRID_OFFER"], 1)
        self.assertEqual(value["counts"]["CLASSICAL_MIGRATION"], 2)
        self.assertEqual(value["counts"]["MAC_CONTEXT_REVIEW"], 1)
        self.assertEqual(value["counts"]["UNKNOWN_REVIEW"], 1)
        self.assertFalse(value["negotiation_verified"])
        self.assertNotIn("untrusted-dummy", json.dumps(value))

    def test_cbom_and_pqc_are_not_certified(self):
        data = {"components": [
            {"type": "cryptographic-asset", "name": "ML-KEM-768",
             "cryptoProperties": {"assetType": "algorithm",
                                  "algorithmProperties": {"primitive": "kem"}}},
            {"type": "cryptographic-asset", "name": "dummy-private-key",
             "cryptoProperties": {"assetType": "related-crypto-material"}},
        ]}
        cbom = MODULE.policy_projection("cbomkit-theia", data)
        self.assertEqual(cbom["counts"], {"FIPS203_ALGORITHM_INVENTORY": 1})
        self.assertNotIn("dummy-private-key", json.dumps(cbom))
        pqc = MODULE.policy_projection("pqcscan-tls", {"supported": ["ML-KEM-768"]})
        self.assertEqual(pqc["basis"], "UNVALIDATED_FORMAT")
        self.assertEqual(pqc["counts"], {})
        self.assertFalse(pqc["compliance_verified"])


    def test_cbom_symmetric_and_signature_inventory(self):
        assets = []
        for name, primitive in (("AES-256-GCM", "ae"), ("RC4", "stream-cipher"),
                                ("AES-128", "block-cipher"), ("SLH-DSA-SHA2-256s", "signature")):
            assets.append({"type": "cryptographic-asset", "name": name,
                           "cryptoProperties": {"assetType": "algorithm",
                                                "algorithmProperties": {"primitive": primitive}}})
        report = MODULE.policy_projection("cbomkit-theia", {"components": assets})
        self.assertEqual(report["counts"], {"MODERN_INVENTORY": 1, "FIPS205_ALGORITHM_INVENTORY": 1,
                                            "LEGACY_REVIEW": 1, "PQ_MARGIN_REVIEW": 1})
        self.assertFalse(report["compliance_verified"])

    def test_cbom_nested_certificates_protocols_kdf_no_secrets(self):
        def asset(kind, **fields):
            return {"type": "cryptographic-asset", "name": "PRIVATE_NAME",
                    "cryptoProperties": {"assetType": kind, **fields}}
        stamp = datetime(2026, 12, 14, tzinfo=timezone.utc)
        data = {"metadata": {"component": {"type": "application", "components": [
            asset("certificate", certificateProperties={
                "notValidBefore": "2025-01-01T00:00:00Z",
                "notValidAfter": "2026-12-01T00:00:00Z",
                "subjectName": "PRIVATE_SUBJECT"}),
            asset("protocol", protocolProperties={"type": "tls", "version": "1.0"}),
            {"type": "cryptographic-asset", "name": "Argon2id",
             "cryptoProperties": {"assetType": "algorithm",
                                  "algorithmProperties": {"primitive": "kdf"}}},
            asset("related-crypto-material", relatedCryptoMaterialProperties={
                "type": "private-key", "value": "PRIVATE_KEY"}),
        ]}}}
        report = MODULE.policy_projection("cbomkit-theia", data, observed_at=stamp)
        self.assertEqual(report["counts"], {"CERTIFICATE_INVENTORY": 1,
                                            "CERTIFICATE_EXPIRED_REVIEW": 1,
                                            "LEGACY_REVIEW": 1, "KDF_PARAMETERS_REVIEW": 1})
        self.assertEqual(report["missing_or_invalid_fields"], 0)
        self.assertNotIn("PRIVATE_", json.dumps(report))
        self.assertFalse(report["negotiation_verified"])

    def test_cbom_missing_and_expiring_certificate(self):
        stamp = datetime(2026, 12, 14, tzinfo=timezone.utc)
        report = MODULE.policy_projection("cbomkit-theia", {"components": [
            {"type": "cryptographic-asset", "cryptoProperties": {"assetType": "certificate",
             "certificateProperties": {"notValidBefore": "2026-01-01T00:00:00Z",
                                       "notValidAfter": "2026-12-20T00:00:00Z"}}},
            {"type": "cryptographic-asset", "cryptoProperties": {"assetType": "protocol"}},
        ]}, observed_at=stamp)
        self.assertEqual(report["counts"], {"CERTIFICATE_INVENTORY": 1,
                                            "CERTIFICATE_EXPIRING_REVIEW": 1})
        self.assertEqual(report["missing_or_invalid_fields"], 1)
        with self.assertRaises(ValueError):
            MODULE.shape("cbomkit-theia", {"bomFormat": "CycloneDX", "specVersion": "1.7"})
        self.assertEqual(MODULE.policy_projection("cbomkit-theia", {"components": []})
                         ["missing_or_invalid_fields"], 1)

    def test_cbom_depth_bounded(self):
        data = {"type": "application"}
        for _ in range(66):
            data = {"type": "application", "components": [data]}
        with self.assertRaisesRegex(ValueError, "depth"):
            MODULE.policy_projection("cbomkit-theia", {"components": [data]})

    def test_private_pqc_tls_reuses_pinned_contract(self):
        target = "private.example:443"
        raw = {"version": "0.8.0", "scan_type": "Tls", "results": [{"Tls": {
            "targetspec": {"host": "private.example", "port": 443},
            "error": None, "pqc_supported": True,
            "hybrid_algos": ["X25519MLKEM768"], "pqc_algos": []}}]}
        projection = MODULE.policy_projection("pqcscan-tls", raw, expected_target=target)
        self.assertEqual(projection["basis"], "PQC_TLS_ADVERTISED_ONLY")
        self.assertEqual(projection["counts"], {"FIPS203_HYBRID_OFFER": 1})
        self.assertNotIn(target, json.dumps(projection))
        self.assertFalse(projection["negotiation_verified"])
        for wrong in ("other.example:443", "private.example:0"):
            with self.assertRaises(ValueError):
                MODULE.policy_projection("pqcscan-tls", raw, expected_target=wrong)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receipts = root / "receipts"
            receipts.mkdir(mode=0o700)
            path = root / "raw.json"
            path.write_text(json.dumps(raw))
            path.chmod(0o600)
            kwargs = dict(entity="component:default/example", revision="abc",
                          catalog=TEST_CATALOG, segment="origin", version="0.8.0",
                          observed_at=datetime.now(timezone.utc).isoformat(),
                          exit_code=0, expected_target=target)
            receipt = MODULE.stage("pqcscan-tls", path, receipts, **kwargs)
            self.assertEqual(receipt["policy"]["basis"], "PQC_TLS_ADVERTISED_ONLY")
            self.assertNotIn(target, json.dumps(receipt))
            report = MODULE.summarize(receipts, datetime.now(timezone.utc), catalog=TEST_CATALOG)
            self.assertEqual(report["policy"]["counts"], {"FIPS203_HYBRID_OFFER": 1})
            raw["results"][0]["Tls"]["error"] = "PRIVATE_ERROR"
            path.write_text(json.dumps(raw))
            result = MODULE.stage("pqcscan-tls", path, receipts, **kwargs)
            self.assertEqual(result["status"], "INCOMPLETE")
            self.assertNotIn("PRIVATE_ERROR", json.dumps(result))

    def test_private_pqc_tls_absence_not_negotiation(self):
        raw = {"version": "0.8.0", "scan_type": "Tls", "results": [{"Tls": {
            "targetspec": {"host": "private.example", "port": 443},
            "error": None, "pqc_supported": False, "hybrid_algos": [], "pqc_algos": []}}]}
        projection = MODULE.policy_projection("pqcscan-tls", raw, expected_target="private.example:443")
        self.assertEqual(projection["counts"], {"PQC_NO_GROUP_OFFER_REVIEW": 1,
                                                "PQC_HYBRID_NOT_INDICATED_REVIEW": 1})
        raw["results"].clear()
        with self.assertRaises(ValueError):
            MODULE.policy_projection("pqcscan-tls", raw, expected_target="private.example:443")

    def test_digest_verified_and_disabled_entities_not_eligible(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "entities.json"
            entity = {"kind": "Component", "entityRef": "component:default/example",
                      "metadata": {"labels": {"albandrieu.com/operational-state": "active"}}}
            payload = {"schemaVersion": 2, "model": "backstage", "entities": [entity]}
            canonical = json.dumps([entity], sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=False).encode()
            payload["catalogRevision"] = "sha256:" + sha256(canonical).hexdigest()
            target.write_text(json.dumps(payload), encoding="utf-8")
            result = MODULE.load_catalog(target)
            self.assertEqual(result["active_refs"], {"component:default/example"})
            self.assertEqual(result["revision"], payload["catalogRevision"])

            entity["metadata"]["labels"]["albandrieu.com/operational-state"] = "disabled"
            payload["catalogRevision"] = "sha256:" + sha256(
                json.dumps([entity], sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False).encode()).hexdigest()
            target.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(MODULE.load_catalog(target)["active_refs"], set())
            payload["catalogRevision"] = "sha256:" + "0" * 64
            target.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                MODULE.load_catalog(target)
            alias = Path(folder) / "symlink.json"
            alias.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "invalid V2 catalog"):
                MODULE.load_catalog(alias)

    def test_unbound_or_revision_stale_receipt_is_not_aggregated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receipts = root / "receipts"
            receipts.mkdir(mode=0o700)
            raw = root / "ssh.json"
            raw.write_text(json.dumps({"kex": [{"name": "mlkem768x25519-sha256"}]}))
            raw.chmod(0o600)
            kwargs = dict(entity="component:default/example", revision="abc",
                          segment="lan-ssh", version="3.0", exit_code=0,
                          observed_at=datetime.now(timezone.utc).isoformat())
            MODULE.stage("ssh-audit", raw, receipts, catalog=TEST_CATALOG, **kwargs)
            with self.assertRaisesRegex(ValueError, "unbound catalog"):
                MODULE.stage("ssh-audit", raw, receipts, catalog={
                    "revision": "abc", "active_refs": set()
                }, **kwargs)

            drift = MODULE.summarize(receipts, datetime.now(timezone.utc), catalog={
                "revision": "new-digest", "active_refs": {"component:default/example"}
            })
            self.assertEqual(drift["controls"][0]["coverage"], "CATALOG_DRIFT")
            self.assertIsNone(drift["policy"]["counts"])
            self.assertFalse(drift["runtime_binding_verified"])
            unbound = MODULE.summarize(receipts, datetime.now(timezone.utc), catalog={
                "revision": "abc", "active_refs": set()
            })
            self.assertEqual(unbound["controls"][0]["coverage"], "ENTITY_UNBOUND")
            self.assertIsNone(unbound["policy"]["counts"])

    def test_missing_is_not_run(self):
        with tempfile.TemporaryDirectory() as folder:
            report = MODULE.summarize(Path(folder) / "missing", datetime.now(timezone.utc),
                                      catalog=TEST_CATALOG)
            self.assertTrue(all(x["coverage"] == "NOT_RUN" for x in report["controls"]))


if __name__ == "__main__":
    unittest.main()
