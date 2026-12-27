#!/usr/bin/env python3
"""Render a suspended TLS/SQL-only GVM preflight on the workstation; no apply."""

from __future__ import annotations

import argparse
import ipaddress
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2]
COMMON = runpy.run_path(str(Path(__file__).with_name("render-ctem-wapiti-job.py")))
IMAGE = "docker.io/library/postgres:18.6-trixie@sha256:edb0c08dc33befd0262ab3b5cf1c4f3f8cfd8b09e88c05b45adee29d6761ddb6"
GATE = ROOT / "config/security/ctem/pg-gvm-runtime-gate.sql"
# Two commands in one connection: verify TLS as well as the read-only gate.
# Deliberately suppress raw libpq errors, which could contain internal details.
WRAPPER = (
    "result=$(psql -X -w -qAt -v ON_ERROR_STOP=1 "
    "-c 'SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()' "
    "-f /contract/gate.sql 2>/dev/null) || { echo GVM_DB_PREFLIGHT_REFUSED; exit 3; }; "
    '[ "$result" = "$(printf \'t\\nSQL_CONTRACT_PASS\')" ] || { echo GVM_DB_PREFLIGHT_REFUSED; exit 3; }; '
    "echo 'GVM_DB_PREFLIGHT_SQL_TLS_PASS; GVMD_RUNTIME_NOT_RUN; SHARED_CLUSTER_DBA_ACCEPTED'"
)


def render(host: str, address: str, run_id: str, review: str) -> dict:
    COMMON["validate_candidate"](IMAGE, run_id, review)
    if len(host) > 253 or not COMMON["HOST_RE"].fullmatch(host) or not any(char.isalpha() for char in host):
        raise ValueError("reviewed PostgreSQL DNS hostname required")
    ip = ipaddress.ip_address(address)
    if not isinstance(ip, ipaddress.IPv4Address) or not any(ip in net for net in COMMON["PRIVATE_NETWORKS"]):
        raise ValueError("single reviewed RFC1918 PostgreSQL address required")
    namespace = COMMON["NAMESPACE"]
    name = f"gvm-db-{run_id}"
    labels = {"app.kubernetes.io/name": "ctem-gvm-db-preflight", COMMON["RUN_LABEL"]: run_id}
    contract = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": name, "namespace": namespace, "labels": labels},
        "immutable": True,
        "data": {"gate.sql": GATE.read_text(encoding="utf-8")},
    }
    policy = {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "NetworkPolicy",
        "metadata": {"name": name, "namespace": namespace},
        "spec": {
            "podSelector": {"matchLabels": labels},
            "policyTypes": ["Egress"],
            "egress": [{"to": [{"ipBlock": {"cidr": f"{ip}/32"}}], "ports": [{"protocol": "TCP", "port": 5432}]}],
        },
    }
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": namespace,
            "labels": labels,
            "annotations": {"nabla.albandrieu.com/review-ref": review, "nabla.albandrieu.com/runtime": "NOT_RUN"},
        },
        "spec": {
            "suspend": True,
            "parallelism": 1,
            "completions": 1,
            "backoffLimit": 0,
            "activeDeadlineSeconds": 60,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "serviceAccountName": "ctem-scanner",
                    "automountServiceAccountToken": False,
                    "enableServiceLinks": False,
                    "restartPolicy": "Never",
                    "nodeSelector": dict(COMMON["NODE_SELECTOR"]),
                    "securityContext": {
                        "runAsNonRoot": True,
                        "runAsUser": 10001,
                        "runAsGroup": 10001,
                        "seccompProfile": {"type": "RuntimeDefault"},
                    },
                    "containers": [
                        {
                            "name": "postgres-preflight",
                            "image": IMAGE,
                            "imagePullPolicy": "Always",
                            "command": ["/bin/sh", "-ec"],
                            "args": [WRAPPER],
                            "env": [
                                {"name": "PGHOST", "value": host},
                                {"name": "PGHOSTADDR", "value": str(ip)},
                                {"name": "PGPORT", "value": "5432"},
                                {"name": "PGUSER", "value": "gvmd_runtime"},
                                {"name": "PGDATABASE", "value": "gvmd"},
                                {"name": "PGSSLMODE", "value": "verify-full"},
                                {"name": "PGGSSENCMODE", "value": "disable"},
                                {"name": "PGSSLROOTCERT", "value": "/pg-ca/ca.crt"},
                                {"name": "PGCONNECT_TIMEOUT", "value": "5"},
                                {"name": "PGOPTIONS", "value": "-c statement_timeout=15000 -c default_transaction_read_only=on"},
                                {
                                    "name": "PGPASSWORD",
                                    "valueFrom": {"secretKeyRef": {"name": "ctem-gvmd-db", "key": "password"}},
                                },
                            ],
                            "resources": {
                                "requests": {"cpu": "50m", "memory": "64Mi", "ephemeral-storage": "32Mi"},
                                "limits": {"cpu": "250m", "memory": "256Mi", "ephemeral-storage": "64Mi"},
                            },
                            "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}},
                            "volumeMounts": [
                                {"name": "contract", "mountPath": "/contract", "readOnly": True},
                                {"name": "pg-ca", "mountPath": "/pg-ca", "readOnly": True},
                            ],
                        }
                    ],
                    "volumes": [
                        {"name": "contract", "configMap": {"name": name}},
                        {"name": "pg-ca", "configMap": {"name": "ctem-gvmd-pg-ca", "items": [{"key": "ca.crt", "path": "ca.crt"}]}},
                    ],
                },
            },
        },
    }
    return {"apiVersion": "v1", "kind": "List", "items": [contract, policy, job]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--render", action="store_true")
    parser.add_argument("--db-host", required=True, help="reviewed hostname matching PostgreSQL certificate SAN")
    parser.add_argument("--db-ip", required=True, help="reviewed RFC1918 IPv4")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--review-ref", required=True)
    args = parser.parse_args()
    try:
        candidate = render(args.db_host, args.db_ip, args.run_id, args.review_ref)
    except (OSError, ValueError):
        print("GVM_DB_PREFLIGHT_CANDIDATE_REFUSED")
        return 2
    if args.check:
        print("GVM_DB_PREFLIGHT_CANDIDATE_VALID; SUSPENDED; RUNTIME_NOT_RUN")
    else:
        print(json.dumps(candidate, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
