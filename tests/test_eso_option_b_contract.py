"""Contrat H16 option B (ADR 0007) : ESO lit un namespace source alimenté par l'opérateur."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
ESO = ROOT / "kubernetes/external-secrets"


def load_push_module():
    sys.path.insert(0, str(ROOT / "scripts/secrets"))
    spec = importlib.util.spec_from_file_location("push_k8s_source", ROOT / "scripts/secrets/push_k8s_source.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EsoOptionBContract(unittest.TestCase):
    def test_values_forbid_cluster_wide_reads_and_blanket_token_creation(self) -> None:
        values = yaml.safe_load((ESO / "values.yaml").read_text(encoding="utf-8"))
        self.assertFalse(values["processClusterStore"])
        self.assertFalse(values["processClusterExternalSecret"])
        self.assertFalse(values["processPushSecret"])
        self.assertFalse(values["rbac"]["serviceAccountTokenCreate"])

    def test_consumer_reads_only_declared_source_secrets(self) -> None:
        docs = [d for d in yaml.safe_load_all((ESO / "consumers/eso-smoke.yaml").read_text(encoding="utf-8")) if d]
        roles = [d for d in docs if d["kind"] == "Role" and d["metadata"]["namespace"] == "secrets-source"]
        self.assertEqual(len(roles), 1)
        # Refus d'un secret non déclaré : get borné par resourceNames, ni list ni watch.
        self.assertEqual(roles[0]["rules"], [{"apiGroups": [""], "resources": ["secrets"], "resourceNames": ["eso-smoke"], "verbs": ["get"]}])
        store = next(d for d in docs if d["kind"] == "SecretStore")
        self.assertEqual(store["spec"]["provider"]["kubernetes"]["remoteNamespace"], "secrets-source")
        self.assertNotIn("ClusterSecretStore", {d["kind"] for d in docs})
        token = next(d for d in docs if d["kind"] == "Role" and d["metadata"]["namespace"] == "eso-smoke")
        self.assertEqual(token["rules"][0]["resourceNames"], ["eso-source-reader"])

    def test_every_pushed_secret_has_a_consumer_role(self) -> None:
        config = json.loads((ROOT / "config/secrets/k8s-source.json").read_text(encoding="utf-8"))
        granted = set()
        for path in (ESO / "consumers").glob("*.yaml"):
            for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
                if doc and doc["kind"] == "Role" and doc["metadata"]["namespace"] == config["namespace"]:
                    granted.update(n for rule in doc["rules"] for n in rule.get("resourceNames", []))
        # keycloak-idp est poussé par scripts/talos/materialize-keycloak-idp-secret.py.
        self.assertEqual({entry["name"] for entry in config["objects"]} | {"keycloak-idp"}, granted)

    def test_ghcr_pull_is_rendered_as_dockerconfigjson_from_the_pushed_token(self) -> None:
        docs = [d for d in yaml.safe_load_all((ESO / "consumers/keycloak.yaml").read_text(encoding="utf-8")) if d]
        es = next(d for d in docs if d["kind"] == "ExternalSecret" and d["metadata"]["name"] == "ghcr-pull")
        target = es["spec"]["target"]
        # imagePullSecrets n'accepte que ce type ; Retain garde le pull si la source disparaît.
        self.assertEqual(target["template"]["type"], "kubernetes.io/dockerconfigjson")
        self.assertEqual((target["creationPolicy"], target["deletionPolicy"]), ("Orphan", "Retain"))
        self.assertIn("{{ .CR_PAT }}", target["template"]["data"][".dockerconfigjson"])
        self.assertEqual([d["remoteRef"]["key"] for d in es["spec"]["data"]], ["ghcr-pull"])
        deployment = yaml.safe_load((ROOT / "kubernetes/keycloak/deployment.yaml").read_text(encoding="utf-8"))
        self.assertIn({"name": "ghcr-pull"}, deployment["spec"]["template"]["spec"]["imagePullSecrets"])

    def test_push_manifest_carries_only_a_fingerprint_of_the_values(self) -> None:
        push = load_push_module()
        doc = push.secret_manifest("secrets-source", "eso-smoke", {"token": "s3cr3t"})
        self.assertNotIn("s3cr3t", json.dumps(doc["metadata"]))
        self.assertEqual(doc["metadata"]["annotations"][push.ANNOTATION], push.fingerprint({"token": "s3cr3t"}))
        self.assertNotEqual(push.fingerprint({"token": "a"}), push.fingerprint({"token": "b"}))

    def test_push_config_rejects_duplicate_secrets(self) -> None:
        push = load_push_module()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "k8s-source.json"
            entry = {"name": "x", "item": "nabla/k8s/x", "keys": [{"key": "k", "source": "login.password"}]}
            path.write_text(json.dumps({"schemaVersion": 1, "namespace": "s", "objects": [entry, entry]}), encoding="utf-8")
            with self.assertRaises(push.SecretsError):
                push.load_config(path)

    def test_rotation_is_limited_to_generated_entries(self) -> None:
        push = load_push_module()
        entry = {"name": "real", "item": "nabla/prod/real", "keys": [{"key": "k", "source": "login.password"}]}
        with self.assertRaises(push.SecretsError):
            push.rotate_generated(None, "folder", entry)

    def test_push_never_prints_secret_objects(self) -> None:
        source = (ROOT / "scripts/secrets/push_k8s_source.py").read_text(encoding="utf-8")
        self.assertNotIn('"-o", "yaml"', source)
        self.assertNotIn('"-o", "json"', source)
        self.assertNotIn("print(doc", source)

    def test_installer_has_eso_target_and_rejects_cluster_store(self) -> None:
        script = (ROOT / "scripts/talos/install-platform-tools.sh").read_text(encoding="utf-8")
        self.assertIn("--apply:eso) printf '%s\\n' apply_eso", script)
        self.assertIn("ClusterSecretStore present", script)
        versions = (ROOT / "config/kubernetes-tools/versions.env").read_text(encoding="utf-8")
        self.assertIn("ESO_CHART_VERSION=", versions)


if __name__ == "__main__":
    unittest.main()
