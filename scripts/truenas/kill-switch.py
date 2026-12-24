#!/usr/bin/env python3
"""Homelab kill switch: panic-stop AI/bots and public ingress, freeze Vaultwarden,
cut TrueNAS egress (keeping the LAN + SSH 9922 unlock channel), and shut services
down by BIA tier. Disarm is gated by a FIDO2 (ssh-sk) signature over a fresh random
challenge, verified against enrolled PUBLIC keys: nothing secret is stored for it.

`check` (default) is READ-ONLY: it prints the ordered plan and the nftables ruleset
and executes nothing. `arm --apply` additionally requires --acknowledge so it can
never fire by accident; `disarm --apply` requires a valid YubiKey signature (PIN +
touch). `unlock-test` runs that same gate and executes nothing else. The owner runs
--apply over the YubiKey SSH session after reviewing `check`; agents only ever run
`check`. See docs/runbooks/kill-switch-20261129.md.
"""
from __future__ import annotations

import argparse
import json
import secrets as _secrets
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config/truenas/kill-switch.yml"
SERVICES = ROOT / "catalog/generated/operator-inventory.json"

TIER_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
ARM_ACK = "I_ARM_THE_HOMELAB_KILL_SWITCH"
STOP_KINDS = {"stop", "freeze"}
START_KINDS = {"start", "start+manual-unlock"}
LOCAL_HOSTS = {"workstation", "local"}
# Restarts obey the operational profile of the TrueNAS host; stops never wait for it.
GUARD = ["python3", "/mnt/cpool/compose/nabla-compose/scripts/truenas/operational_profile_state.py",
         "run", "--"]
PRINCIPAL = "killswitch"  # principal name in the allowed_signers file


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


def load_services(path: Path = SERVICES) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8")).get("services", [])


def resolve_app_name(catalog_id: str, services: list[dict]) -> str:
    """Catalog id -> live TrueNAS app name (runtime.appId), falling back to the id."""
    for svc in services:
        if svc.get("id") == catalog_id:
            return (svc.get("runtime") or {}).get("appId") or catalog_id
    return catalog_id


def appid_to_catalog(services: list[dict]) -> dict:
    """Reverse map: live TrueNAS appId -> catalog id (for tiering live apps)."""
    out: dict[str, str] = {}
    for svc in services:
        appid = (svc.get("runtime") or {}).get("appId")
        if appid:
            out[appid] = svc["id"]
    return out


def _action(phase, kind, target, provider="midclt", host="truenas", detail=""):
    return {
        "phase": phase, "kind": kind, "provider": provider,
        "target": target, "host": host, "detail": detail,
    }


def plan_arm(config, tiers, running=None, include_critical=False) -> list[dict]:
    """Ordered ARM actions. `running` is the set of live app catalog ids; when None
    the shutdown phase is summarised instead of enumerating the catalog."""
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


def build_allowed_signers(pub_files, namespace: str) -> str:
    """allowed_signers text from FIDO (sk-*) public keys only; a software key would
    make the YubiKey unnecessary, so it is refused."""
    lines = []
    for pub in pub_files:
        fields = Path(pub).read_text(encoding="utf-8").split()
        if len(fields) < 2 or not fields[0].startswith("sk-"):
            raise ValueError(f"{pub}: not a FIDO sk-* public key")
        lines.append(f'{PRINCIPAL} namespaces="{namespace}" {fields[0]} {fields[1]}')
    return "\n".join(lines) + "\n"


def sign_challenge(key_files, namespace: str, challenge_path: Path) -> bytes | None:
    """Signature from the first key handle that signs, else None. Output is not
    captured so the PIN prompt and the touch hint reach the operator's terminal.
    PIN and touch are enforced by the key (handle created with verify-required),
    not re-checked here."""
    sig_path = Path(f"{challenge_path}.sig")
    for key in key_files:
        sig_path.unlink(missing_ok=True)
        try:
            done = subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key),
                                   "-n", namespace, str(challenge_path)], check=False)
        except FileNotFoundError:
            return None
        if done.returncode == 0 and sig_path.is_file():
            return sig_path.read_bytes()
    return None


def verify_signature(allowed_signers: Path, namespace: str, challenge: bytes,
                     signature: bytes) -> bool:
    """True iff `signature` is a valid ssh-keygen -Y signature of `challenge` by a key
    in `allowed_signers`, within `namespace`. Fails closed (tool missing = False)."""
    with tempfile.TemporaryDirectory() as tmp:
        sig = Path(tmp) / "challenge.sig"
        sig.write_bytes(signature)
        try:
            done = subprocess.run(
                ["ssh-keygen", "-Y", "verify", "-f", str(allowed_signers), "-I", PRINCIPAL,
                 "-n", namespace, "-s", str(sig)],
                input=challenge, capture_output=True, check=False)
        except FileNotFoundError:
            return False
    return done.returncode == 0


def check_unlock(unlock: dict) -> bool:
    """The disarm gate: a fresh random challenge must come back signed by an enrolled
    key. Executes nothing else."""
    allowed = Path(unlock["allowed_signers"]).expanduser()
    if not allowed.is_file():
        print("refused: no enrolled YubiKey public keys (run `enroll --write`)",
              file=sys.stderr)
        return False
    namespace = unlock.get("namespace", "nabla-killswitch")
    keys = [Path(k).expanduser() for k in unlock.get("key_files", [])]
    with tempfile.TemporaryDirectory() as tmp:
        challenge = Path(tmp) / "challenge"
        challenge.write_bytes(_secrets.token_bytes(32))
        signature = sign_challenge(keys, namespace, challenge)
        if signature is None:
            print("refused: YubiKey signature failed (key present, PIN entered, touched?)",
                  file=sys.stderr)
            return False
        if not verify_signature(allowed, namespace, challenge.read_bytes(), signature):
            print("refused: signature did not match an enrolled key", file=sys.stderr)
            return False
    return True


def build_command(action: dict, services: list[dict], firewall: dict | None) -> list[str]:
    """The host-relative argv for one action (``_run`` adds ssh+sudo for remotes).
    Pure and deterministic so it can be unit-tested without touching a host."""
    kind, provider, target = action["kind"], action["provider"], action["target"]
    if provider == "midclt":
        verb = "app.start" if kind in START_KINDS else "app.stop"
        return ["midclt", "call", "-j", verb, resolve_app_name(target, services)]
    if provider in ("docker", "docod"):
        # Doco-CD stacks (cloudflared, vaultwarden) and workstation compose apps
        # share a container name; a Doco-CD poll may redeploy a stopped stack, so
        # the runbook notes stopping doco-cd first for a durable freeze.
        verb = "start" if kind in START_KINDS else "stop"
        return ["docker", verb, target]
    if provider == "nft":
        table = (firewall or {}).get("table", "nabla_killswitch")
        if kind == "nft-delete":
            return ["nft", "delete", "table", "inet", table]
        return ["nft", "-f", "-"]  # ruleset piped on stdin by _run
    raise ValueError(f"unknown provider {provider!r}")


def _run(host: str, argv: list[str], apply: bool, input_text: str | None = None) -> None:
    """Run argv on `host`: locally for the workstation, else over the YubiKey SSH
    ControlMaster with `sudo -n` (midclt/docker/nft need root on TrueNAS)."""
    if host in LOCAL_HOSTS:
        full = argv
    else:
        full = ["ssh", "-o", "BatchMode=yes", host, "sudo", "-n", *argv]
    note = " <ruleset-on-stdin>" if input_text is not None else ""
    print(f"   $ {' '.join(full)}{note}")
    if apply:
        subprocess.run(full, input=input_text, text=True, check=True)


def _execute(actions: list[dict], config: dict, services: list[dict], apply: bool) -> None:
    fw = config.get("firewall") or {}
    for a in actions:
        if a["kind"] == "stop-by-tier":
            continue  # summary row only; never present in an --apply plan
        input_text = render_nftables(fw) if a["kind"] == "nft-apply" else None
        command = build_command(a, services, fw)
        if a["kind"] in START_KINDS and a["host"] not in LOCAL_HOSTS:
            command = [*GUARD, *command]
        _run(a["host"], command, apply, input_text=input_text)
        if a["kind"] == "freeze" and a["detail"] == "lock-cli":
            _run("workstation", ["bw", "lock"], apply)
        if a["kind"] == "start+manual-unlock":
            print("   ! Vaultwarden started — unlock it by hand (master password)")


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
    print("\n# Disarm is YubiKey-gated (FIDO2 ssh-sk signature, PIN + touch).")
    print(f"# Run `kill-switch.py arm --apply --acknowledge {ARM_ACK}` on the "
          "workstation over the YubiKey SSH session. Agents only run `check`.")
    return 0


def live_running_catalog_ids(services, host="truenas") -> set[str]:  # pragma: no cover - host I/O
    """RUNNING TrueNAS apps, mapped from live appId to catalog id for tiering."""
    out = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", host, "sudo", "-n", "midclt", "call",
         "app.query", '[["state","=","RUNNING"]]', '{"select":["name"]}'],
        capture_output=True, text=True, check=True).stdout
    rev = appid_to_catalog(services)
    return {rev.get(r["name"], r["name"]) for r in json.loads(out) if r.get("name")}


def _write_state(config: dict, state: dict) -> None:
    sf = Path((config.get("unlock") or {})["state_file"]).expanduser()
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def cmd_arm(config, tiers, services, args) -> int:
    if not args.apply:
        return cmd_check(config, tiers, args)
    if args.acknowledge != ARM_ACK:
        print(f"refused: arm --apply requires --acknowledge {ARM_ACK}", file=sys.stderr)
        return 2
    host = (config.get("firewall") or {}).get("host", "truenas")
    running = live_running_catalog_ids(services, host=host)
    actions = plan_arm(config, tiers, running=running, include_critical=args.include_critical)
    _print_plan("ARM (executing)", actions)
    _execute(actions, config, services, apply=True)
    stopped = [{"target": a["target"], "provider": a["provider"], "host": a["host"]}
               for a in actions if a["kind"] in STOP_KINDS]
    _write_state(config, {"stopped": stopped})
    return 0


def cmd_disarm(config, tiers, services, args) -> int:
    unlock = config.get("unlock") or {}
    if not args.apply:
        print("disarm is a no-op without --apply; it would ask the YubiKey for a "
              "signature (PIN + touch) and, once valid, reverse the arm.")
        return 0
    if not check_unlock(unlock):
        return 2
    state_file = Path(unlock["state_file"]).expanduser()
    armed = json.loads(state_file.read_text()) if state_file.is_file() else {}
    actions = plan_disarm(config, tiers, armed, include_critical=args.include_critical)
    _print_plan("DISARM (YubiKey accepted)", actions)
    # Before the first change: a refusal must not leave a half-disarmed homelab.
    hosts = {a["host"] for a in actions if a["kind"] in START_KINDS} - LOCAL_HOSTS
    try:
        for host in sorted(hosts):
            _run(host, [*GUARD, "true"], apply=True)
    except subprocess.CalledProcessError:
        print("refused: operational profile guard; nothing changed, the kill switch stays armed",
              file=sys.stderr)
        return 2
    _execute(actions, config, services, apply=True)
    state_file.unlink(missing_ok=True)
    return 0


def cmd_unlock_test(config) -> int:
    """Validate the YubiKey round trip without disarming anything."""
    if not check_unlock(config.get("unlock") or {}):
        return 2
    print("unlock OK: signature accepted, nothing executed")
    return 0


def cmd_enroll(config, args) -> int:
    """Build allowed_signers from the public keys next to the configured key handles.
    Public keys only; nothing is written to a YubiKey."""
    unlock = config.get("unlock") or {}
    pubs = [Path(f"{Path(k).expanduser()}.pub") for k in unlock.get("key_files", [])]
    try:
        text = build_allowed_signers(pubs, unlock.get("namespace", "nabla-killswitch"))
    except (OSError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    target = Path(unlock["allowed_signers"]).expanduser()
    print(f"{len(pubs)} FIDO public key(s) -> {target}")
    if not args.write:
        print("dry run: add --write to create the file")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    target.chmod(0o600)  # public keys, but write access to this file decides who can disarm
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["check", "arm", "disarm", "enroll", "unlock-test"],
                   nargs="?", default="check")
    p.add_argument("--apply", action="store_true", help="actually run (owner only)")
    p.add_argument("--write", action="store_true", help="enroll: write allowed_signers")
    p.add_argument("--acknowledge", default="", help=f"required for arm --apply: {ARM_ACK}")
    p.add_argument("--include-critical", action="store_true",
                   help="also stop the critical tier (postgresql/traefik/truenas)")
    p.add_argument("--config", type=Path, default=CONFIG)
    args = p.parse_args(argv)
    config = load_config(args.config)
    tiers = load_tiers(ROOT / (config.get("shutdown") or {}).get(
        "tiers_source", "catalog/generated/entities.json"))
    services = load_services()
    if args.command == "arm":
        return cmd_arm(config, tiers, services, args)
    if args.command == "disarm":
        return cmd_disarm(config, tiers, services, args)
    if args.command == "enroll":
        return cmd_enroll(config, args)
    if args.command == "unlock-test":
        return cmd_unlock_test(config)
    return cmd_check(config, tiers, args)


if __name__ == "__main__":
    raise SystemExit(main())
