"""Contrats statiques du candidat Helm : ni rendu Helm ni appel au cluster."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "kubernetes" / "openhands"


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


FAKE_KUBECTL = """#!/bin/sh
case "$*" in
  *port-forward*) exec sleep 30 ;;
  *openhands-keys*) printf 'c2Vzc2lvbi1zZWNyZXQ=' ;;
esac
"""
# Faux curl : vérifie l'en-tête passé par -K, enregistre le corps POST, simule l'API.
FAKE_CURL = """#!/bin/sh
url= ; cfg= ; post=
while [ $# -gt 0 ]; do
  case "$1" in -K) cfg=$2; shift ;; --data-binary) post=1; shift ;; -X|-H|-o) shift ;; http*) url=$1 ;; esac
  shift
done
case "$url" in */alive) exit 0 ;; esac
grep -q 'X-Session-API-Key: session-secret' "$cfg" || exit 22
case "$url" in
  */api/agent-profiles) echo '{"active_agent_profile_id": "p-1", "profiles": [{"id": "p-1", "agent_kind": "openhands", "llm_profile_ref": "coder"}]}' ;;
  */api/profiles/coder) echo '{"config": {"model": "litellm_proxy/gpt-4.1-code"}}' ;;
  */api/conversations) [ -n "$post" ] && cat > "$FAKE/body.json"; echo '{"id": "c-1"}' ;;
  */api/conversations/c-1) echo '{"execution_status": "finished"}' ;;
  */api/conversations/c-1/events) cat >> "$FAKE/continue.json" ;;
  */agent_final_response) n=$(grep -c '"run": true' "$FAKE/continue.json" 2>/dev/null)
    if [ "${n:-0}" -ge "${NEEDED:-0}" ]; then echo '{"response": "PR https://github.com/x/y/pull/1"}'
    else echo '{"response": "Je vais maintenant livrer un commit"}'; fi ;;
esac
"""


class OpenHandsTaskStart(unittest.TestCase):
    """SF-05 : une conversation lancée par l'API reçoit GITHUB_TOKEN par LookupSecret, sans fuite de clé."""

    def run_script(self, task_text="Ouvre une PR Draft.", needed=0):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name, body in {"kubectl": FAKE_KUBECTL, "curl": FAKE_CURL}.items():
                (tmp / name).write_text(body)
                (tmp / name).chmod(0o755)
            task = tmp / "task.txt"
            task.write_text(task_text)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", "FAKE": str(tmp), "NEEDED": str(needed), "OPENHANDS_POLL_SECONDS": "0"}
            run = subprocess.run(["bash", str(REPO / "scripts/talos/start-openhands-task.sh"), str(task), "5"],
                                 capture_output=True, text=True, env=env, timeout=60, check=False)
            body = json.loads((tmp / "body.json").read_text()) if (tmp / "body.json").exists() else None
            return run, body

    def test_secrets_by_lookup_and_no_key_on_output(self):
        run, body = self.run_script()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("OPENHANDS_CONVERSATION=c-1", run.stdout)
        self.assertIn("pull/1", run.stdout)
        self.assertIn("OPENHANDS_COST_USD=inconnu", run.stdout)  # absent de l'API : jamais zéro
        self.assertIn("OPENHANDS_TOKENS=inconnu", run.stdout)
        self.assertNotIn("session-secret", run.stdout + run.stderr)
        self.assertEqual((body["agent_profile_id"], body["max_iterations"]), ("p-1", 5))
        for name in ("GITHUB_TOKEN", "GH_TOKEN"):
            secret = body["secrets"][name]
            self.assertEqual(secret["kind"], "LookupSecret")
            self.assertEqual(secret["url"], f"http://127.0.0.1:8000/api/settings/secrets/{name}")

    def test_announcement_without_delivery_is_continued_twice_at_most(self):
        # 23/12 17:16 : « finished » sur une annonce, branche poussée sans commit.
        for needed, continues, code in ((1, 1, 0), (2, 2, 0), (3, 2, 5)):
            run, _ = self.run_script(needed=needed)
            self.assertEqual((run.stdout.count("OPENHANDS_CONTINUE=1"), run.returncode), (continues, code), run.stderr)
            self.assertEqual("pull/1" in run.stdout, code == 0)

    def test_empty_task_is_refused(self):
        run, body = self.run_script("")
        self.assertEqual(run.returncode, 2)
        self.assertIsNone(body)


class OpenHandsGithubEgress(unittest.TestCase):
    """Sortie limitée à la liste blanche de la devbox (23/12), en 443, pour le canvas et les workers."""

    def test_only_devbox_allowlist_names_on_443_and_dns(self):
        policy = yaml.safe_load((ROOT / "github-egress.yaml").read_text())
        self.assertEqual(policy["kind"], "CiliumNetworkPolicy")
        self.assertEqual(policy["metadata"]["namespace"], "openhands")
        self.assertNotIn("ingress", policy["spec"])
        # Copie de nabla-openclaw deploy/truenas/devbox/egress/allowed-domains.txt (motif = sous-domaines
        # de release GitHub) ; toute autre destination reste refusée par deny-all.
        names = {"github.com", "api.github.com", "codeload.github.com",
                 "objects.githubusercontent.com", "raw.githubusercontent.com", "pypi.org",
                 "files.pythonhosted.org", "registry.npmjs.org", "go.dev", "dl.google.com",
                 "proxy.golang.org", "sum.golang.org", "fastapi-sample.fastapicloud.dev",
                 "albandrieu.com", "www.albandrieu.com", "albanandrieu.com", "www.albanandrieu.com",
                 "bababou.com", "www.bababou.com", "*.githubusercontent.com"}
        name = lambda r: r.get("matchName") or r["matchPattern"]
        dns, web = policy["spec"]["egress"]
        self.assertEqual(dns["toEndpoints"][0]["matchLabels"]["k8s-app"], "kube-dns")
        self.assertEqual({name(r) for r in dns["toPorts"][0]["rules"]["dns"]}, names | {"**.cluster.local"})
        self.assertEqual([p["port"] for p in dns["toPorts"][0]["ports"]], ["53"])
        self.assertEqual({name(f) for f in web["toFQDNs"]}, names)
        self.assertEqual(web["toPorts"], [{"ports": [{"port": "443", "protocol": "TCP"}]}])
        self.assertNotIn("toCIDR", web)
        self.assertNotIn("toEntities", web)
