"""Contrats statiques du candidat Helm : ni rendu Helm ni appel au cluster."""

import json
from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1] / "kubernetes" / "openhands"


class OpenHandsTalosCandidate(unittest.TestCase):
    def setUp(self):
        self.values = yaml.safe_load((ROOT / "values.yaml").read_text())
        self.lock = json.loads((ROOT / "source-lock.json").read_text())
        self.ns, self.net = yaml.safe_load_all((ROOT / "namespace-policy.yaml").read_text())

    def test_revision_and_inactive_state(self):
        self.assertRegex(self.lock["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(self.lock["chart"], "helm/agent-canvas")
        self.assertEqual(self.lock["image"], self.values["image"]["repository"] + ":" + self.values["image"]["tag"].split("@")[0])
        self.assertRegex(self.lock["image_digest"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(self.values["image"]["tag"].split("@")[1], self.lock["image_digest"])
        self.assertIn(self.lock["activation"], ("NOT_RUN", "DEPLOYED"))

    def test_private_single_user(self):
        self.assertEqual(self.values["replicaCount"], 1)
        self.assertEqual(self.values["service"]["type"], "ClusterIP")
        self.assertFalse(self.values["ingress"]["enabled"])
        self.assertFalse(self.values["serviceAccount"]["automountServiceAccountToken"])
        self.assertEqual(self.values["rbac"], {"enabled": False, "namespaces": [], "clusterAdmin": False})

    def test_no_privileged_or_gpu_control_pod(self):
        sec = self.values["securityContext"]
        self.assertFalse(sec["privileged"])
        self.assertFalse(sec["allowPrivilegeEscalation"])
        self.assertEqual(sec["capabilities"]["drop"], ["ALL"])
        pod = self.values["podSecurityContext"]
        self.assertTrue(pod["runAsNonRoot"])
        self.assertEqual(pod["seccompProfile"]["type"], "RuntimeDefault")
        self.assertEqual(self.values["nodeSelector"], {"node-role.nabla/factory-control": "true"})
        self.assertEqual(self.values["tolerations"], [])
        self.assertNotIn("nvidia.com/gpu", self.values["resources"]["limits"])

    def test_explicit_state_no_real_credentials(self):
        self.assertEqual(self.values["persistence"]["existingClaim"], "openhands-state")
        self.assertEqual(self.values["persistence"]["accessModes"], ["ReadWriteOnce"])
        self.assertTrue(self.values["persistence"]["enabled"])
        self.assertEqual(self.values["config"]["automationDbUrl"], "")
        # Seuls les opt-out télémétrie ; aucune clé LLM, GitHub ou URL privée en clair.
        self.assertEqual({e["name"] for e in self.values["config"]["extraEnv"]},
                         {"DO_NOT_TRACK", "VITE_DO_NOT_TRACK", "AGENT_CANVAS_DISABLE_TELEMETRY",
                          "OH_TELEMETRY_EXPORTER", "LITELLM_LOCAL_MODEL_COST_MAP"})
        # Les clés générées à l'installation, jamais une valeur dans le dépôt.
        self.assertEqual({k: (v["existingSecret"], v["key"]) for k, v in self.values["secrets"].items()},
                         {"ohSecretKey": ("openhands-keys", "ohSecretKey"),
                          "sessionApiKey": ("openhands-keys", "sessionApiKey")})

    def test_namespace_restricted_and_default_deny(self):
        self.assertEqual(self.ns["metadata"]["name"], "openhands")
        self.assertEqual(self.ns["metadata"]["labels"]["pod-security.kubernetes.io/enforce"], "restricted")
        self.assertEqual(self.net["metadata"]["namespace"], "openhands")
        self.assertEqual(self.net["spec"], {"podSelector": {}, "policyTypes": ["Ingress", "Egress"], "ingress": [], "egress": []})


class OpenHandsGithubEgress(unittest.TestCase):
    """La sortie GitHub reste limitée aux noms GitHub, en 443, pour le canvas et les workers."""

    def test_only_github_names_on_443_and_dns(self):
        policy = yaml.safe_load((ROOT / "github-egress.yaml").read_text())
        self.assertEqual(policy["kind"], "CiliumNetworkPolicy")
        self.assertEqual(policy["metadata"]["namespace"], "openhands")
        self.assertNotIn("ingress", policy["spec"])
        names = {"github.com", "api.github.com", "codeload.github.com",
                 "objects.githubusercontent.com", "raw.githubusercontent.com"}
        dns, web = policy["spec"]["egress"]
        self.assertEqual(dns["toEndpoints"][0]["matchLabels"]["k8s-app"], "kube-dns")
        self.assertEqual({r["matchName"] for r in dns["toPorts"][0]["rules"]["dns"]}, names)
        self.assertEqual([p["port"] for p in dns["toPorts"][0]["ports"]], ["53"])
        self.assertEqual({f["matchName"] for f in web["toFQDNs"]}, names)
        self.assertEqual(web["toPorts"], [{"ports": [{"port": "443", "protocol": "TCP"}]}])
        self.assertNotIn("toCIDR", web)
        self.assertNotIn("toEntities", web)
