"""Contrat du pilote Docling sur Talos : même version que TrueNAS et accès fermé."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "kubernetes/docling"


def docs(name: str) -> list[dict]:
    return list(yaml.safe_load_all((PILOT / name).read_text(encoding="utf-8")))


def test_pilot_runs_the_truenas_image_with_one_conversion_at_a_time() -> None:
    compose = yaml.safe_load((ROOT / "apps/docling/compose.yml").read_text(encoding="utf-8"))
    service = compose["services"]["docling"]
    pod = docs("deployment.yaml")[0]["spec"]["template"]["spec"]
    [container] = pod["containers"]
    env = {item["name"]: item["value"] for item in container["env"]}

    assert container["image"] == service["image"].replace("${DOCLING_VERSION:-", "").rstrip("}")
    assert env["DOCLING_SERVE_ENG_LOC_NUM_WORKERS"] == "1"
    # Alloy envoie les journaux des pods à Loki : pas de nom de document.
    assert env["DOCLING_SERVE_LOG_LEVEL"] == "WARNING"
    assert container["resources"]["limits"]["memory"] == "4Gi"
    assert pod["nodeSelector"] == {"kubernetes.io/hostname": "taloswkws"}


def test_only_truenas_enters_and_nothing_leaves() -> None:
    deny, ingress = docs("networkpolicy.yaml")
    assert deny["spec"] == {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}
    [rule] = ingress["spec"]["ingress"]
    assert rule["from"] == [{"ipBlock": {"cidr": "172.17.0.24/32"}}]
    assert "egress" not in ingress["spec"]

    # En `Cluster`, l'IP source est remplacée et la règle ci-dessus refuse tout.
    [service] = docs("service.yaml")
    assert service["spec"]["externalTrafficPolicy"] == "Local"
