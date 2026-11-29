#!/usr/bin/env python3
"""Homelab kill switch: panic-stop AI/bots and public ingress, freeze Vaultwarden,
cut TrueNAS egress (keeping the LAN + SSH 9922 unlock channel), and shut services
down by BIA tier. Disarm is gated by a YubiKey HMAC-SHA1 challenge-response.

`check` (default) is READ-ONLY: it prints the ordered plan and the nftables ruleset
and executes nothing. `arm`/`disarm` only act with --apply. The owner runs --apply
over the YubiKey SSH session after reviewing `check`; agents only ever run `check`.
See docs/runbooks/kill-switch-20261129.md.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets as _secrets
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config/truenas/kill-switch.yml"

TIER_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_tiers(path: Path) -> dict:
    """Map catalog id -> {criticality, state} from generated entities."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tiers: dict[str, dict] = {}
    for entity in data.get("entities", []):
        name = str(entity.get("entityRef", "")).split("/")[-1]
        labels = (entity.get("metadata") or {}).get("labels") or {}
        if name:
            tiers[name] = {
                "criticality": labels.get("albandrieu.com/business-criticality"),
                "state": labels.get("albandrieu.com/operational-state"),
            }
    return tiers


def _action(phase, kind, target, provider="midclt", host="truenas", detail=""):
    return {
        "phase": phase, "kind": kind, "provider": provider,
        "target": target, "host": host, "detail": detail,
    }


def plan_arm(config, tiers, running=None, include_critical=False) -> list[dict]:
    """Ordered ARM actions. `running` is the set of live TrueNAS app names; when
    None the shutdown phase is summarised instead of enumerating the catalog."""
    actions: list[dict] = []
    for item in config.get("ingress", []):
        actions.append(_action("1-ingress", "stop", item["name"],
                               item.get("provider", "docod"),
                               item.get("host", "truenas"), item.get("note", "")))
    ai = config.get("ai_and_bots", {}) or {}
    for name in ai.get("truenas_apps", []):
        actions.append(_action("2-ai-bots", "stop", name, "midclt", "truenas"))
    for name in ai.get("workstation_compose", []):
        actions.append(_action("2-ai-bots", "stop", name, "docker", "workstation"))
    for item in config.get("vault", []):
        actions.append(_action("3-vault", "freeze", item["name"],
                               item.get("provider", "docod"), item.get("host", "truenas"),
                               "lock-cli" if item.get("lock_cli") else ""))
    fw = config.get("firewall")
    if fw:
        actions.append(_action("4-firewall", "nft-apply", fw.get("table", "nabla_killswitch"),
                               "nft", fw.get("host", "truenas"), fw.get("mode", "")))

    order = (config.get("shutdown") or {}).get("ascending", ["low", "medium", "high"])
    already = {a["target"] for a in actions}

    def rank(name: str) -> int:
        return TIER_RANK.get((tiers.get(name) or {}).get("criticality"), 0)

    if running is None:
        counts = {t: 0 for t in order}
        for name, meta in tiers.items():
            c = meta.get("criticality")
            if meta.get("state") == "active" and c in counts and name not in already:
                counts[c] += 1
        actions.append(_action(
            "5-shutdown", "stop-by-tier", "<running apps>", "midclt", "truenas",
            detail=f"ascending {order}; counts~={counts}; "
                   f"critical {'included' if include_critical else 'excluded'}"))
        return actions

    for name in sorted(running, key=rank):
        c = (tiers.get(name) or {}).get("criticality")
        if c == "critical" and not include_critical:
            continue
        if name in already:
            continue
        actions.append(_action("5-shutdown", "stop", name, "midclt", "truenas", detail=c or "low"))
    return actions


def plan_disarm(config, tiers, armed_state, include_critical=False) -> list[dict]:
    """Reverse ARM: drop the firewall table, restart what we stopped (critical
    first), then hand Vaultwarden back to the operator for a manual unlock."""
    actions: list[dict] = []
    fw = config.get("firewall")
    if fw:
        actions.append(_action("1-firewall", "nft-delete", fw.get("table", "nabla_killswitch"),
                               "nft", fw.get("host", "truenas")))

    def rank(item: dict) -> int:
        return -TIER_RANK.get((tiers.get(item.get("target")) or {}).get("criticality"), 0)

    for item in sorted((armed_state or {}).get("stopped", []), key=rank):
        actions.append(_action("2-restart", "start", item["target"],
                               item.get("provider", "midclt"), item.get("host", "truenas")))
    for item in config.get("vault", []):
        actions.append(_action("3-vault", "start+manual-unlock", item["name"],
                               item.get("provider", "docod"), item.get("host", "truenas"),
                               "operator enters the master password"))
    return actions


def render_nftables(fw: dict) -> str:
    """Reversible named table: default-drop input+output, keep loopback,
    established/related, the management CIDRs, and the SSH unlock port."""
    table = fw.get("table", "nabla_killswitch")
    cidrs = fw.get("keep_cidrs", [])
    ports = fw.get("keep_tcp_ports", [])
    out = [f"table inet {table} {{", "  chain input {",
           "    type filter hook input priority 0; policy drop;",
           "    iif lo accept", "    ct state established,related accept"]
    out += [f"    ip saddr {c} accept" for c in cidrs]
    out += [f"    tcp dport {p} accept" for p in ports]
    out += ["  }", "  chain output {",
            "    type filter hook output priority 0; policy drop;",
            "    oif lo accept", "    ct state established,related accept"]
    out += [f"    ip daddr {c} accept" for c in cidrs]
    out += ["  }", "}"]
    return "\n".join(out)


def verify_unlock(secrets_hex, challenge_hex: str, response_hex: str) -> bool:
    """True iff the YubiKey response equals HMAC-SHA1(secret, challenge) for any
    enrolled secret. Constant-time; secrets and responses are never logged."""
    try:
        challenge = bytes.fromhex(challenge_hex)
        response = bytes.fromhex(response_hex.strip())
    except ValueError:
        return False
    ok = False
    for sec_hex in secrets_hex:
        try:
            secret = bytes.fromhex(sec_hex.strip())
        except ValueError:
            continue
        expected = hmac.new(secret, challenge, hashlib.sha1).digest()
        if hmac.compare_digest(expected, response):
            ok = True
    return ok


def _print_plan(title: str, actions: list[dict]) -> None:
    print(f"# {title}")
    for a in actions:
        detail = f"  ({a['detail']})" if a["detail"] else ""
        print(f"  [{a['phase']}] {a['kind']:<20} {a['provider']}:{a['host']}/{a['target']}{detail}")


def cmd_check(config, tiers, args) -> int:
    actions = plan_arm(config, tiers, running=None, include_critical=args.include_critical)
    _print_plan("ARM plan (dry-run — nothing executed)", actions)
    fw = config.get("firewall")
    if fw:
        print("\n# nftables ruleset that ARM would load (reversible table):")
        print(render_nftables(fw))
    print("\n# Disarm is YubiKey-gated (HMAC-SHA1 slot "
          f"{(config.get('unlock') or {}).get('slot', 2)}).")
    print("# Run `kill-switch.py arm --apply` on the workstation over the YubiKey "
          "SSH session to execute. Agents only run `check`.")
    return 0


def _challenge_response(slot: int, challenge_hex: str) -> str:
    return subprocess.run(["ykchalresp", f"-{slot}", challenge_hex],
                          capture_output=True, text=True, check=True).stdout


def cmd_disarm(config, tiers, args) -> int:
    unlock = config.get("unlock") or {}
    if not args.apply:
        print("disarm is a no-op without --apply; it would challenge the YubiKey "
              f"(slot {unlock.get('slot', 2)}) and, on a valid touch, reverse the arm.")
        return 0
    expected_file = Path(unlock["expected_file"])
    if not expected_file.is_file():
        print("refused: no enrolled YubiKey secret file", file=sys.stderr)
        return 2
    secrets_hex = [ln for ln in expected_file.read_text().splitlines() if ln.strip()]
    challenge = _secrets.token_hex(32)
    try:
        response = _challenge_response(unlock.get("slot", 2), challenge)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("refused: YubiKey challenge-response failed (key present and touched?)",
              file=sys.stderr)
        return 2
    if not verify_unlock(secrets_hex, challenge, response):
        print("refused: YubiKey response did not match an enrolled key", file=sys.stderr)
        return 2
    state_file = Path(unlock["state_file"])
    armed = json.loads(state_file.read_text()) if state_file.is_file() else {}
    actions = plan_disarm(config, tiers, armed, include_critical=args.include_critical)
    _print_plan("DISARM (YubiKey accepted)", actions)
    _execute(actions)
    state_file.unlink(missing_ok=True)
    return 0


def _execute(actions: list[dict]) -> None:  # pragma: no cover - owner-run host I/O
    for a in actions:
        print(f"-> {a['kind']} {a['target']} on {a['host']}")
        # Owner reviews `check` first; concrete midclt/docker/nft invocations are
        # documented in the runbook and wired per host before the first live arm.
        raise SystemExit("live execution is intentionally owner-wired; see runbook")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["check", "arm", "disarm"], nargs="?", default="check")
    p.add_argument("--apply", action="store_true", help="actually run (owner only)")
    p.add_argument("--include-critical", action="store_true",
                   help="also stop the critical tier (postgresql/traefik/truenas)")
    p.add_argument("--config", type=Path, default=CONFIG)
    args = p.parse_args(argv)
    config = load_config(args.config)
    tiers = load_tiers(ROOT / (config.get("shutdown") or {}).get(
        "tiers_source", "catalog/generated/entities.json"))
    if args.command == "disarm":
        return cmd_disarm(config, tiers, args)
    if args.command == "arm" and args.apply:
        print("live arm is intentionally owner-wired; review `check` then wire per "
              "the runbook before the first arm", file=sys.stderr)
        return 2
    return cmd_check(config, tiers, args)


if __name__ == "__main__":
    raise SystemExit(main())
