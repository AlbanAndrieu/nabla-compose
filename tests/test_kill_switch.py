"""Offline contract for the homelab kill switch (scripts/truenas/kill-switch.py)."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
needs_keygen = pytest.mark.skipif(shutil.which("ssh-keygen") is None,
                                  reason="ssh-keygen not installed")


def _load():
    spec = importlib.util.spec_from_file_location(
        "kill_switch", ROOT / "scripts/truenas/kill-switch.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


KS = _load()
CONFIG = KS.load_config()
TIERS = {
    "cloudflared": {"criticality": "high", "state": "active"},
    "litellm": {"criticality": None, "state": "active"},
    "openwebui": {"criticality": "high", "state": "active"},
    "vaultwarden": {"criticality": "high", "state": "active"},
    "grafana": {"criticality": "low", "state": "active"},
    "sentry": {"criticality": "medium", "state": "active"},
    "defectdojo": {"criticality": "high", "state": "active"},
    "postgresql": {"criticality": "critical", "state": "active"},
    "truenas": {"criticality": "critical", "state": "active"},
}


def test_config_targets_match_the_owner_decision() -> None:
    assert [i["name"] for i in CONFIG["ingress"]] == ["cloudflared"]
    ai = CONFIG["ai_and_bots"]
    assert "litellm" in ai["truenas_apps"] and "openwebui" in ai["truenas_apps"]
    assert "litellm-albandrieu" in ai["workstation_compose"]
    assert any(v["name"] == "vaultwarden" for v in CONFIG["vault"])
    fw = CONFIG["firewall"]
    assert 9922 in fw["keep_tcp_ports"]
    assert "172.17.0.0/24" in fw["keep_cidrs"]


def test_arm_plan_phases_are_ordered() -> None:
    actions = KS.plan_arm(CONFIG, TIERS, running=None)
    phases = [a["phase"] for a in actions]
    # ingress before ai-bots before vault before firewall before shutdown
    order = ["1-ingress", "2-ai-bots", "3-vault", "4-firewall", "5-shutdown"]
    seen = [p for p in order if p in phases]
    assert seen == order
    assert actions[0]["target"] == "cloudflared"
    assert any(a["target"] == "vaultwarden" and a["kind"] == "freeze" for a in actions)


def test_arm_shutdown_excludes_critical_without_flag() -> None:
    running = ["grafana", "sentry", "defectdojo", "postgresql", "truenas"]
    plan = KS.plan_arm(CONFIG, TIERS, running=running)
    stopped = [a["target"] for a in plan if a["phase"] == "5-shutdown"]
    assert "postgresql" not in stopped and "truenas" not in stopped
    assert {"grafana", "sentry", "defectdojo"} <= set(stopped)
    # ascending by tier: low (grafana) before medium (sentry) before high (defectdojo)
    assert stopped.index("grafana") < stopped.index("sentry") < stopped.index("defectdojo")


def test_arm_shutdown_includes_critical_only_with_flag() -> None:
    running = ["grafana", "postgresql", "truenas"]
    plan = KS.plan_arm(CONFIG, TIERS, running=running, include_critical=True)
    stopped = [a["target"] for a in plan if a["phase"] == "5-shutdown"]
    assert "postgresql" in stopped and "truenas" in stopped


def test_nftables_keeps_ssh_lan_and_default_drops() -> None:
    ruleset = KS.render_nftables(CONFIG["firewall"])
    assert "table inet nabla_killswitch" in ruleset
    assert "policy drop;" in ruleset
    assert "tcp dport 9922 accept" in ruleset
    assert "ip saddr 172.17.0.0/24 accept" in ruleset
    assert "ip daddr 172.17.0.0/24 accept" in ruleset
    assert "ct state established,related accept" not in ruleset
    assert "    tcp dport 9922 accept" not in ruleset


def test_disarm_deletes_firewall_then_restarts_critical_first() -> None:
    armed = {"version": 2, "firewall_applied": True, "stopped": [
        {"target": "grafana", "provider": "midclt", "host": "truenas"},
        {"target": "postgresql", "provider": "midclt", "host": "truenas"},
        {"target": "defectdojo", "provider": "midclt", "host": "truenas"},
    ]}
    plan = KS.plan_disarm(CONFIG, TIERS, armed, include_critical=True)
    assert plan[0]["kind"] == "nft-delete"
    restarts = [a["target"] for a in plan if a["kind"] == "start"]
    # descending: critical (postgresql) before high (defectdojo) before low (grafana)
    assert restarts.index("postgresql") < restarts.index("defectdojo") < restarts.index("grafana")
    assert all(a["target"] != "vaultwarden" for a in plan)


NS = "nabla-killswitch"


def _soft_key(tmp_path: Path, name: str) -> Path:
    """Throwaway software key: exercises the same ssh-keygen -Y plumbing as an sk key
    (a real YubiKey needs PIN + touch, so the hardware path is a manual test)."""
    key = tmp_path / name
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    return key


def _allowed(tmp_path: Path, *keys: Path, ns: str = NS) -> Path:
    path = tmp_path / "allowed_signers"
    path.write_text("".join(
        f'{KS.PRINCIPAL} namespaces="{ns}" '
        + " ".join(Path(f"{k}.pub").read_text().split()[:2]) + "\n" for k in keys))
    return path


@needs_keygen
def test_signature_roundtrip_accepts_enrolled_key_and_rejects_the_rest(tmp_path) -> None:
    enrolled, stranger = _soft_key(tmp_path, "enrolled"), _soft_key(tmp_path, "stranger")
    allowed = _allowed(tmp_path, enrolled)
    challenge = tmp_path / "challenge"
    challenge.write_bytes(b"\x01" * 32)
    sig = KS.sign_challenge([enrolled], NS, challenge)
    assert sig and KS.verify_signature(allowed, NS, challenge.read_bytes(), sig) is True
    # tampered challenge, wrong namespace, unenrolled key and garbage all fail closed
    assert KS.verify_signature(allowed, NS, b"\x02" * 32, sig) is False
    assert KS.verify_signature(allowed, "other-namespace", challenge.read_bytes(), sig) is False
    stranger_sig = KS.sign_challenge([stranger], NS, challenge)
    assert stranger_sig and KS.verify_signature(allowed, NS, challenge.read_bytes(), stranger_sig) is False
    assert KS.verify_signature(allowed, NS, challenge.read_bytes(), b"garbage") is False


@needs_keygen
def test_sign_challenge_falls_through_missing_handles_and_returns_none(tmp_path) -> None:
    good = _soft_key(tmp_path, "good")
    challenge = tmp_path / "challenge"
    challenge.write_bytes(b"\x03" * 32)
    # first handle is absent (key not plugged): the next one signs
    assert KS.sign_challenge([tmp_path / "absent", good], NS, challenge)
    assert KS.sign_challenge([tmp_path / "absent"], NS, challenge) is None
    assert KS.sign_challenge([], NS, challenge) is None


@needs_keygen
def test_check_unlock_gates_on_enrolled_public_keys(tmp_path) -> None:
    enrolled, stranger = _soft_key(tmp_path, "enrolled"), _soft_key(tmp_path, "stranger")
    unlock = {"namespace": NS, "allowed_signers": str(_allowed(tmp_path, enrolled)),
              "key_files": [str(enrolled)]}
    assert KS.check_unlock(unlock) is True
    assert KS.check_unlock(dict(unlock, key_files=[str(stranger)])) is False
    assert KS.check_unlock(dict(unlock, allowed_signers=str(tmp_path / "missing"))) is False


def test_disarm_apply_runs_nothing_when_unlock_fails() -> None:
    with mock.patch.object(KS, "check_unlock", return_value=False), \
            mock.patch.object(KS, "_execute") as execute:
        assert KS.main(["disarm", "--apply"]) == 2
    execute.assert_not_called()


ARMED = {"version": 2, "firewall_applied": True, "pending": None, "uncertain": [], "stopped": [
    {"target": "grafana", "provider": "midclt", "host": "truenas"},
    {"target": "localai", "provider": "docker", "host": "workstation"},
]}


def _disarm(tmp_path: Path, guard_status: int) -> tuple[int, list[list[str]], bool]:
    state_file = tmp_path / "armed.json"
    state_file.write_text(json.dumps(ARMED))
    config = {**CONFIG, "unlock": {**CONFIG["unlock"], "state_file": str(state_file)}}
    calls: list[list[str]] = []

    def run(argv, **_kwargs):
        calls.append(argv)
        if argv[-1] == "true" and guard_status:
            raise subprocess.CalledProcessError(guard_status, argv)

    args = mock.Mock(apply=True, include_critical=False)
    with mock.patch.object(KS, "check_unlock", return_value=True), \
            mock.patch.object(KS, "_verify_action"), \
            mock.patch.object(KS.subprocess, "run", side_effect=run):
        code = KS.cmd_disarm(config, TIERS, [], args)
    return code, calls, state_file.exists()


def test_a_managed_profile_refuses_disarm_before_any_change(tmp_path) -> None:
    code, calls, still_armed = _disarm(tmp_path, guard_status=2)
    assert code == 2 and still_armed
    assert [c[-5:] for c in calls] == [[*KS.GUARD, "true"]]


def test_disarm_guards_every_truenas_restart(tmp_path) -> None:
    code, calls, still_armed = _disarm(tmp_path, guard_status=0)
    assert code == 0 and not still_armed
    starts = [c for c in calls if "app.start" in c or c[-2] == "start"]
    remote = [c for c in starts if c[0] == "ssh"]
    assert len(remote) == 1  # only confirmed stopped grafana
    assert all(c[4:6] + c[6:10] == ["sudo", "-n", *KS.GUARD] for c in remote)
    assert ["docker", "start", "localai"] in starts  # the workstation has no profile


def test_arm_never_waits_for_the_profile_guard() -> None:
    plan = KS.plan_arm(CONFIG, TIERS, running={"grafana"})
    with mock.patch.object(KS.subprocess, "run") as run:
        KS._execute(plan, CONFIG, [], apply=True)
    assert run.call_count >= len(plan)
    assert not [c for c in run.call_args_list if KS.GUARD[1] in c.args[0]]


def test_enroll_accepts_only_fido_public_keys(tmp_path) -> None:
    sk = tmp_path / "id_sk.pub"
    sk.write_text("sk-ssh-ed25519@openssh.com AAAAfake comment\n")
    text = KS.build_allowed_signers([sk], NS)
    assert text == f'{KS.PRINCIPAL} namespaces="{NS}" sk-ssh-ed25519@openssh.com AAAAfake\n'
    software = tmp_path / "id_soft.pub"
    software.write_text("ssh-ed25519 AAAAfake comment\n")
    with pytest.raises(ValueError):
        KS.build_allowed_signers([sk, software], NS)


def test_enroll_is_dry_run_without_write(tmp_path) -> None:
    sk = tmp_path / "id_sk"
    Path(f"{sk}.pub").write_text("sk-ssh-ed25519@openssh.com AAAAfake comment\n")
    target = tmp_path / "out" / "allowed_signers"
    cfg = tmp_path / "ks.yml"
    cfg.write_text(Path(KS.CONFIG).read_text().split("unlock:")[0] + "unlock:\n"
                   f"  namespace: {NS}\n  key_files: [{sk}]\n"
                   f"  allowed_signers: {target}\n  state_file: {tmp_path}/armed.json\n")
    assert KS.main(["enroll", "--config", str(cfg)]) == 0
    assert not target.exists()
    assert KS.main(["enroll", "--write", "--config", str(cfg)]) == 0
    assert target.read_text().startswith(f'{KS.PRINCIPAL} namespaces="{NS}" sk-ssh-ed25519@')


def test_check_is_read_only_and_tiers_load_from_catalog() -> None:
    assert KS.main(["check"]) == 0
    tiers = KS.load_tiers(ROOT / "catalog/generated/entities.json")
    assert tiers["truenas"]["criticality"] == "critical"
    assert tiers["vaultwarden"]["criticality"] == "high"


SERVICES_FIX = [
    {"id": "2fauth", "runtime": {"appId": "twofactor-auth"}},
    {"id": "litellm", "runtime": {"appId": "litellm"}},
]


def test_build_command_midclt_resolves_catalog_id_to_appid() -> None:
    stop = {"kind": "stop", "provider": "midclt", "target": "2fauth",
            "host": "truenas", "detail": ""}
    assert KS.build_command(stop, SERVICES_FIX, None) == \
        ["midclt", "call", "-j", "app.stop", "twofactor-auth"]
    start = dict(stop, kind="start")
    assert KS.build_command(start, SERVICES_FIX, None)[3:] == ["app.start", "twofactor-auth"]


def test_build_command_docker_and_nft() -> None:
    fw = {"table": "nabla_killswitch"}
    stop = {"kind": "stop", "provider": "docker", "target": "ollama-gpu",
            "host": "workstation", "detail": ""}
    assert KS.build_command(stop, [], fw) == ["docker", "stop", "ollama-gpu"]
    nft_apply = {"kind": "nft-apply", "provider": "nft", "target": "nabla_killswitch",
                 "host": "truenas", "detail": ""}
    assert KS.build_command(nft_apply, [], fw) == ["nft", "-f", "-"]
    nft_del = dict(nft_apply, kind="nft-delete")
    assert KS.build_command(nft_del, [], fw) == ["nft", "delete", "table", "inet", "nabla_killswitch"]


def test_run_ssh_sudo_for_remote_local_for_workstation_and_gated() -> None:
    with mock.patch.object(KS.subprocess, "run") as run:
        KS._run("truenas", ["midclt", "call", "-j", "app.stop", "litellm"], apply=True)
        assert run.call_args.args[0] == [
            "ssh", "-o", "BatchMode=yes", "truenas", "sudo", "-n",
            "midclt", "call", "-j", "app.stop", "litellm"]
    with mock.patch.object(KS.subprocess, "run") as run:
        KS._run("workstation", ["docker", "stop", "ollama-gpu"], apply=True)
        assert run.call_args.args[0] == ["docker", "stop", "ollama-gpu"]
    with mock.patch.object(KS.subprocess, "run") as run:
        KS._run("truenas", ["nft", "-f", "-"], apply=False)  # dry-run never executes
        run.assert_not_called()


def test_execute_dispatches_plan_with_stdin_and_lock() -> None:
    config = KS.load_config()
    actions = [
        {"kind": "freeze", "provider": "docod", "target": "vaultwarden",
         "host": "truenas", "detail": "lock-cli"},
        {"kind": "nft-apply", "provider": "nft", "target": "nabla_killswitch",
         "host": "truenas", "detail": ""},
        {"kind": "stop-by-tier", "provider": "midclt", "target": "<running apps>",
         "host": "truenas", "detail": "x"},  # summary row must execute nothing
    ]
    with mock.patch.object(KS.subprocess, "run") as run:
        KS._execute(actions, config, [], apply=True)
    cmds = [c.args[0] for c in run.call_args_list]
    assert ["ssh", "-o", "BatchMode=yes", "truenas", "sudo", "-n",
            "docker", "stop", "vaultwarden"] in cmds
    assert ["bw", "lock"] in cmds
    nft_call = next(c for c in run.call_args_list if c.args[0][-3:] == ["nft", "-f", "-"])
    assert "policy drop;" in nft_call.kwargs["input"]
    assert "tcp dport 9922 accept" in nft_call.kwargs["input"]
    assert all(c.args[0][-1] != "<running apps>" for c in run.call_args_list)


def test_arm_apply_refuses_without_acknowledge_and_runs_nothing() -> None:
    with mock.patch.object(KS.subprocess, "run") as run:
        rc = KS.main(["arm", "--apply"])
    assert rc == 2
    run.assert_not_called()


def test_arm_dry_run_executes_nothing() -> None:
    with mock.patch.object(KS.subprocess, "run") as run:
        assert KS.main(["arm"]) == 0
    run.assert_not_called()


def test_active_plan_skips_inactive_and_deduplicates_runtime_aliases() -> None:
    services = [
        {"id": "litellm", "runtime": {"appId": "ai"}},
        {"id": "openwebui", "runtime": {"appId": "ai"}},
    ]
    with mock.patch.object(KS, "_capture", return_value="cloudflared\trunning\nvaultwarden\texited\n") as capture:
        actions = KS._active_actions(CONFIG, TIERS, services, {"openwebui", "grafana"}, False)
    assert sum(a.get("runtime_target") == "ai" for a in actions) == 1
    assert {a["target"] for a in actions if a["kind"] in KS.STOP_KINDS} == {
        "cloudflared", "litellm", "grafana"
    }
    assert capture.call_count == 2


def test_partial_arm_persists_intent_and_confirmed_results(tmp_path) -> None:
    state_file = tmp_path / "armed.json"
    cfg = {**CONFIG, "unlock": {**CONFIG["unlock"], "state_file": str(state_file)}}
    actions = [KS._action("1-ingress", "stop", "cloudflared", "docker"),
               KS._action("2-ai-bots", "stop", "grafana"),
               KS._action("4-firewall", "nft-apply", "nabla_killswitch", "nft")]
    def execute(block, *_args, **_kwargs):
        action = block[0]
        assert json.loads(state_file.read_text())["pending"] == action
        if action["target"] == "grafana":
            raise subprocess.CalledProcessError(1, ["fake"])
    args = mock.Mock(apply=True, acknowledge=KS.ARM_ACK, include_critical=False)
    with mock.patch.object(KS, "live_running_catalog_ids", return_value=set()), \
            mock.patch.object(KS, "_active_actions", return_value=actions), \
            mock.patch.object(KS, "_capture", return_value=""), \
            mock.patch.object(KS, "_verify_action"), \
            mock.patch.object(KS, "_execute", side_effect=execute):
        assert KS.cmd_arm(cfg, TIERS, [], args) == 2
    state = json.loads(state_file.read_text())
    assert [a["target"] for a in state["stopped"]] == ["cloudflared"]
    assert [a["target"] for a in state["uncertain"]] == ["grafana"]
    assert state["firewall_applied"] is True
    assert state_file.stat().st_mode & 0o777 == 0o600
    with mock.patch.object(KS, "live_running_catalog_ids") as live:
        assert KS.cmd_arm(cfg, TIERS, [], args) == 2
    live.assert_not_called()


def test_disarm_refuses_no_journal_or_uncertain_until_review(tmp_path) -> None:
    state_file = tmp_path / "armed.json"
    cfg = {**CONFIG, "unlock": {**CONFIG["unlock"], "state_file": str(state_file)}}
    args = mock.Mock(apply=True, acknowledge="", include_critical=False)
    with mock.patch.object(KS, "check_unlock", return_value=True), \
            mock.patch.object(KS, "_execute") as execute:
        assert KS.cmd_disarm(cfg, TIERS, [], args) == 2
        KS._write_state(cfg, {**ARMED, "pending": KS._action("4-firewall", "nft-apply", "fw")})
        assert KS.cmd_disarm(cfg, TIERS, [], args) == 2
    execute.assert_not_called()


def test_failing_disarm_keeps_remaining_work_and_does_not_open_ingress(tmp_path) -> None:
    sf = tmp_path / "armed.json"
    cfg = {**CONFIG, "unlock": {**CONFIG["unlock"], "state_file": str(sf)}}
    entries = [KS._action("1-ingress", "stop", "cloudflared", "docker"),
               KS._action("5-shutdown", "stop", "grafana")]
    KS._write_state(cfg, {**ARMED, "stopped": entries})
    def execute(block, *_args, **_kwargs):
        if block[0]["target"] == "grafana":
            raise subprocess.CalledProcessError(1, ["fake"])
    args = mock.Mock(apply=True, acknowledge="", include_critical=False)
    with mock.patch.object(KS, "check_unlock", return_value=True), \
            mock.patch.object(KS, "_run"), \
            mock.patch.object(KS, "_verify_action"), \
            mock.patch.object(KS, "_execute", side_effect=execute) as run:
        assert KS.cmd_disarm(cfg, TIERS, [], args) == 2
    state = json.loads(sf.read_text())
    assert state["firewall_applied"] is False
    assert len(state["stopped"]) == 2
    assert state["uncertain"][0]["target"] == "grafana"
    assert all(c.args[0][0]["target"] != "cloudflared" for c in run.call_args_list)


def test_verify_action_rejects_successful_command_without_expected_runtime_state() -> None:
    action = KS._action("1-ingress", "stop", "cloudflared", "docker")
    with mock.patch.object(KS, "_capture", return_value="running"):
        with pytest.raises(ValueError):
            KS._verify_action(action, [], CONFIG)
    with mock.patch.object(KS, "_capture", return_value="exited"):
        KS._verify_action(action, [], CONFIG)


def test_missing_docod_is_partial_not_already_stopped() -> None:
    with mock.patch.object(KS, "_capture", return_value=""):
        actions = KS._active_actions(CONFIG, TIERS, [], set(), False)
    assert any(a["target"] == "cloudflared" and a["kind"] == "unresolved" for a in actions)
    assert any(a["kind"] == "nft-apply" for a in actions)
