#!/usr/bin/env python3
"""Render an inert Talos Amass passive canary; no Kubernetes or target access."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import runpy

# Reuse the canonical placement, identifier, and immutable image validation.
COMMON = runpy.run_path(str(Path(__file__).with_name("render-ctem-wapiti-job.py")))
NAMESPACE = COMMON["NAMESPACE"]
NODE_SELECTOR = COMMON["NODE_SELECTOR"]
RUN_LABEL = COMMON["RUN_LABEL"]
REPORT_CLAIM = COMMON["REPORT_CLAIM"]
FENCE_CLAIM = "ctem-amass-fence"
PG_CA = "/pg-ca/ca.crt"
# No command-line secrets, target overrides, or public log stream.
WRAPPER = 'umask 077; contents=$(ls -A /reports); [ -z "$contents" ]; exec "$@" > /reports/scanner.log 2>&1'


def secret_env(name: str, key: str) -> dict:
    return {"name": name, "valueFrom": {"secretKeyRef": {"name": "ctem-amass-db", "key": key}}}


def render(image: str, run_id: str, review: str, revision: str) -> dict:
    COMMON["validate_candidate"](image, run_id, review)
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("reviewed source commit required")
    labels = {"app.kubernetes.io/name": "ctem-amass", RUN_LABEL: run_id}
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": f"amass-{run_id}",
            "namespace": NAMESPACE,
            "labels": labels,
            "annotations": {
                "nabla.albandrieu.com/review-ref": review,
                "nabla.albandrieu.com/source-revision": revision,
                "nabla.albandrieu.com/runtime": "NOT_RUN",
                "nabla.albandrieu.com/egress": "BLOCKED_PENDING_REVIEW",
            },
        },
        "spec": {
            "suspend": True,
            "parallelism": 1,
            "completions": 1,
            "backoffLimit": 0,
            "activeDeadlineSeconds": 600,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "serviceAccountName": "ctem-scanner",
                    "automountServiceAccountToken": False,
                    "enableServiceLinks": False,
                    "restartPolicy": "Never",
                    "nodeSelector": dict(NODE_SELECTOR),
                    "securityContext": {
                        "runAsNonRoot": True,
                        "runAsUser": 10001,
                        "runAsGroup": 10001,
                        "seccompProfile": {"type": "RuntimeDefault"},
                    },
                    "containers": [
                        {
                            "name": "amass",
                            "image": image,
                            "imagePullPolicy": "Always",
                            "command": ["/bin/sh", "-ec"],
                            "args": [
                                WRAPPER,
                                "--",
                                "python3",
                                "/repo/scripts/security/run-amass-inventory.py",
                                "--amass",
                                "/tools/amass",
                                "--mode",
                                "passive",
                                "--output",
                                "/reports/summary.json",
                                "--private-output",
                                "/reports/candidates.json",
                            ],
                            "env": [
                                {"name": "CTEM_RUNTIME", "value": "talos-workstation"},
                                {"name": "NABLA_SCAN_RUN_ID", "value": run_id},
                                {"name": "GITHUB_SHA", "value": revision},
                                {"name": "AMASS_DB_NAME", "value": "assetdb"},
                                {"name": "AMASS_DB_PORT", "value": "5432"},
                                {"name": "PGSSLMODE", "value": "verify-full"},
                                {"name": "AMASS_PG_CA", "value": PG_CA},
                                {"name": "PGSSLROOTCERT", "value": PG_CA},
                                {"name": "PYTHONDONTWRITEBYTECODE", "value": "1"},
                                {"name": "TMPDIR", "value": "/work"},
                                secret_env("AMASS_DB_HOST", "host"),
                                {"name": "AMASS_DB_USER", "value": "amass"},
                                secret_env("AMASS_DB_PASSWORD", "password"),
                            ],
                            "resources": {
                                "requests": {"cpu": "500m", "memory": "1Gi", "ephemeral-storage": "256Mi"},
                                "limits": {"cpu": "2", "memory": "2Gi", "ephemeral-storage": "1Gi"},
                            },
                            "securityContext": {
                                "allowPrivilegeEscalation": False,
                                "readOnlyRootFilesystem": True,
                                "capabilities": {"drop": ["ALL"]},
                            },
                            "volumeMounts": [
                                {"name": "tmp", "mountPath": "/work"},
                                {"name": "reports", "mountPath": "/reports", "subPath": run_id},
                                {"name": "fence", "mountPath": "/fence"},
                                {"name": "pg-ca", "mountPath": "/pg-ca", "readOnly": True},
                            ],
                        }
                    ],
                    "volumes": [
                        {"name": "tmp", "emptyDir": {"sizeLimit": "512Mi"}},
                        {"name": "reports", "persistentVolumeClaim": {"claimName": REPORT_CLAIM}},
                        {"name": "fence", "persistentVolumeClaim": {"claimName": FENCE_CLAIM}},
                        {"name": "pg-ca", "configMap": {"name": "ctem-amass-pg-ca", "items": [{"key": "ca.crt", "path": "ca.crt"}]}},
                    ],
                },
            },
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--check", action="store_true")
    actions.add_argument("--render", action="store_true")
    parser.add_argument("--image", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--review-ref", required=True)
    parser.add_argument("--source-revision", required=True)
    args = parser.parse_args()
    try:
        candidate = render(args.image, args.run_id, args.review_ref, args.source_revision)
    except ValueError:
        print("CTEM_AMASS_CANDIDATE_REFUSED")
        return 2
    if args.check:
        print("CTEM_AMASS_CANDIDATE_VALID; SUSPENDED; EGRESS_BLOCKED; RUNTIME_NOT_RUN")
    else:
        print(json.dumps(candidate, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
