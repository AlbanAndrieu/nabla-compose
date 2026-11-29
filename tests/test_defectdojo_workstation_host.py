"""Offline contract: workstation-host Generic Findings from ansible-workstation's Lynis/OpenSCAP export."""
import hashlib
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALIDATE = runpy.run_path(str(ROOT / "scripts/security/validate-defectdojo-report.py"))["validate"]


def row(tool, ident, text, severity):
    # Same shape as files/export-defectdojo-findings.py in ansible-workstation.
    return {
        "title": f"{tool} {ident}: {text}",
        "severity": severity,
        "description": f"{tool} finding {ident}.",
        "unique_id_from_tool": "workstation-" + hashlib.sha256(f"{tool}|{ident}|{text}".encode()).hexdigest(),
        "active": True,
        "verified": False,
    }


def report(*rows):
    return {"name": "Nabla workstation host scans", "type": "Workstation Host Scan", "findings": list(rows)}


def check(data, service="workstation-host"):
    VALIDATE(service, "Generic Findings Import", json.dumps(data).encode())


class WorkstationHostImportTests(unittest.TestCase):
    def test_accepts_the_exporter_contract(self):
        check(report(
            row("Lynis", "AUTH-9216", "Check group files", "Medium"),
            row("OpenSCAP", "grub2_password", "Set Boot Loader Password in grub2", "High"),
            row("OpenSCAP", "package_net-snmp_removed", "Uninstall net-snmp Package", "Medium"),
        ))

    def test_rejects_tampered_or_leaky_rows(self):
        good = row("Lynis", "AUTH-9216", "Check group files", "Low")
        bad = [
            {**good, "unique_id_from_tool": "workstation-" + "0" * 64},
            {**good, "severity": "Critical"},
            {**good, "verified": True},
            {**good, "description": "seen on 172.17.0.57"},
            {**good, "description": "mail root@example.com"},
            {**good, "title": "Trivy AUTH-9216: Check group files"},
            {**good, "extra": 1},
        ]
        for finding in bad:
            with self.subTest(finding=finding), self.assertRaises(ValueError):
                check(report(finding))
        with self.assertRaises(ValueError):
            check(report(good, good))
        with self.assertRaises(ValueError):
            check({**report(good), "name": "other"})

    def test_producer_is_scoped(self):
        with self.assertRaises(ValueError):
            check(report(row("Lynis", "AUTH-9216", "x", "Low")), service="nabla-compose")
        with self.assertRaises(ValueError):
            VALIDATE("workstation-host", "Trivy Scan", b'{"Results": []}')


if __name__ == "__main__":
    unittest.main()
