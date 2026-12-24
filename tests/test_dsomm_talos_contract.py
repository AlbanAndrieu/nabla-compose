"""Contrat de DSOMM sur Talos : même image que TrueNAS, pod restreint, évaluation hors de Git."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TALOS = ROOT / "kubernetes/dsomm"


def docs(name: str) -> list[dict]:
    return list(yaml.safe_load_all((TALOS / name).read_text(encoding="utf-8")))


def test_pod_runs_the_truenas_image_restricted_on_the_workstation_worker() -> None:
    compose = yaml.safe_load((ROOT / "apps/dsomm/compose.yml").read_text(encoding="utf-8"))
    image = compose["services"]["dsomm"]["image"].removeprefix("${DSOMM_IMAGE:-").rstrip("}")
    pod = docs("deployment.yaml")[0]["spec"]["template"]["spec"]
    [container] = pod["containers"]

    assert container["image"] == f"docker.io/{image}"
    assert pod["nodeSelector"] == {"kubernetes.io/hostname": "taloswkws"}
    assert pod["automountServiceAccountToken"] is False
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert container["securityContext"] == {
        "allowPrivilegeEscalation": False,
        "readOnlyRootFilesystem": True,
        # Sans elle, Caddy ne démarre pas ; Pod Security `restricted` n'autorise qu'elle.
        "capabilities": {"drop": ["ALL"], "add": ["NET_BIND_SERVICE"]},
    }
    assert docs("namespace.yaml")[0]["metadata"]["labels"]["pod-security.kubernetes.io/enforce"] == "restricted"


def test_assessment_comes_from_a_secret_that_git_never_holds() -> None:
    pod = docs("deployment.yaml")[0]["spec"]["template"]["spec"]
    volumes = {volume["name"]: volume for volume in pod["volumes"]}
    assert volumes["state"]["secret"]["secretName"] == "dsomm-state"

    mounts = {m["subPath"]: m for m in pod["containers"][0]["volumeMounts"] if m["name"] == "state"}
    assert set(mounts) == {"meta.yaml", "model.yaml", "team-progress.yaml", "team-evidence.yaml"}
    assert all(mount["readOnly"] for mount in mounts.values())
    kinds = {doc["kind"] for path in TALOS.glob("*.yaml") for doc in docs(path.name)}
    assert kinds == {"Kustomization", "Namespace", "Deployment", "Service", "NetworkPolicy"}


def test_only_the_page_is_reachable_and_nothing_leaves() -> None:
    deny, ingress = docs("networkpolicy.yaml")
    assert deny["spec"] == {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}
    assert ingress["spec"]["ingress"] == [{"ports": [{"protocol": "TCP", "port": 8080}]}]
    assert "egress" not in ingress["spec"]
    [service] = docs("service.yaml")
    # `Cluster` : la workstation passe par un autre nœud pour joindre sa propre VM.
    assert (service["spec"]["type"], service["spec"]["externalTrafficPolicy"]) == ("NodePort", "Cluster")
