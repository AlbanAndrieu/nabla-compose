"""Contrats du rendu Helm réel (fixture) et des plans non appliqués."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/talos/prepare-openhands.py"
SPEC = importlib.util.spec_from_file_location("prepare_openhands", SCRIPT)
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)
RENDER = (ROOT / "tests/fixtures/openhands/rendered.yaml").read_text()


class OpenHandsRender(unittest.TestCase):
    def setUp(self):
        self.lock = prepare.load_lock()
        self.docs = list(yaml.safe_load_all(RENDER))
        self.pod = self.docs[-1]["spec"]["template"]["spec"]
        self.cont = self.pod["containers"][0]

    def refuse(self):
        with self.assertRaises(prepare.Refused):
            prepare.validate_render(yaml.safe_dump_all(self.docs), self.lock)

    def test_exact_helm_output(self):
        prepare.validate_render(RENDER, self.lock)
        prepare.validate_network_policy((prepare.CANDIDATE / "namespace-policy.yaml").read_text())

    def test_public_service_refused(self):
        self.docs[1]["spec"]["type"] = "LoadBalancer"
        self.refuse()

    def test_nodeport_or_external_ip_refused(self):
        for key, value in (("nodePort", 30000), ("externalIPs", ["192.0.2.1"])):
            with self.subTest(key=key):
                self.docs[1]["spec"][key] = value
                self.refuse()
                del self.docs[1]["spec"][key]

    def test_rbac_refused(self):
        self.docs.append({"kind": "ClusterRoleBinding", "metadata": {"name": "unwanted"}})
        self.refuse()

    def test_token_refused(self):
        self.pod["automountServiceAccountToken"] = True
        self.refuse()

    def test_privilege_refused(self):
        self.cont["securityContext"]["privileged"] = True
        self.refuse()

    def test_host_volume_refused(self):
        self.pod["volumes"] = [{"name": "openhands-state", "hostPath": {"path": "/"}}]
        self.refuse()

    def test_extra_pod_fields_refused(self):
        for key, value in (("hostNetwork", True), ("hostPID", True), ("initContainers", []), ("nodeName", "fixture")):
            with self.subTest(key=key):
                self.pod[key] = value
                self.refuse()
                del self.pod[key]

    def test_secret_refused(self):
        self.cont["env"].append({"name": "TOKEN", "valueFrom": {"secretKeyRef": {"name": "bad", "key": "token"}}})
        self.refuse()

    def test_generated_key_from_another_secret_refused(self):
        env = next(e for e in self.cont["env"] if e["name"] == "OH_SECRET_KEY")
        env["valueFrom"]["secretKeyRef"]["name"] = "other"
        self.refuse()

    def test_telemetry_opt_out_cannot_be_dropped(self):
        self.cont["env"] = [e for e in self.cont["env"] if e["name"] != "DO_NOT_TRACK"]
        self.refuse()

    def test_agent_servers_pinned_without_token_or_host_volume(self):
        raw = (prepare.CANDIDATE / "agent-servers.yaml").read_text()
        self.assertEqual(prepare.validate_agent_servers(raw), ["taloswk02", "taloswkws"])
        docs = list(yaml.safe_load_all(raw))
        for mutate in (lambda p: p.update(automountServiceAccountToken=True),
                       lambda p: p["volumes"].append({"name": "host", "hostPath": {"path": "/"}}),
                       lambda p: p.update(nodeSelector={}),
                       lambda p: p["containers"][0].update(image="ghcr.io/openhands/agent-server:latest-python"),
                       lambda p: p["containers"][0]["env"].append({"name": "GITHUB_TOKEN", "value": "x"}),
                       lambda p: p["containers"][0]["env"].append({"name": "OH_SESSION_API_KEYS_0", "valueFrom": {"secretKeyRef": {"name": "openhands-agent-servers", "key": "taloswk02"}}}),
                       lambda p: p["containers"][0]["securityContext"].update(readOnlyRootFilesystem=False),
                       lambda p: p["volumes"].append({"name": "keys", "secret": {"secretName": "openhands-keys"}})):
            broken = yaml.safe_load(yaml.safe_dump(docs[0]))
            mutate(broken["spec"]["template"]["spec"])
            with self.subTest(mutate=mutate), self.assertRaises(prepare.Refused):
                prepare.validate_agent_servers(yaml.safe_dump_all([broken, docs[1]]))
        public = yaml.safe_load(yaml.safe_dump(docs[1]))
        public["spec"]["type"] = "NodePort"
        with self.assertRaises(prepare.Refused):
            prepare.validate_agent_servers(yaml.safe_dump_all([docs[0], public]))

    def test_other_image_refused(self):
        self.cont["image"] = self.lock["image"]
        self.refuse()

    def test_other_probe_refused(self):
        self.cont["readinessProbe"]["exec"] = {"command": ["unwanted"]}
        self.refuse()

    def test_second_scheduler_refused(self):
        self.docs[-1]["spec"]["replicas"] = 2
        self.refuse()

    def test_no_non_deny_policy(self):
        raw = (prepare.CANDIDATE / "namespace-policy.yaml").read_text()
        with self.assertRaises(prepare.Refused):
            prepare.validate_network_policy(raw.replace("egress: []", "egress: [{}]"))

    def test_workstation_worker_tolerates_only_the_test_taint(self):
        raw = (prepare.CANDIDATE / "agent-servers.yaml").read_text()
        self.assertEqual(prepare.validate_agent_servers(raw), ["taloswk02", "taloswkws"])
        for old, new in (("effect: NoSchedule", "effect: NoExecute"), ("key: node-role.nabla/test", "key: node-role.kubernetes.io/control-plane")):
            with self.subTest(change=new), self.assertRaises(prepare.Refused):
                prepare.validate_agent_servers(raw.replace(old, new, 1))

    def test_lan_access_is_exact_and_narrow(self):
        raw = (prepare.CANDIDATE / "lan-access.yaml").read_text()
        prepare.validate_lan_access(raw)
        for old, new in (("172.17.0.24/32", "172.17.0.0/24"), ("type: NodePort", "type: LoadBalancer"),
                         ("externalTrafficPolicy: Local", "externalTrafficPolicy: Cluster"),
                         ("port: 4000", "port: 443"), ("values: [agent-canvas, agent-server]", "values: [agent-canvas, agent-server, other]")):
            with self.subTest(change=new), self.assertRaises(prepare.Refused):
                prepare.validate_lan_access(raw.replace(old, new, 1))
        with self.assertRaises(prepare.Refused):  # an extra object is refused too
            prepare.validate_lan_access(raw + "---\napiVersion: v1\nkind: Service\nmetadata: {name: x, namespace: openhands}\n")

    def test_mount_dedicated_pvc(self):
        pvc = yaml.safe_load(prepare.pvc_manifest("reviewed-block"))
        self.assertEqual(pvc["spec"]["accessModes"], ["ReadWriteOnce"])
        self.assertEqual(pvc["spec"]["storageClassName"], "reviewed-block")
        for value in ("", "nabla-truenas-nfs", "NFS", "../bad"):
            with self.subTest(value=value), self.assertRaises(prepare.Refused):
                prepare.pvc_manifest(value)

    def test_static_local_storage_retains_data(self):
        sc, pv = yaml.safe_load_all(prepare.local_storage_manifest("fixture-cpu"))
        self.assertEqual(sc["volumeBindingMode"], "WaitForFirstConsumer")
        self.assertEqual(sc["provisioner"], "kubernetes.io/no-provisioner")
        self.assertEqual(pv["spec"]["persistentVolumeReclaimPolicy"], "Retain")
        self.assertEqual(pv["spec"]["local"], {"path": "/var/mnt/openhands"})
        self.assertEqual(pv["spec"]["claimRef"], {"name": "openhands-state", "namespace": "openhands"})
        self.assertEqual(pv["spec"]["nodeAffinity"]["required"]["nodeSelectorTerms"][0]["matchExpressions"][0]["values"], ["fixture-cpu"])

    def test_output_is_explicit_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(prepare, "verify_source", return_value=Path(tmp)), patch.object(prepare, "command", side_effect=["", RENDER]):
            output = Path(tmp) / "bundle"
            receipt = prepare.prepare(Path(tmp), "helm", output, None, "fixture-cpu")
            self.assertEqual(receipt["render"], "PASS")
            self.assertEqual(receipt["runtime"], "NOT_RUN")
            self.assertEqual(receipt, json.loads((output / "receipt.json").read_text()))
            self.assertEqual({p.name for p in output.iterdir()}, {"namespace-policy.yaml", "local-storage.yaml", "pvc.yaml", "rendered.yaml", "agent-servers.yaml", "lan-access.yaml", "receipt.json"})
            with self.assertRaises(prepare.Refused):
                prepare.prepare(Path(tmp), "helm", None, "block")
            with patch.object(prepare, "command", side_effect=["", RENDER]), self.assertRaises(FileExistsError):
                prepare.prepare(Path(tmp), "helm", output, None, "fixture-cpu")

    def test_source_revision_and_dirty_chart_refused(self):
        for answers in ([("0" * 40)], [self.lock["commit"], "?? helm/agent-canvas/unreviewed"]):
            with self.subTest(answers=answers), patch.object(prepare, "command", side_effect=answers), self.assertRaises(prepare.Refused):
                prepare.verify_source(Path("/fixture"), self.lock)

    def test_lock_mismatch_refused(self):
        bad_lock = deepcopy(self.lock)
        bad_lock["image_digest"] = "sha256:" + "0" * 64
        with self.assertRaises(prepare.Refused):
            prepare.validate_render(RENDER, bad_lock)


if __name__ == "__main__":
    unittest.main()
