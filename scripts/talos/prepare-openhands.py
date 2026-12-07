#!/usr/bin/env python3
"""Préflight déterministe du pilote OpenHands ; aucun appel Kubernetes ni réseau."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[2]
CANDIDATE = ROOT / "kubernetes/openhands"
NAMESPACE = "openhands"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
NODE_SELECTOR = {"node-role.nabla/factory-control": "true"}
SCHEDULER_FIELDS = {"serviceAccountName", "automountServiceAccountToken", "securityContext", "containers", "nodeSelector", "volumes"}
CONTAINER_FIELDS = {"name", "image", "imagePullPolicy", "securityContext", "ports", "env", "startupProbe", "livenessProbe", "readinessProbe", "resources", "volumeMounts"}
EXPECTED_ENV = {
    "PORT": "8000", "AGENT_SERVER_PORT": "18000", "AUTOMATION_PORT": "18001",
    # Opt-out télémétrie complet (navigateur, agent-server, carte de coûts LiteLLM).
    "DO_NOT_TRACK": "1", "VITE_DO_NOT_TRACK": "1", "AGENT_CANVAS_DISABLE_TELEMETRY": "1",
    "OH_TELEMETRY_EXPORTER": "none", "LITELLM_LOCAL_MODEL_COST_MAP": "True",
}
# Seuls secrets admis : les deux clés générées à l'installation, jamais une valeur.
EXPECTED_SECRET_ENV = {
    "OH_SECRET_KEY": {"secretKeyRef": {"name": "openhands-keys", "key": "ohSecretKey"}},
    "OH_SESSION_API_KEYS_0": {"secretKeyRef": {"name": "openhands-keys", "key": "sessionApiKey"}},
}
EXPECTED_VOLUME = {"name": "openhands-state", "persistentVolumeClaim": {"claimName": "openhands-state"}}
EXPECTED_MOUNTS = [
    {"name": "openhands-state", "mountPath": "/home/openhands/.openhands", "subPath": "openhands"},
    {"name": "openhands-state", "mountPath": "/home/openhands/workspace", "subPath": "workspace"},
]
EXPECTED_POD_SECURITY = {"fsGroup": 10001, "runAsGroup": 10001, "runAsNonRoot": True, "runAsUser": 10001, "seccompProfile": {"type": "RuntimeDefault"}}
EXPECTED_CONTAINER_SECURITY = {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}, "privileged": False, "readOnlyRootFilesystem": False}
EXPECTED_LABELS = {"app.kubernetes.io/name": "agent-canvas", "app.kubernetes.io/instance": "openhands"}


class Refused(ValueError):
    """Le contrat est incomplet ou modifié ; aucune préparation publiable."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Refused(message)


def command(executable: str, *args: str, cwd: Path | None = None) -> str:
    # Les exécutables sont résolus localement, pas de shell ni de commande Kubernetes.
    resolved = shutil.which(executable)
    require(resolved is not None, f"outil absent : {executable}")
    return subprocess.run(  # noqa: S603
        [str(Path(resolved).resolve()), *args], cwd=cwd, check=True, capture_output=True, text=True, timeout=90
    ).stdout


def load_lock() -> dict:
    lock = json.loads((CANDIDATE / "source-lock.json").read_text())
    require(lock["repository"] == "https://github.com/OpenHands/OpenHands", "source inattendue")
    require(re.fullmatch(r"[0-9a-f]{40}", lock["commit"]) is not None, "révision invalide")
    require(lock["chart"] == "helm/agent-canvas", "chemin chart inattendu")
    require(lock["image"] == f"ghcr.io/openhands/agent-canvas:sha-{lock['commit'][:7]}", "tag image non lié à la révision")
    require(DIGEST.fullmatch(lock.get("image_digest") or "") is not None, "digest OCI manquant/invalide")
    require(set(lock["image_platforms"]) == set(lock["image_config_digests"]) == {"linux/amd64", "linux/arm64"}, "plateformes OCI inattendues")
    require(all(DIGEST.fullmatch(v) for group in ("image_platforms", "image_config_digests") for v in lock[group].values()), "digest de plateforme invalide")
    # DEPLOYED après l'installation autorisée du 06/12 ; toute autre valeur est refusée.
    require(lock["activation"] in ("NOT_RUN", "DEPLOYED"), "activation inattendue")
    return lock


def image_ref(lock: dict) -> str:
    return f"{lock['image']}@{lock['image_digest']}"


def verify_source(checkout: Path, lock: dict) -> Path:
    require(command("git", "rev-parse", "HEAD", cwd=checkout).strip() == lock["commit"], "HEAD amont différent du lock")
    require(not command("git", "status", "--porcelain", "--untracked-files=all", "--ignored", "--", lock["chart"], cwd=checkout).strip(), "chart modifié ou fichiers additionnels")
    chart = checkout / lock["chart"]
    metadata = yaml.safe_load((chart / "Chart.yaml").read_text())
    require(metadata["version"] == lock["chart_version"] and str(metadata["appVersion"]) == lock["app_version"], "versions du chart différentes")
    return chart


def validate_network_policy(raw: str) -> None:
    namespace, policy = list(yaml.safe_load_all(raw))
    require(
        namespace
        == {
            "apiVersion": "v1",
            "kind": "Namespace",
            "metadata": {
                "name": NAMESPACE,
                "labels": {"pod-security.kubernetes.io/enforce": "restricted", "pod-security.kubernetes.io/audit": "restricted", "pod-security.kubernetes.io/warn": "restricted"},
            },
        },
        "namespace PSA non conforme",
    )
    require(
        policy
        == {
            "apiVersion": "networking.k8s.io/v1",
            "kind": "NetworkPolicy",
            "metadata": {"name": "deny-all", "namespace": NAMESPACE},
            "spec": {"podSelector": {}, "policyTypes": ["Ingress", "Egress"], "ingress": [], "egress": []},
        },
        "deny-all non conforme",
    )


def validate_service(doc: dict, headless: bool) -> None:
    spec = doc["spec"]
    expected = {"type": "ClusterIP", "ports": [{"name": "http", "port": 8000, "targetPort": "http", "protocol": "TCP"}], "selector": EXPECTED_LABELS}
    if headless:
        expected.update({"clusterIP": "None", "publishNotReadyAddresses": True})
    require(spec == expected, "Service non privé ou ports/sélecteur inattendus")
    require(not doc["metadata"].get("annotations"), "annotations de Service inattendues")


def validate_container(cont: dict, lock: dict) -> None:
    require(set(cont) == CONTAINER_FIELDS and cont["name"] == "agent-canvas", "conteneur/commande supplémentaire")
    require(cont["image"] == image_ref(lock), "image non épinglée au digest du lock")
    require(cont["imagePullPolicy"] == "IfNotPresent", "politique image inattendue")
    require(cont["securityContext"] == EXPECTED_CONTAINER_SECURITY, "sécurité conteneur non conforme")
    require(cont["ports"] == [{"name": "http", "containerPort": 8000, "protocol": "TCP"}], "port conteneur inattendu")
    plain = [e for e in cont["env"] if set(e) == {"name", "value"}]
    secret = [e for e in cont["env"] if set(e) == {"name", "valueFrom"}]
    require(
        len(plain) + len(secret) == len(cont["env"]) == len(EXPECTED_ENV) + len(EXPECTED_SECRET_ENV)
        and {e["name"]: e["value"] for e in plain} == EXPECTED_ENV
        and {e["name"]: e["valueFrom"] for e in secret} == EXPECTED_SECRET_ENV,
        "variables ou secrets inattendus",
    )
    require(cont["volumeMounts"] == EXPECTED_MOUNTS, "montages inattendus")
    require(cont["resources"] == {"limits": {"cpu": "2", "memory": "4Gi"}, "requests": {"cpu": "500m", "memory": "1Gi"}}, "ressources inattendues")
    for probe in ("startupProbe", "livenessProbe", "readinessProbe"):
        spec = cont[probe]
        require(
            set(spec) <= {"httpGet", "periodSeconds", "timeoutSeconds", "failureThreshold", "initialDelaySeconds"} and spec.get("httpGet") == {"path": "/alive", "port": "http"},
            f"{probe} non conforme",
        )


def validate_statefulset(doc: dict, lock: dict) -> None:
    spec = doc["spec"]
    require(spec["replicas"] == 1 and spec["serviceName"] == "openhands-headless", "réplique/svc inattendu")
    require(set(spec) == {"serviceName", "replicas", "podManagementPolicy", "updateStrategy", "selector", "template"}, "StatefulSet non prévu")
    require(spec["selector"] == {"matchLabels": EXPECTED_LABELS}, "sélecteur StatefulSet inattendu")
    template = spec["template"]
    require(not template["metadata"].get("annotations"), "annotation de pod inattendue")
    pod = template["spec"]
    require(set(pod) == SCHEDULER_FIELDS, "champs pod additionnels (host, sidecar ou accès imprévu)")
    require(pod["serviceAccountName"] == NAMESPACE and pod["automountServiceAccountToken"] is False, "jeton Kubernetes autorisé")
    require(pod["securityContext"] == EXPECTED_POD_SECURITY, "sécurité pod non conforme")
    require(pod["nodeSelector"] == NODE_SELECTOR, "placement CPU non conforme")
    require(pod["volumes"] == [EXPECTED_VOLUME], "volume hôte ou PVC inattendu")
    require(len(pod["containers"]) == 1, "sidecar/conteneur supplémentaire")
    validate_container(pod["containers"][0], lock)


def validate_render(raw: str, lock: dict) -> None:
    docs = [d for d in yaml.safe_load_all(raw) if d is not None]
    by_key = {(d["kind"], d["metadata"]["name"]): d for d in docs}
    require(
        len(docs) == len(by_key) == 4 and set(by_key) == {("ServiceAccount", NAMESPACE), ("Service", NAMESPACE), ("Service", "openhands-headless"), ("StatefulSet", NAMESPACE)},
        "objet inattendu (RBAC, Ingress, Secret ou autre)",
    )
    require(all(d["metadata"].get("namespace") == NAMESPACE for d in docs), "objet hors namespace")
    require(all(d["apiVersion"] == ("apps/v1" if d["kind"] == "StatefulSet" else "v1") for d in docs), "version Kubernetes inattendue")
    account = by_key[("ServiceAccount", NAMESPACE)]
    require(account["automountServiceAccountToken"] is False and set(account) == {"apiVersion", "kind", "metadata", "automountServiceAccountToken"}, "ServiceAccount non conforme")
    require(not account["metadata"].get("annotations"), "annotation de ServiceAccount inattendue")
    validate_service(by_key[("Service", NAMESPACE)], False)
    validate_service(by_key[("Service", "openhands-headless")], True)
    validate_statefulset(by_key[("StatefulSet", NAMESPACE)], lock)


AGENT_IMAGE = re.compile(r"ghcr\.io/openhands/agent-server:[0-9.]+-python@sha256:[0-9a-f]{64}")
AGENT_ENV_VALUES = {
    "OPENHANDS_AGENT_SERVER_CONFIG_PATH": "/run/secrets/agent-server/config.json",
    "OH_CONVERSATION_RUNTIME": "local", "DO_NOT_TRACK": "1", "OH_TELEMETRY_EXPORTER": "none", "LITELLM_LOCAL_MODEL_COST_MAP": "True",
}
# Plus strict que le canvas : rootfs en lecture seule (écritures en emptyDir).
AGENT_CONTAINER_SECURITY = {**EXPECTED_CONTAINER_SECURITY, "readOnlyRootFilesystem": True}


CANVAS = {"app.kubernetes.io/instance": "openhands", "app.kubernetes.io/name": "agent-canvas"}
TRUENAS = {"ipBlock": {"cidr": "172.17.0.24/32"}}
LAN_ACCESS = [
    {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "openhands-lan", "namespace": NAMESPACE},
     "spec": {"type": "NodePort", "externalTrafficPolicy": "Local", "selector": CANVAS,
              "ports": [{"name": "http", "protocol": "TCP", "port": 8000, "targetPort": "http", "nodePort": 30800}]}},
    {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
     "metadata": {"name": "allow-truenas-traefik", "namespace": NAMESPACE},
     "spec": {"podSelector": {"matchLabels": CANVAS}, "policyTypes": ["Ingress"],
              "ingress": [{"from": [TRUENAS], "ports": [{"protocol": "TCP", "port": 8000}]}]}},
    {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
     "metadata": {"name": "allow-litellm-egress", "namespace": NAMESPACE},
     "spec": {"podSelector": {"matchExpressions": [
                  {"key": "app.kubernetes.io/name", "operator": "In", "values": ["agent-canvas", "agent-server"]}]},
              "policyTypes": ["Egress"],
              "egress": [{"to": [TRUENAS], "ports": [{"protocol": "TCP", "port": 4000}]}]}},
]


def validate_lan_access(raw: str) -> None:
    """Accès LAN : NodePort local du canvas, entrée du seul Traefik TrueNAS, sortie vers le seul LiteLLM."""
    require(list(yaml.safe_load_all(raw)) == LAN_ACCESS,
            "accès LAN non conforme (NodePort local 30800, entrée 172.17.0.24:8000, sortie 172.17.0.24:4000)")


# Only the taint of the Workstation test node (config/talos/nodes/taloswkws.yaml).
TEST_TOLERATION = [{"key": "node-role.nabla/test", "operator": "Equal", "value": "true", "effect": "NoSchedule"}]


def validate_agent_servers(raw: str) -> list[str]:
    """Workers agent-server : épinglés à un nœud, sans jeton, hôte ni secret autre que leur clé."""
    docs = [d for d in yaml.safe_load_all(raw) if d is not None]
    workers = []
    for doc in docs:
        require(doc["metadata"].get("namespace") == NAMESPACE, "objet hors namespace")
        if doc["kind"] == "Service":
            require(doc["spec"]["type"] == "ClusterIP" and set(doc["spec"]) == {"type", "selector", "ports"}, "Service worker non privé")
            continue
        require(doc["kind"] == "Deployment" and doc["spec"]["replicas"] == 1, "objet worker inattendu")
        pod = doc["spec"]["template"]["spec"]
        fields = {"automountServiceAccountToken", "enableServiceLinks", "nodeSelector", "securityContext", "containers", "volumes"}
        require(set(pod) in (fields, fields | {"tolerations"}), "champs pod worker additionnels")
        require(pod.get("tolerations", TEST_TOLERATION) == TEST_TOLERATION, "seule la tolérance du nœud de test est admise")
        require(pod["automountServiceAccountToken"] is False and pod["securityContext"] == EXPECTED_POD_SECURITY, "sécurité pod worker non conforme")
        worker = pod["nodeSelector"].get("kubernetes.io/hostname", "")
        require(list(pod["nodeSelector"]) == ["kubernetes.io/hostname"] and worker, "worker non épinglé à un nœud")
        session = {"name": "session", "secret": {"secretName": "openhands-agent-servers", "defaultMode": 0o440, "items": [{"key": f"{worker}.json", "path": "config.json"}]}}
        others = [v for v in pod["volumes"] if v != session]
        require(len(others) == len(pod["volumes"]) - 1 and all(set(v) == {"name", "emptyDir"} for v in others), "volume hôte, PVC ou secret inattendu sur un worker")
        [cont] = pod["containers"]
        require(AGENT_IMAGE.fullmatch(cont["image"]) is not None, "image agent-server non épinglée au digest")
        require(cont["securityContext"] == AGENT_CONTAINER_SECURITY, "sécurité conteneur worker non conforme")
        require(all(set(e) == {"name", "value"} for e in cont["env"]) and {e["name"]: e["value"] for e in cont["env"]} == AGENT_ENV_VALUES, "variables ou secret worker inattendus")
        workers.append(worker)
    require(workers and len(workers) == len(set(workers)), "un seul agent-server par worker")
    return workers


def pvc_manifest(storage_class: str) -> str:
    require(re.fullmatch(r"[a-z0-9](?:[-.a-z0-9]*[a-z0-9])?", storage_class) is not None, "StorageClass explicite invalide")
    require("nfs" not in storage_class.lower(), "NFS refusé")
    return yaml.safe_dump(
        {
            "apiVersion": "v1",
            "kind": "PersistentVolumeClaim",
            "metadata": {"name": "openhands-state", "namespace": NAMESPACE},
            "spec": {"storageClassName": storage_class, "accessModes": ["ReadWriteOnce"], "volumeMode": "Filesystem", "resources": {"requests": {"storage": "20Gi"}}},
        },
        sort_keys=False,
    )


def local_storage_manifest(node: str) -> str:
    """Option locale : volume dédié déjà monté, aucune création de disque Talos."""
    require(re.fullmatch(r"[a-z0-9](?:[-.a-z0-9]*[a-z0-9])?", node) is not None, "nom du nœud invalide")
    sc = {
        "apiVersion": "storage.k8s.io/v1",
        "kind": "StorageClass",
        "metadata": {"name": "nabla-openhands-local", "annotations": {"storageclass.kubernetes.io/is-default-class": "false"}},
        "provisioner": "kubernetes.io/no-provisioner",
        "reclaimPolicy": "Retain",
        "volumeBindingMode": "WaitForFirstConsumer",
    }
    pv = {
        "apiVersion": "v1",
        "kind": "PersistentVolume",
        "metadata": {"name": "openhands-state-local"},
        "spec": {
            "capacity": {"storage": "20Gi"},
            "volumeMode": "Filesystem",
            "accessModes": ["ReadWriteOnce"],
            "persistentVolumeReclaimPolicy": "Retain",
            "storageClassName": "nabla-openhands-local",
            "claimRef": {"namespace": NAMESPACE, "name": "openhands-state"},
            "local": {"path": "/var/mnt/openhands"},
            "nodeAffinity": {
                "required": {
                    "nodeSelectorTerms": [
                        {
                            "matchExpressions": [
                                {"key": "kubernetes.io/hostname", "operator": "In", "values": [node]},
                                {"key": "node-role.nabla/factory-control", "operator": "In", "values": ["true"]},
                            ]
                        }
                    ]
                }
            },
        },
    }
    return yaml.safe_dump_all([sc, pv], sort_keys=False)


def prepare(checkout: Path, helm: str, output: Path | None, storage_class: str | None, local_node: str | None = None) -> dict:
    require(not (storage_class and local_node), "choisir une seule stratégie de stockage")
    require((output is None) == (storage_class is None and local_node is None), "indiquer --output-dir et une stratégie de stockage")
    local = local_storage_manifest(local_node) if local_node else None
    if local is not None:
        storage_class = "nabla-openhands-local"
    lock = load_lock()
    chart = verify_source(checkout, lock)
    policy = (CANDIDATE / "namespace-policy.yaml").read_text()
    validate_network_policy(policy)
    values = str(CANDIDATE / "values.yaml")
    pvc = pvc_manifest(storage_class) if storage_class else None
    # Helm lint/template uniquement, cache local temporaire et sans accès cluster.
    with tempfile.TemporaryDirectory(prefix="openhands-render-") as tmp:
        command(helm, "lint", str(chart), "-f", values, cwd=Path(tmp))
        rendered = command(helm, "template", NAMESPACE, str(chart), "--namespace", NAMESPACE, "-f", values, cwd=Path(tmp))
    validate_render(rendered, lock)
    workers = validate_agent_servers((CANDIDATE / "agent-servers.yaml").read_text())
    lan = (CANDIDATE / "lan-access.yaml").read_text()
    validate_lan_access(lan)
    receipt = {
        "chart_commit": lock["commit"],
        "image": image_ref(lock),
        "render_sha256": hashlib.sha256(rendered.encode()).hexdigest(),
        "render": "PASS",
        "runtime": "NOT_RUN",
        "storage": "NOT_RUN",
        "network": "NOT_RUN",
        "worker_isolation": "NOT_RUN",
        "agent_servers": workers,
    }
    if output is not None:
        # Un nouveau dossier explicite, sans écrasement ni application automatique.
        output.mkdir(parents=False, exist_ok=False)
        (output / "namespace-policy.yaml").write_text(policy)
        (output / "pvc.yaml").write_text(pvc)
        if local is not None:
            (output / "local-storage.yaml").write_text(local)
        (output / "rendered.yaml").write_text(rendered)
        (output / "agent-servers.yaml").write_text((CANDIDATE / "agent-servers.yaml").read_text())
        (output / "lan-access.yaml").write_text(lan)
        (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chart-root", type=Path, required=True, help="clone local OpenHands à la révision épinglée")
    parser.add_argument("--helm", default="helm")
    parser.add_argument("--output-dir", type=Path, help="nouveau dossier hors GitOps ; aucune installation")
    storage = parser.add_mutually_exclusive_group()
    storage.add_argument("--storage-class", help="classe bloc/local RWO préexistante à confirmer sur Talos (jamais NFS)")
    storage.add_argument("--local-node", help="hostname d'un nœud CPU avec volume dédié déjà monté sous /var/mnt/openhands")
    args = parser.parse_args()
    try:
        receipt = prepare(args.chart_root.resolve(), args.helm, args.output_dir, args.storage_class, args.local_node)
    except (Refused, KeyError, TypeError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        # Ne pas journaliser stdout/stderr d'un outil tiers ni ses entrées.
        print(f"REFUS : {exc if isinstance(exc, Refused) else type(exc).__name__}", file=sys.stderr)
        return 2
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
