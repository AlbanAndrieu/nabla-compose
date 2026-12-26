#!/usr/bin/env python3
"""Render a suspended, bounded Wapiti staging candidate; never contact Kubernetes or scan."""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
from urllib.parse import urlsplit

NAMESPACE = "ctem-scanners"
NODE_SELECTOR = {
    # Existing Docling pilot identifies the workstation; an operator-owned label gates CTEM.
    "kubernetes.io/hostname": "taloswkws",
    "nabla-andrieu.node-restriction.kubernetes.io/ctem-scanners": "true",
}
RUN_LABEL = "nabla.albandrieu.com/scan-run"
REPORT_CLAIM = "ctem-scanner-reports"
MODULES = "http_headers,cookieflags"
PRIVATE_NETWORKS = tuple(ipaddress.ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
IMAGE_RE = re.compile(r"[a-z0-9][a-z0-9.:-]*/[a-z0-9][a-z0-9._/-]*(?::[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}")
RUN_RE = re.compile(r"manual-[0-9a-f]{32}")
REVIEW_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}")
HOST_RE = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
PATH_RE = re.compile(r"/[A-Za-z0-9._/-]*")
# No interpolated shell text. Arguments follow '--'; no output on the shared pod log.
# The operator must reserve an empty 0700 run directory on the existing retained PVC.
WRAPPER = 'umask 077; contents=$(ls -A /reports); [ -z "$contents" ]; mkdir -p /work/tmp /work/session /work/config /work/cache; exec "$@" > /reports/scanner.log 2>&1'


def staging_endpoint(target: str, address: str) -> tuple[str, str, int]:
    """Require a single named HTTPS staging endpoint and one RFC1918 IPv4."""
    if not isinstance(target, str) or not re.fullmatch(r"https://[a-z0-9.:-]+/[A-Za-z0-9._/-]*", target):
        raise ValueError("invalid staging URL")
    endpoint = urlsplit(target)
    host = endpoint.hostname
    if not host or not HOST_RE.fullmatch(host) or not PATH_RE.fullmatch(endpoint.path):
        raise ValueError("invalid staging endpoint")
    if len(host) > 253 or not any(char.isalpha() for char in host) or "//" in endpoint.path or set(endpoint.path.split("/")) & {".", ".."}:
        raise ValueError("invalid staging scope")
    ip = ipaddress.ip_address(address)
    if not isinstance(ip, ipaddress.IPv4Address) or not any(ip in network for network in PRIVATE_NETWORKS):
        raise ValueError("staging IP must be a single RFC1918 host")
    port = endpoint.port or 443
    if endpoint.port == 0:
        raise ValueError("invalid staging port")
    return host, str(ip), port


def validate_candidate(image: str, run_id: str, review: str) -> None:
    if not IMAGE_RE.fullmatch(image) or "//" in image or ".." in image:
        raise ValueError("reviewed OCI image with digest required")
    if not RUN_RE.fullmatch(run_id) or not REVIEW_RE.fullmatch(review):
        raise ValueError("invalid run or review identifier")


def scanner_container(image: str, target: str) -> dict:
    return {
        "name": "wapiti",
        "image": image,
        "imagePullPolicy": "Always",
        "command": ["/bin/sh", "-ec"],
        "args": [
            WRAPPER,
            "--",
            "wapiti",
            "-u",
            target,
            "--scope",
            "url",
            "-m",
            MODULES,
            "--verify-ssl",
            "1",
            "--no-bugreport",
            "--tasks",
            "1",
            "--depth",
            "1",
            "--max-scan-time",
            "180",
            "--max-attack-time",
            "60",
            "--timeout",
            "10",
            "--store-session",
            "/work/session",
            "--store-config",
            "/work/config",
            "-f",
            "xml",
            "-o",
            "/reports/wapiti.xml",
        ],
        "env": [{"name": "HOME", "value": "/work"}, {"name": "XDG_CACHE_HOME", "value": "/work/cache"}, {"name": "TMPDIR", "value": "/work/tmp"}],
        "resources": {
            "requests": {"cpu": "250m", "memory": "256Mi", "ephemeral-storage": "256Mi"},
            "limits": {"cpu": "1", "memory": "1Gi", "ephemeral-storage": "1Gi"},
        },
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        },
        "volumeMounts": [
            {"name": "tmp", "mountPath": "/work"},
            {"name": "reports", "mountPath": "/reports"},
        ],
    }


def render(image: str, target: str, address: str, run_id: str, review: str) -> dict:
    validate_candidate(image, run_id, review)
    host, ip, port = staging_endpoint(target, address)
    name = f"wapiti-{run_id}"
    labels = {"app.kubernetes.io/name": "ctem-wapiti", RUN_LABEL: run_id}
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": NAMESPACE,
            "labels": labels,
            "annotations": {"nabla.albandrieu.com/review-ref": review, "nabla.albandrieu.com/runtime": "NOT_RUN"},
        },
        "spec": {
            "suspend": True,
            "parallelism": 1,
            "completions": 1,
            "backoffLimit": 0,
            "activeDeadlineSeconds": 300,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "serviceAccountName": "ctem-scanner",
                    "automountServiceAccountToken": False,
                    "enableServiceLinks": False,
                    "restartPolicy": "Never",
                    "nodeSelector": dict(NODE_SELECTOR),
                    "hostAliases": [{"ip": ip, "hostnames": [host]}],
                    "securityContext": {
                        "runAsNonRoot": True,
                        "runAsUser": 10001,
                        "runAsGroup": 10001,
                        "seccompProfile": {"type": "RuntimeDefault"},
                    },
                    "containers": [scanner_container(image, target)],
                    "volumes": [
                        {"name": "tmp", "emptyDir": {"sizeLimit": "512Mi"}},
                        {"name": "reports", "persistentVolumeClaim": {"claimName": REPORT_CLAIM, "readOnly": False}},
                    ],
                },
            },
        },
    }
    # The private pre-existing claim contains a dedicated, precreated run directory.
    job["spec"]["template"]["spec"]["containers"][0]["volumeMounts"][1]["subPath"] = run_id
    policy = {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "NetworkPolicy",
        "metadata": {"name": name, "namespace": NAMESPACE},
        "spec": {
            "podSelector": {"matchLabels": labels},
            "policyTypes": ["Egress"],
            "egress": [{"to": [{"ipBlock": {"cidr": f"{ip}/32"}}], "ports": [{"protocol": "TCP", "port": port}]}],
        },
    }
    return {"apiVersion": "v1", "kind": "List", "items": [policy, job]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--render", action="store_true")
    parser.add_argument("--image", required=True, help="reviewed Wapiti image reference including sha256 digest")
    parser.add_argument("--target", required=True, help="exact, authorized private HTTPS staging URL")
    parser.add_argument("--target-ip", required=True, help="reviewed RFC1918 IPv4 for this hostname")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--review-ref", required=True, help="operator review reference, not proof of authorization")
    args = parser.parse_args()
    try:
        candidate = render(args.image, args.target, args.target_ip, args.run_id, args.review_ref)
    except ValueError:
        print("CTEM_WAPITI_CANDIDATE_REFUSED")
        return 2
    if args.check:
        print("CTEM_WAPITI_CANDIDATE_VALID; SUSPENDED; RUNTIME_NOT_RUN")
    else:
        print(json.dumps(candidate, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
