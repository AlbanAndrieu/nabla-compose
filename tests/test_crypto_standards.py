"""Crypto standards ratings: SSH baseline, ANSSI 2026-12 notice, TLS and PQC merge."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
STD = runpy.run_path(str(ROOT / "scripts/security/crypto_standards.py"))
TABLE = STD["load_standards"]()
PQC = runpy.run_path(str(ROOT / "scripts/security/pqc_tls_contract.py"))
RATE = ROOT / "scripts/security/rate-public-crypto.py"


def ssh(kex, keys, enc=("aes256-gcm@openssh.com",), mac=("hmac-sha2-256-etm@openssh.com",)):
    return {"kex": [{"algorithm": k} for k in kex],
            "key": [{"algorithm": k, **({"keysize": b} if b else {})} for k, b in keys],
            "enc": [{"algorithm": e} for e in enc], "mac": [{"algorithm": m} for m in mac]}


def ids(report):
    return {(f["id"], f.get("algorithm"), f["severity"]) for f in report["findings"]}


class SshStandardsTest(unittest.TestCase):
    def test_the_standards_file_parses_and_rates_what_a_standard_rejects(self):
        self.assertEqual(TABLE[("kex", "diffie-hellman-group14-sha1")]["severity"], "CRITICAL")
        self.assertIsNone(TABLE[("kex", "ecdh-sha2-nistp256")]["severity"])
        self.assertEqual(TABLE[("kex", "mlkem768x25519-sha256")]["anssi26"], "pq-transitional")

    def test_sha1_rsa_and_md5_are_critical_and_cbc_medium(self):
        report = STD["rate_ssh"](ssh(["mlkem768x25519-sha256", "diffie-hellman-group14-sha1"],
                                     [("ssh-rsa", 4096), ("ssh-rsa-cert-v01@openssh.com", 4096)],
                                     enc=["aes128-cbc"], mac=["hmac-sha1-etm@openssh.com", "hmac-md5"]), TABLE)
        self.assertEqual(ids(report), {
            ("ssh-rejected-algorithm", "diffie-hellman-group14-sha1", "CRITICAL"),
            ("ssh-rejected-algorithm", "ssh-rsa", "CRITICAL"),
            ("ssh-rejected-algorithm", "ssh-rsa-cert-v01@openssh.com", "CRITICAL"),
            ("ssh-rejected-algorithm", "hmac-sha1-etm@openssh.com", "CRITICAL"),
            ("ssh-rejected-algorithm", "hmac-md5", "CRITICAL"),
            ("ssh-rejected-algorithm", "aes128-cbc", "MEDIUM")})
        self.assertEqual(report["findings"][0]["severity"], "CRITICAL")

    def test_sntrup_alone_is_no_longer_post_quantum(self):
        report = STD["rate_ssh"](ssh(["sntrup761x25519-sha512@openssh.com", "curve25519-sha256"],
                                     [("ssh-ed25519", None)]), TABLE)
        self.assertEqual(ids(report), {("ssh-no-pqc-kex", None, "HIGH"), ("ssh-kex-below-anssi", None, "MEDIUM"),
                                       ("ssh-hostkey-below-anssi", None, "MEDIUM")})

    def test_mlkem_hybrid_and_large_keys_pass(self):
        report = STD["rate_ssh"](ssh(["mlkem768x25519-sha256", "curve25519-sha256"],
                                     [("ssh-ed25519", None), ("rsa-sha2-512", 4096)]), TABLE)
        self.assertEqual(report, {"findings": [], "unrated": []})

    def test_classical_p384_needs_only_the_hybrid(self):
        report = STD["rate_ssh"](ssh(["ecdh-sha2-nistp384", "made-up-kex@example"],
                                     [("ecdsa-sha2-nistp384", None)]), TABLE)
        self.assertEqual(ids(report), {("ssh-no-pqc-kex", None, "HIGH")})
        self.assertEqual(report["unrated"], ["kex:made-up-kex@example"])

    def test_short_rsa_host_keys(self):
        report = STD["rate_ssh"](ssh(["mlkem768x25519-sha256"], [("rsa-sha2-512", 1024)]), TABLE)
        self.assertIn(("ssh-rsa-key-too-short", "rsa-sha2-512", "CRITICAL"), ids(report))
        report = STD["rate_ssh"](ssh(["mlkem768x25519-sha256"], [("rsa-sha2-512", 2048)]), TABLE)
        self.assertEqual(ids(report), {("ssh-hostkey-below-anssi", None, "MEDIUM")})

    def test_malformed_reports_fail_closed(self):
        for bad in ([], {"kex": []}, ssh([""], [])):
            with self.assertRaises(ValueError):
                STD["rate_ssh"](bad, TABLE)


class TlsStandardsTest(unittest.TestCase):
    def rate(self, **rows):
        return {(f["id"], f["severity"]) for f in STD["rate_testssl"](
            [{"id": k, "severity": "INFO", "finding": v} for k, v in rows.items()])}

    def test_baseline_breaches_are_critical(self):
        self.assertEqual(self.rate(TLS1="offered (deprecated)", TLS1_1="not offered",
                                   cipherlist_3DES_IDEA="offered", cert_signatureAlgorithm="SHA1 with RSA",
                                   cert_keySize="RSA 1024 bits (exponent is 65537)"), {
            ("tls-legacy-protocol", "CRITICAL"), ("tls-64bit-block-cipher", "CRITICAL"),
            ("cert-weak-signature", "CRITICAL"), ("cert-key-too-short", "CRITICAL")})

    def test_anssi_sizes_are_medium(self):
        self.assertEqual(self.rate(cert_keySize="EC 256 bits (curve P-256)", TLS1_3="not offered",
                                   FS_ECDHE_curves="prime256v1 X25519"), {
            ("cert-key-below-anssi", "MEDIUM"), ("tls13-not-offered", "MEDIUM"), ("tls-group-below-anssi", "MEDIUM")})
        self.assertEqual(self.rate(**{"cert_keySize <hostCert#1>": "RSA 2048 bits"}), {("cert-key-below-anssi", "MEDIUM")})

    def test_compliant_endpoint_gives_nothing(self):
        self.assertEqual(self.rate(TLS1="not offered", TLS1_3="offered with final",
                                   cert_signatureAlgorithm="SHA256 with RSA", cert_keySize="RSA 4096 bits",
                                   FS_ECDHE_curves="prime256v1 secp384r1 X25519"), set())
        self.assertEqual(self.rate(cert_keySize="EC 384 bits (curve P-384)", FS_ECDHE_curves="X25519MLKEM768"), set())


class PqcAndMergeTest(unittest.TestCase):
    def test_anssi_levels_of_hybrid_groups(self):
        self.assertEqual(PQC["support"](True, ["SECP384R1MLKEM1024", "X25519MLKEM768"], [])["anssi"], "pq-hybrid")
        self.assertEqual(PQC["support"](True, [], ["MLKEM768"])["severity"], "high")

    def test_merge_and_exit_code(self):
        tls = {"results": [
            {"target": "a.example:443", "crypto_policy": [{"id": "tls-group-below-anssi", "severity": "MEDIUM"}]},
            {"target": "b.example:443", "crypto_policy": [{"id": "tls-legacy-protocol", "severity": "CRITICAL"}]}]}
        pqc = {"results": [
            {"target": "a.example:443", "status": "OBSERVED_NOT_CERTIFIED", "anssi": "pq-transitional"},
            {"target": "b.example:443", "status": "OBSERVED_NOT_CERTIFIED", "anssi": "missing"}]}
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "tls.json").write_text(json.dumps(tls))
            Path(folder, "pqc.json").write_text(json.dumps(pqc))
            done = subprocess.run([sys.executable, str(RATE), "--tls", f"{folder}/tls.json",
                                   "--pqc", f"{folder}/pqc.json"], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("| b.example:443 | tls-legacy-protocol | CRITICAL |", done.stdout)
        self.assertIn("| b.example:443 | tls-no-pqc-kex | HIGH |", done.stdout)
        self.assertNotIn("tls-group-below-anssi", done.stdout)
        self.assertIn("| a.example:443 | tls-pqc-transitional | INFO |", done.stdout)


if __name__ == "__main__":
    unittest.main()
