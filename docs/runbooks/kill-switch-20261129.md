# Homelab kill switch (2026-11-29)

A YubiKey-gated panic control for the homelab. It cuts public ingress, stops AI
and bots, freezes Vaultwarden, cuts TrueNAS egress (keeping the LAN + SSH so you
are never locked out), and shuts services down by BIA tier. **Disarm is the only
step gated by your YubiKey.**

- Config: [`config/truenas/kill-switch.yml`](../../config/truenas/kill-switch.yml)
- Script: [`scripts/truenas/kill-switch.py`](../../scripts/truenas/kill-switch.py)
- Tests: [`tests/test_kill_switch.py`](../../tests/test_kill_switch.py)

Owner decisions (2026-11-29): **egress firewall keeping SSH 9922** (no console-only
lockout) · **YubiKey HMAC-SHA1 challenge-response, slot 2** · triggers **workstation
command + Home Assistant button**.

## The lockout rule (read first)

Everything runs on TrueNAS and your YubiKey is the SSH credential to reach it. The
firewall mode is therefore `egress-deny-keep-mgmt`: it drops all TrueNAS traffic
**except** the LAN `172.17.0.0/24` and `tcp/9922`, so you can always SSH in from
the workstation (`172.17.0.57`) to disarm. Never switch to full isolation without a
working console/IPMI path — and stopping the `truenas` critical tier means a
**physical power-on** to recover.

## What it does, in order

ARM: `cloudflared` (tunnel) → AI/bots (LiteLLM ×2, Open WebUI, Ollama, LocalAI,
Langflow, OpenRAG, SearXNG, n8n, open-terminal, paperless-ai, the MCP servers,
OpenClaw) → freeze Vaultwarden → nftables egress cut → stop remaining apps
**low→medium→high** (critical tier excluded unless `--include-critical`).

DISARM (after a valid YubiKey touch): delete the firewall table → restart what was
stopped **critical-first** → you unlock Vaultwarden by hand (master password is
never automated).

## Daily use

```bash
# Review exactly what would happen (read-only, safe for anyone/agents):
python3 scripts/truenas/kill-switch.py check

# Arm (owner only, on the workstation over the YubiKey SSH session):
python3 scripts/truenas/kill-switch.py arm --apply

# Disarm (touch the YubiKey when prompted):
python3 scripts/truenas/kill-switch.py disarm --apply
```

`check` executes nothing. `arm --apply` is deliberately not wired to live host I/O
in this commit (`_execute` raises) so the switch lands reviewable and **not armed**;
wire it per "Owner setup" after reading `check`.

## Owner setup (à faire par toi — hardware/secret/host steps)

1. **Enrol both YubiKeys**, slot 2, HMAC-SHA1, with the helper (dry run first):
   ```bash
   scripts/truenas/enroll-killswitch-yubikey.sh            # dry run: shows slot + path
   scripts/truenas/enroll-killswitch-yubikey.sh --program  # enrol both keys (touch each)
   ```
   It generates a secret per key, programs slot 2 (touch required), **verifies the
   round trip against the same HMAC the disarm checks**, and appends each secret to
   the workstation-local `~/.config/nabla/kill-switch/unlock.hmac` (`chmod 600`, one
   line per key). The secret is never printed and **never committed**. Two keys = a
   lost key never bricks recovery. The disarm process reads this file on the
   workstation, where the YubiKey lives — not on TrueNAS.
2. **Wire `_execute`** per host after reviewing `check`: `midclt app.stop/app.start`
   for TrueNAS apps, `docker compose` for the Doco-CD stacks (cloudflared,
   vaultwarden), `ssh workstation docker stop` for the GPU apps, and
   `nft -f`/`nft delete table inet nabla_killswitch` for the firewall.
3. **Home Assistant button** → webhook/shell command running `arm --apply` on the
   workstation (panic without a terminal).
4. **First live test**: run `check`, then arm/disarm **one low-criticality app** to
   validate the YubiKey round-trip before trusting the full sweep.

## Safety invariants

- Vaultwarden and `/mnt/cpool/secrets/runtime/` are **frozen, never destroyed**.
- Critical tier (postgresql, traefik, truenas) only stops with `--include-critical`.
- The nftables table is namespaced (`nabla_killswitch`) and removed on disarm, so it
  never edits TrueNAS' own managed ruleset — a boot-environment rollback also clears
  it.
- The unlock secret is never printed; the compare is constant-time.
