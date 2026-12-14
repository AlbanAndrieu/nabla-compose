"""Offline tests for effective TrueNAS SSH crypto; never touch a host."""
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "ssh_policy", Path(__file__).resolve().parents[1] /
    "scripts/truenas/check-ssh-crypto-policy.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

BASELINE = """kexalgorithms mlkem768x25519-sha256
ciphers aes256-gcm@openssh.com
macs hmac-sha2-512-etm@openssh.com
hostkeyalgorithms ssh-ed25519,rsa-sha2-512
pubkeyacceptedalgorithms sk-ssh-ed25519@openssh.com,rsa-sha2-256
casignaturealgorithms ssh-ed25519
requiredrsasize 3072
"""


class TrueNasSshCryptoTest(unittest.TestCase):
    def test_strict_config_is_not_negotiation(self):
        report = MODULE.project(BASELINE)
        self.assertTrue(report["hybrid_only_configured"])
        self.assertFalse(report["legacy_configured"])
        self.assertFalse(report["negotiation_verified"])
        self.assertFalse(report["match_context_verified"])

    def test_legacy_and_classical_fallback(self):
        report = MODULE.project(BASELINE.replace(
            "aes256-gcm@openssh.com", "aes128-cbc,aes256-gcm@openssh.com").replace(
            "mlkem768x25519-sha256", "mlkem768x25519-sha256,curve25519-sha256"))
        self.assertTrue(report["legacy_configured"])
        self.assertFalse(report["hybrid_only_configured"])
        self.assertTrue(report["hybrid_kex_configured"])

    def test_missing_and_duplicate_roles_fail(self):
        for value in (BASELINE.replace("macs hmac-sha2-512-etm@openssh.com\n", ""),
                      BASELINE + "ciphers none\n"):
            with self.assertRaises(ValueError):
                MODULE.project(value)

    def test_only_supported_setting_and_response_discarded(self):
        old = MODULE.project(BASELINE.replace("aes256-gcm@openssh.com", "aes128-cbc"))
        new = MODULE.project(BASELINE)
        with patch.object(MODULE.subprocess, "run") as call, \
                patch.object(MODULE, "effective", return_value=new):
            self.assertEqual(MODULE.clear_weak_ciphers("midclt", "sshd", old), new)
            commands = [item.args[0] for item in call.call_args_list]
            self.assertEqual(commands, [["sshd", "-t"],
                ["midclt", "call", "ssh.update", '{"weak_ciphers":[]}'], ["sshd", "-t"]])
            self.assertTrue(all(item.kwargs["stdout"] == subprocess.DEVNULL
                                for item in call.call_args_list))
        with patch.object(MODULE.subprocess, "run") as call:
            self.assertEqual(MODULE.clear_weak_ciphers("midclt", "sshd", new), new)
            call.assert_not_called()
