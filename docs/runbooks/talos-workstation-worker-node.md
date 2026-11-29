# Runbook — add the workstation as a Talos worker node (planned)

Status: **planned** (2026-11-29). Goal: give the single-node `nabla-talos`
cluster more schedulable RAM/CPU for **test** workloads, isolated from the GPU
inference stack, by joining the GPU workstation (`172.17.0.57`) as an extra
Talos **worker**.

This is a design/preparation note, not an executed change. It is LAN-only by
construction: it must never reach the WAN (see the 14/11 control-plane WAN-lease
incident, `docs/incidents/2026-11-14-talos-control-plane-public-wan-lease.md`).

## Why a worker VM, not the host itself

Talos is an immutable appliance OS; the workstation already runs a general Linux
desktop + Docker (`litellm-albandrieu`, `ollama-gpu`). We do **not** reimage the
workstation. Instead we run a **Talos worker VM** on the workstation
(libvirt/KVM) that joins `nabla-talos`. This keeps the desktop/GPU stack intact
and bounds the memory the cluster can take.

Rejected alternatives:

- Convert the workstation to a Talos bare-metal node — loses the desktop/GPU host.
- Talos-in-Docker worker — non-standard for joining a bare-metal cluster; fragile.

## Sizing (RAM is the point)

- Give the worker VM a generous but bounded allocation, e.g. `memory_mib` 8192,
  `min_memory_mib` 4096 (virtio-balloon floor), `cores` 4. Tune to what the
  workstation can spare without starving the GPU stack.
- Mirror the TrueNAS Talos VM contract (`terraform/truenas/variables.tofu`):
  static address, `dhcp: false`, gateway `172.17.0.1`, deterministic
  locally-administered MAC (`02:…`), a DHCP reservation on the Freebox.
- Label/taint the node so only test workloads land on it, e.g.
  `node-role.nabla/test=true:NoSchedule` + a matching toleration, keeping
  cert-manager/ESO/Vault/Keycloak on cp01 unless explicitly scheduled here.

## Join procedure (outline)

1. **Image**: build the Talos worker image from `config/talos/image-factory.yaml`
   (same schematic as the TrueNAS VMs); pin `config/talos/VERSION` (v1.14.4) and
   `config/talos/KUBERNETES_VERSION`.
2. **VM**: create the libvirt VM on the workstation (its own tofu module under
   `terraform/workstation/`, NOT `terraform/truenas/` — different host/provider),
   NIC on the LAN bridge, boot the Talos ISO.
3. **Machine config**: generate a worker machineconfig that joins `nabla-talos`
   (same cluster CA/token as cp01), with the static-network patch
   (`config/talos/nodes/`-style) applied so it never DHCPs an outside lease.
4. **Apply**: `talosctl apply-config --insecure -n <ws-ip> --file <worker.yaml>`,
   then the node registers; `kubectl get nodes` shows it `Ready`.
5. **Guard**: confirm it only has a LAN address (no WAN), label/taint it for
   tests, and verify the workstation host keeps enough RAM for the GPU stack.

## Catalogue

Represented as the planned node `talos-worker-ws` in
`catalog/service-topology.static.json` (`status: planned`, `partOf kubernetes`).
Flip to `active` only once the node is `Ready` and observed.

## Security / safety

- LAN-only; no WAN exposure, no public ingress to pods scheduled here.
- Test workloads only (taint/label); do not run Keycloak/Vault here without an
  explicit decision — identity/secret services stay on the control plane.
- Reversible: delete the VM + `kubectl delete node talos-worker-ws`; the cluster
  returns to single-node.
