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
import fcntl
import json
import os
import shlex
import secrets as _secrets
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config/truenas/kill-switch.yml"
SERVICES = ROOT / "catalog/generated/operator-inventory.json"

TIER_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
ARM_ACK = "I_ARM_THE_HOMELAB_KILL_SWITCH"
RECONCILE_ACK = "I_HAVE_RECONCILED_UNCERTAIN_ACTIONS"
ACTION_TIMEOUT = 180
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
    """Restart only confirmed stopped workloads; restore ingress last."""
    actions: list[dict] = []
    fw = config.get("firewall")
    if fw and armed_state.get("firewall_applied", False):
        actions.append(_action("1-firewall", "nft-delete", fw.get("table", "nabla_killswitch"),
                               "nft", fw.get("host", "truenas")))

    def rank(item: dict) -> int:
        if item.get("phase") == "1-ingress":
            return 10
        return -TIER_RANK.get((tiers.get(item.get("target")) or {}).get("criticality"), 0)

    for item in sorted(armed_state.get("stopped", []), key=rank):
        vault = item.get("kind") == "freeze"
        action = _action("3-vault" if vault else "2-restart",
                         "start+manual-unlock" if vault else "start", item["target"],
                         item.get("provider", "midclt"), item.get("host", "truenas"))
        action["runtime_target"] = item.get("runtime_target", item["target"])
        actions.append(action)
    return actions


def render_nftables(fw: dict) -> str:
    """Host confinement only: keep loopback and approved LAN, not established WAN.

    Forwarded Docker/VM traffic and other hosts require independent controls.
    """
    table = fw.get("table", "nabla_killswitch")
    cidrs = fw.get("keep_cidrs", [])
    ports = fw.get("keep_tcp_ports", [])
    out = [f"table inet {table} {{", "  chain input {",
           "    type filter hook input priority 0; policy drop;",
           "    iif lo accept"]
    out += [f"    ip saddr {c} tcp dport {p} accept" for c in cidrs for p in ports]
    out += [f"    ip saddr {c} accept" for c in cidrs]
    out += ["  }", "  chain output {",
            "    type filter hook output priority 0; policy drop;",
            "    oif lo accept"]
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
        return ["midclt", "call", "-j", verb, action.get("runtime_target") or resolve_app_name(target, services)]
    if provider in ("docker", "docod"):
        # Doco-CD stacks (cloudflared, vaultwarden) and workstation compose apps
        # share a container name; a Doco-CD poll may redeploy a stopped stack, so
        # the runbook notes stopping doco-cd first for a durable freeze.
        verb = "start" if kind in START_KINDS else "stop"
        return ["docker", verb, action.get("runtime_target", target)]
    if provider == "cli" and kind == "lock-cli":
        return ["bw", "lock"]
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
        full = ["ssh", "-o", "BatchMode=yes", host, "sudo", "-n", *(shlex.quote(x) for x in argv)]
    note = " <ruleset-on-stdin>" if input_text is not None else ""
    print(f"   $ {' '.join(full)}{note}")
    if apply:
        subprocess.run(full, input=input_text, text=True, check=True, timeout=ACTION_TIMEOUT)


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


def _capture(host: str, argv: list[str]) -> str:
    full = argv if host in LOCAL_HOSTS else [
        "ssh", "-o", "BatchMode=yes", host, "sudo", "-n", *(shlex.quote(x) for x in argv)
    ]
    return subprocess.run(full, capture_output=True, text=True, check=True,
                          timeout=ACTION_TIMEOUT).stdout


def live_running_catalog_ids(services, host="truenas") -> set[str]:
    """RUNNING TrueNAS apps, mapped from live appId to catalog id for tiering."""
    out = _capture(host, ["midclt", "call", "app.query", '[["state","=","RUNNING"]]',
                          '{"select":["name"]}'])
    rev = appid_to_catalog(services)
    return {rev.get(r["name"], r["name"]) for r in json.loads(out) if r.get("name")}


def _active_actions(config, tiers, services, running, include_critical) -> list[dict]:
    """Resolve actual running targets, avoid duplicates/previously stopped apps."""
    running_apps = {resolve_app_name(name, services) for name in running}
    critical_apps = {resolve_app_name(name, services) for name, tier in tiers.items()
                     if tier.get("criticality") == "critical"}
    active_docker: dict[str, dict[str, str] | None] = {}
    seen: set[tuple[str, str, str]] = set()
    selected = []
    for action in plan_arm(config, tiers, running=running, include_critical=include_critical):
        host, provider, target = action["host"], action["provider"], action["target"]
        if action["kind"] not in STOP_KINDS:
            selected.append(action)
            continue
        if provider == "midclt":
            actual = resolve_app_name(target, services)
            if actual not in running_apps or (actual in critical_apps and not include_critical):
                continue
        elif provider in {"docker", "docod"}:
            actual = target
            if host not in active_docker:
                try:
                    output = _capture(host, ["docker", "ps", "-a", "--format",
                                             "{{.Names}}\t{{.State}}"])
                    states: dict[str, str] = {}
                    for line in output.splitlines():
                        name, status = line.split("\t", 1)
                        states[name] = status
                    active_docker[host] = states
                except (OSError, ValueError, subprocess.SubprocessError):
                    active_docker[host] = None
            inventory = active_docker[host]
            if inventory is None or (actual not in inventory and provider == "docod"):
                selected.append(dict(action, kind="unresolved", detail="container not confirmed"))
                continue
            if inventory.get(actual) not in {"running", "paused", "restarting"}:
                continue
        else:
            raise ValueError(f"unknown stop provider {provider!r}")
        key = (host, "container" if provider in {"docker", "docod"} else provider, actual)
        if key in seen:
            continue
        seen.add(key)
        selected.append(dict(action, runtime_target=actual, detail="" if
                             action["kind"] == "freeze" else action["detail"]))
        if action["kind"] == "freeze" and action["detail"] == "lock-cli":
            selected.append(_action("3-vault", "lock-cli", "bw", "cli", "workstation"))
    return selected


def _state_path(config: dict) -> Path:
    return Path(config["unlock"]["state_file"]).expanduser()


def _write_state(config: dict, state: dict) -> None:
    """Atomic replacement: private file, fsync before reporting a completed action."""
    sf = _state_path(config)
    sf.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=sf.parent,
                                     prefix=".armed-", delete=False) as handle:
        tmp = Path(handle.name)
        try:
            json.dump(state, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(tmp, sf)
        finally:
            tmp.unlink(missing_ok=True)
    fd = os.open(sf.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _verify_action(action: dict, services: list[dict], config: dict) -> None:
    """Confirm observed action state, not just exit status; no secret output."""
    kind, provider, host = action["kind"], action["provider"], action["host"]
    desired_running = kind in START_KINDS
    if kind in STOP_KINDS | START_KINDS:
        target = action.get("runtime_target") or resolve_app_name(action["target"], services)
        if provider == "midclt":
            rows = json.loads(_capture(host, ["midclt", "call", "app.query",
                                               json.dumps([["name", "=", target]]),
                                               '{"select":["name","state"]}']))
            expected = "RUNNING" if desired_running else "STOPPED"
            if len(rows) != 1 or rows[0].get("state") != expected:
                raise ValueError("app postcondition not confirmed")
        elif provider in {"docker", "docod"}:
            actual = _capture(host, ["docker", "inspect", "--format", "{{.State.Status}}", target]).strip()
            if actual not in ({"running"} if desired_running else {"exited", "created"}):
                raise ValueError("container postcondition not confirmed")
    elif provider == "nft":
        tables = _capture(host, ["nft", "list", "tables"]).splitlines()
        table = f"table inet {config['firewall']['table']}"
        if (table in tables) != (kind == "nft-apply"):
            raise ValueError("firewall postcondition not confirmed")


def _stamp(action: dict, result: str) -> dict:
    return {"utc": datetime.now(timezone.utc).isoformat(), "action": action, "result": result}


def _apply_journaled(config, services, state, actions, *, disarm=False) -> int:
    """Persist intent before dispatch; distinguish confirmed results from uncertainty."""
    failures = False
    for action in actions:
        state["pending"] = action
        _write_state(config, state)
        try:
            if action["kind"] == "unresolved":
                raise ValueError("target not confirmed")
            _execute([action], config, services, apply=True)
            _verify_action(action, services, config)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            state["uncertain"].append(action)
            state.setdefault("history", []).append(_stamp(action, "PARTIAL"))
            state["pending"] = None
            _write_state(config, state)
            print(f"PARTIAL: {action['kind']} {action['target']}: {type(exc).__name__}",
                  file=sys.stderr)
            failures = True
            if disarm:
                break  # do not reopen later services after a failed recovery step
            continue  # other containment steps are still useful
        kind = action["kind"]
        if kind in STOP_KINDS:
            state["stopped"].append(action)
        elif kind in START_KINDS:
            state["stopped"] = [item for item in state["stopped"]
                                if not all(item.get(k) == action.get(k) for k in
                                           ("target", "host", "provider"))]
        elif kind == "nft-apply":
            state["firewall_applied"] = True
        elif kind == "nft-delete":
            state["firewall_applied"] = False
        state.setdefault("history", []).append(_stamp(action, "observed" if
                                                      kind != "lock-cli" else "command-ok"))
        state["pending"] = None
        _write_state(config, state)
    return 2 if failures else 0


def cmd_arm(config, tiers, services, args) -> int:
    if not args.apply:
        return cmd_check(config, tiers, args)
    if args.acknowledge != ARM_ACK:
        print(f"refused: arm --apply requires --acknowledge {ARM_ACK}", file=sys.stderr)
        return 2
    if _state_path(config).exists():
        print("refused: existing arm journal; review and recover it first", file=sys.stderr)
        return 2
    host = (config.get("firewall") or {}).get("host", "truenas")
    try:
        running = live_running_catalog_ids(services, host=host)
        actions = _active_actions(config, tiers, services, running, args.include_critical)
        if config.get("firewall"):
            # Never take ownership of an orphaned table without its journal.
            tables = _capture(host, ["nft", "list", "tables"]).splitlines()
            if f"table inet {config['firewall']['table']}" in tables:
                raise ValueError("firewall table already present")
    except (OSError, ValueError, subprocess.SubprocessError):
        print("refused: live inventory could not be established; use independent containment",
              file=sys.stderr)
        return 2
    state = {"version": 2, "stopped": [], "firewall_applied": False,
             "pending": None, "uncertain": [], "history": []}
    _write_state(config, state)
    _print_plan("ARM (executing)", actions)
    return _apply_journaled(config, services, state, actions)


def cmd_disarm(config, tiers, services, args) -> int:
    unlock = config.get("unlock") or {}
    if not args.apply:
        print("disarm is a no-op without --apply; inspect the local journal first")
        return 0
    if not check_unlock(unlock):
        return 2
    state_file = _state_path(config)
    try:
        armed = json.loads(state_file.read_text(encoding="utf-8"))
        if (not isinstance(armed, dict) or armed.get("version") != 2
                or not isinstance(armed.get("stopped"), list)
                or not isinstance(armed.get("uncertain"), list)
                or not isinstance(armed.get("firewall_applied"), bool)):
            raise ValueError("legacy or invalid journal")
    except (OSError, ValueError):
        print("refused: no valid v2 arm journal; manually reconcile historical state",
              file=sys.stderr)
        return 2
    uncertain = list(armed.get("uncertain", []))
    if armed.get("pending"):
        uncertain.append(armed["pending"])
    if uncertain:
        if args.acknowledge != RECONCILE_ACK:
            print("refused: uncertain actions; inspect journal and independently reconcile "
                  f"before using --acknowledge {RECONCILE_ACK}", file=sys.stderr)
            return 2
        armed.setdefault("reviewed_uncertain", []).extend(uncertain)
        armed["pending"], armed["uncertain"] = None, []
        _write_state(config, armed)
    actions = plan_disarm(config, tiers, armed, include_critical=args.include_critical)
    _print_plan("DISARM (YubiKey accepted)", actions)
    hosts = {a["host"] for a in actions if a["kind"] in START_KINDS} - LOCAL_HOSTS
    try:
        for host in sorted(hosts):
            _run(host, [*GUARD, "true"], apply=True)
    except (OSError, subprocess.SubprocessError):
        print("refused: operational profile guard; nothing changed", file=sys.stderr)
        return 2
    result = _apply_journaled(config, services, armed, actions, disarm=True)
    if result == 0:
        state_file.rename(state_file.with_name(f"{state_file.name}.completed-{_secrets.token_hex(8)}"))
    return result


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
    if args.command in {"arm", "disarm"}:
        command = cmd_arm if args.command == "arm" else cmd_disarm
        if not args.apply or (args.command == "arm" and args.acknowledge != ARM_ACK):
            return command(config, tiers, services, args)
        sf = _state_path(config)
        sf.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        fd = os.open(str(sf) + ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("refused: another kill switch operation is running", file=sys.stderr)
                return 2
            return command(config, tiers, services, args)
    if args.command == "enroll":
        return cmd_enroll(config, args)
    if args.command == "unlock-test":
        return cmd_unlock_test(config)
    return cmd_check(config, tiers, args)


if __name__ == "__main__":
    raise SystemExit(main())
