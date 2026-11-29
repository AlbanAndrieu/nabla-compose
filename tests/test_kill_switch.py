"""Offline contract for the homelab kill switch (scripts/truenas/kill-switch.py)."""
from __future__ import annotations

import hashlib
import hmac
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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
    assert "ct state established,related accept" in ruleset


def test_disarm_deletes_firewall_then_restarts_critical_first() -> None:
    armed = {"stopped": [
        {"target": "grafana", "provider": "midclt", "host": "truenas"},
        {"target": "postgresql", "provider": "midclt", "host": "truenas"},
        {"target": "defectdojo", "provider": "midclt", "host": "truenas"},
    ]}
    plan = KS.plan_disarm(CONFIG, TIERS, armed, include_critical=True)
    assert plan[0]["kind"] == "nft-delete"
    restarts = [a["target"] for a in plan if a["kind"] == "start"]
    # descending: critical (postgresql) before high (defectdojo) before low (grafana)
    assert restarts.index("postgresql") < restarts.index("defectdojo") < restarts.index("grafana")
    assert plan[-1]["kind"] == "start+manual-unlock"


def test_verify_unlock_matches_only_a_real_yubikey_response() -> None:
    # Fixtures computed at runtime so no secret-looking literal lives in source.
    secret = bytes(range(1, 21)).hex()
    challenge = (b"\xaa\xbb\xcc\xdd" * 8).hex()
    good = hmac.new(bytes.fromhex(secret), bytes.fromhex(challenge), hashlib.sha1).hexdigest()
    assert KS.verify_unlock([secret], challenge, good) is True
    assert KS.verify_unlock([secret], challenge, "00" * 20) is False
    assert KS.verify_unlock([secret], challenge, "not-hex") is False
    assert KS.verify_unlock([], challenge, good) is False
    # a second enrolled key also unlocks
    other = (b"\xee" * 20).hex()
    assert KS.verify_unlock([other, secret], challenge, good) is True


def test_check_is_read_only_and_tiers_load_from_catalog() -> None:
    assert KS.main(["check"]) == 0
    tiers = KS.load_tiers(ROOT / "catalog/generated/entities.json")
    assert tiers["truenas"]["criticality"] == "critical"
    assert tiers["vaultwarden"]["criticality"] == "high"
