# Homelab kill switch (2026-11-29)

For a compromised identity, first use the [four-phase incident response](incident-response-kill-switch.md).

A YubiKey-gated panic control for the homelab. It cuts public ingress, stops AI
and bots, freezes Vaultwarden, cuts TrueNAS host egress (keeping the intended LAN + SSH management path), and shuts services down by BIA tier. **Disarm is the only
step gated by your YubiKey.**

- Config: [`config/truenas/kill-switch.yml`](../../config/truenas/kill-switch.yml)
- Script: [`scripts/truenas/kill-switch.py`](../../scripts/truenas/kill-switch.py)
- Tests: [`tests/test_kill_switch.py`](../../tests/test_kill_switch.py)

Owner decisions (2026-11-29): **egress firewall keeping SSH 9922** (no console-only
lockout) · **YubiKey FIDO2 signature (ssh-sk, PIN + touch), public keys only** ·
triggers **workstation command + Home Assistant button**.

The first design used HMAC-SHA1 challenge-response on OTP slot 2. It was dropped the
same day: that slot belongs to the KeePassXC vault, the enrolment overwrote it and the
vault stopped opening (restored from the offline backup), and the verifier had to keep
a plaintext secret. Details in
[nabla-yubikey#6](https://github.com/AlbanAndrieu/nabla-yubikey/pull/6).

## The lockout rule (read first)

The primary target is TrueNAS; some AI services run on the workstation. Your YubiKey is the SSH credential for TrueNAS. The
firewall mode is therefore `egress-deny-keep-mgmt`: it drops all TrueNAS traffic
**except** the LAN `172.17.0.0/24` (including SSH `tcp/9922`) and loopback, so the intended management path remains SSH from
the workstation (`172.17.0.57`) to disarm. Never switch to full isolation without a
working console/IPMI path — and stopping the `truenas` critical tier means a
**physical power-on** to recover.

## What it does, in order

ARM: `cloudflared` (tunnel) → AI/bots (LiteLLM ×2, Open WebUI, Ollama, LocalAI,
Langflow, OpenRAG, SearXNG, n8n, open-terminal, paperless-ai, the MCP servers,
OpenClaw) → freeze Vaultwarden → nftables egress cut → stop remaining apps
**low→medium→high** (critical tier excluded unless `--include-critical`).

DISARM (after a valid YubiKey touch): delete the firewall table → restart what was
stopped **critical-first (public ingress last)** → you unlock Vaultwarden by hand (master password is
never automated).

DISARM first asks TrueNAS for the operational profile guard, then takes it for each
TrueNAS restart. While a managed profile is active, or if the check itself fails, it
refuses before the first change and the kill switch stays armed: SSH 9922 still works.
Lift the profile first (`truenas-operational-profiles.md`). ARM never waits for the guard.

## Daily use

```bash
# Review exactly what would happen (read-only, safe for anyone/agents):
python3 scripts/truenas/kill-switch.py check

# Arm (owner only, on the workstation over the YubiKey SSH session):
python3 scripts/truenas/kill-switch.py arm --apply --acknowledge I_ARM_THE_HOMELAB_KILL_SWITCH

# Disarm (PIN + touch when prompted):
python3 scripts/truenas/kill-switch.py disarm --apply

# Validate the YubiKey gate alone, executing nothing else:
python3 scripts/truenas/kill-switch.py unlock-test
```

Run these from the nabla-compose checkout with its virtualenv (direnv activates it,
otherwise call `.venv/bin/python`): the system `python3` has no PyYAML.

`check` executes nothing. `arm --apply --acknowledge …` and `disarm --apply` **do run
live host commands** (the dispatch has been wired since #472); only `check` and
`unlock-test` are side-effect free.

## Owner setup (à faire par toi — hardware/secret/host steps)

1. **Enrol both YubiKeys**: nothing is written to a key. The gate reuses the FIDO2
   ssh-sk keys already created with `-O resident -O verify-required`
   (`key_files` in the config); enrolling only records their **public** keys.
   ```bash
   python3 scripts/truenas/kill-switch.py enroll          # dry run: shows the target
   python3 scripts/truenas/kill-switch.py enroll --write  # writes allowed_signers
   ```
   Then test **each key alone** (plug one, run it, PIN + touch):
   ```bash
   python3 scripts/truenas/kill-switch.py unlock-test
   ```
   A handle whose key is not plugged is skipped (`agent refused operation` is the
   expected message), but the plugged key may blink once for it: touch only when the
   key asks for the PIN. `ssh-keygen` signs through the ssh-agent when one is running,
   so the PIN prompt can be the agent's dialog (see the SSH FIDO2 runbook pitfalls);
   `env -u SSH_AUTH_SOCK python3 …` forces a terminal prompt instead (untested).
   A software key is refused at enrolment. Two keys = a lost key never bricks recovery.

   Tested on 2026-11-29 with each real key alone: signature accepted, and PIN + touch
   were requested (owner-observed). `arm`/`disarm --apply` have not been run.
2. **Review the wired dispatch** per host after reading `check`: `midclt
   app.stop/app.start` for TrueNAS apps, `docker` for the Doco-CD stacks
   (cloudflared, vaultwarden) and the GPU apps on the workstation, and
   `nft -f`/`nft delete table inet nabla_killswitch` for the firewall.
3. **Home Assistant button** → deferred until the controlled exercise is received; no unattended arm.
   The approved workstation command requires an explicit acknowledgement.
4. **Later — first live `arm --apply` then `disarm --apply`** (owner, **not done
   yet**, planned for later). `check` and `unlock-test` with each key are done
   (2026-11-29). There is no per-app mode: `arm --apply` runs the whole plan (ingress,
   AI/bots, Vaultwarden freeze, egress cut, then the non-critical tiers), so pick a
   window where that downtime is acceptable and re-read the lockout rule first. Until a
   dated, independent runtime run passes, the switch is `CODED` and `TESTED` (offline),
   not `DEPLOYED` or `ACCEPTED`.

## Journal and coverage limits (2027-01-01)

The local private v2 journal is reserved before mutation, persisted per action
and archived after successful recovery. A partial failure is nonzero and
requires independent reconciliation before disarm. The host input/output
rules do not accept established WAN traffic; they do not isolate forwarded
Docker/VM traffic, other hosts or lateral LAN activity. Verify all paths
independently. The switch is CODED/TESTED offline; live reception NOT_RUN.

## Safety invariants

- Vaultwarden and `/mnt/cpool/secrets/runtime/` are **frozen, never destroyed**.
- Critical tier (postgresql, traefik, truenas) only stops with `--include-critical`.
- The nftables table is namespaced (`nabla_killswitch`) and removed on disarm, so it
  never edits TrueNAS' own managed ruleset — a boot-environment rollback also clears
  it.
- The unlock gate stores no secret: the verifier holds public keys only and each
  disarm signs a fresh random challenge, so nothing can be replayed or copied.
- OTP slot 2 is not touched by this tool; it stays with KeePassXC.
