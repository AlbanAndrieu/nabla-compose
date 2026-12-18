"""Migration des privilèges TrueNAS personnalisés : ordre sûr et refus sans appartenance (ssh simulé)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/migrate-custom-privileges.sh"

# Faux ssh : rejoue midclt à partir d'un état JSON et journalise chaque appel.
FAKE_SSH = r"""#!/usr/bin/env python3
import json, os, shlex, sys
state_path = os.environ["FAKE_STATE"]
state = json.load(open(state_path))
args = shlex.split(sys.argv[-1])[2:]  # "midclt call <method> ..."
method, params = args[0], args[1:]
open(os.environ["FAKE_LOG"], "a").write(method + "\n")
if method == "group.query":
    gid = json.loads(params[0])[0][2]
    print(json.dumps({"id": {952: 60, 951: 59}[gid]}))
elif method == "user.query":
    name = json.loads(params[0])[0][2]
    print(json.dumps({"id": state["users"][name]["id"], "groups": state["users"][name]["groups"]}))
elif method == "user.update":
    uid, body = int(params[0]), json.loads(params[1])
    for u in state["users"].values():
        if u["id"] == uid and not state.get("ignore_update"):
            u["groups"] = body["groups"]
elif method == "privilege.query":
    name = json.loads(params[0])[0][2]
    print(json.dumps([{"id": p["id"]} for p in state["privileges"] if p["name"] == name]))
elif method == "privilege.delete":
    state["privileges"] = [p for p in state["privileges"] if p["id"] != int(params[0])]
json.dump(state, open(state_path, "w"))
"""


def run(tmp_path: Path, mode: str, ignore_update: bool = False):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    ssh = bin_dir / "ssh"
    ssh.write_text(FAKE_SSH, encoding="utf-8")
    ssh.chmod(0o755)
    state = tmp_path / "state.json"
    if not state.exists():
        state.write_text(json.dumps({
            "ignore_update": ignore_update,
            "users": {"k8s_csi": {"id": 10, "groups": [139]}, "fastapi_observer": {"id": 11, "groups": [138]}},
            "privileges": [{"id": 5, "name": "Kubernetes CSI NFS"}, {"id": 4, "name": "FastAPI Homelab Observer"}],
        }), encoding="utf-8")
    log = tmp_path / "calls.log"
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_STATE": str(state), "FAKE_LOG": str(log)}
    proc = subprocess.run(["bash", str(SCRIPT), mode], env=env, text=True, capture_output=True, check=False)
    calls = log.read_text(encoding="utf-8").split() if log.exists() else []
    return proc, calls, json.loads(state.read_text(encoding="utf-8"))


def test_check_reports_drift_without_mutation(tmp_path):
    proc, calls, state = run(tmp_path, "check")
    assert proc.returncode == 1
    assert proc.stdout.count("status=DRIFT") == 2
    assert "user.update" not in calls and "privilege.delete" not in calls
    assert len(state["privileges"]) == 2


def test_apply_adds_builtin_group_before_deleting_privilege_then_converges(tmp_path):
    proc, calls, state = run(tmp_path, "apply")
    assert proc.returncode == 0, proc.stderr
    assert calls.index("user.update") < calls.index("privilege.delete")
    assert state["privileges"] == []
    assert 60 in state["users"]["k8s_csi"]["groups"] and 139 in state["users"]["k8s_csi"]["groups"]
    assert 59 in state["users"]["fastapi_observer"]["groups"]
    proc, _, _ = run(tmp_path, "check")
    assert proc.returncode == 0 and proc.stdout.count("status=OK") == 2


def test_apply_keeps_custom_privilege_when_membership_does_not_stick(tmp_path):
    proc, calls, state = run(tmp_path, "apply", ignore_update=True)
    assert proc.returncode != 0
    assert "privilege.delete" not in calls
    assert len(state["privileges"]) == 2
