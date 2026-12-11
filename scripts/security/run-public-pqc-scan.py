#!/usr/bin/env python3
"""Post-quantum key exchange support of the public TLS frontends (pqcscan).

Without a hybrid or post-quantum group (X25519MLKEM768...), recorded traffic can
be decrypted once a quantum computer breaks X25519/ECDH ("harvest now, decrypt
later"): a low-severity finding. Only the host, the verdict and the algorithm
names are kept; pqcscan error texts carry the resolved IP and are dropped.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ATTRIBUTION = runpy.run_path(str(HERE / "scan_attribution.py"))
# Same reviewed frontends as the testssl.sh audit.
TARGETS = runpy.run_path(str(HERE / "run-public-tls-audit.py"))["TARGETS"]


def names(values: object) -> list[str]:
    return sorted(str(v) for v in values) if isinstance(values, list) else []


def project(raw: dict) -> list[dict]:
    rows = []
    for result in raw.get("results", []):
        tls = result.get("Tls") if isinstance(result, dict) else None
        if not isinstance(tls, dict):
            raise ValueError("unexpected pqcscan row")
        spec = tls.get("targetspec") or {}
        row = {"target": f"{spec.get('host')}:{spec.get('port')}"}
        if tls.get("error") is not None:
            row.update(status="CONNECT_ERROR")
        else:
            row.update(status="OBSERVED_NOT_CERTIFIED", pqc_supported=bool(tls.get("pqc_supported")),
                       hybrid_algos=names(tls.get("hybrid_algos")), pqc_algos=names(tls.get("pqc_algos")),
                       severity="info" if tls.get("pqc_supported") else "low")
        rows.append(row)
    return sorted(rows, key=lambda r: r["target"])


def scan(scanner: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="ctem-pqc-") as folder:
        targets, output = Path(folder, "targets.txt"), Path(folder, "pqcscan.json")
        targets.write_text("\n".join(TARGETS) + "\n", encoding="utf-8")
        done = subprocess.run([str(scanner), "tls-scan", "-T", str(targets), "-o", str(output)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300, check=False)
        if done.returncode != 0 or not output.is_file():
            return {"scan_run_ref": ATTRIBUTION["scan_run_ref"]("pqcscan-tls"), "status": "INCOMPLETE", "results": []}
        rows = project(json.loads(output.read_text(encoding="utf-8")))
    complete = len(rows) == len(TARGETS) and all(r["status"] != "CONNECT_ERROR" for r in rows)
    return {"scan_run_ref": ATTRIBUTION["scan_run_ref"]("pqcscan-tls"),
            "status": "OBSERVED_NOT_CERTIFIED" if complete else "INCOMPLETE", "results": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scanner", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = scan(args.scanner.resolve())
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    without = sum(r.get("severity") == "low" for r in report["results"])
    print(f"pqc_targets={len(report['results'])} without_pqc_kex={without} status={report['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
