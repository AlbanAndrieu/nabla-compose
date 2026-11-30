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

## No GPU in the node (checked 30/11/2026)

The workstation has a single GPU, an RTX 2060 6 GiB (`01:00.0`), which drives
the desktop and serves `ollama-gpu` (4.8 GiB in use). VFIO passthrough would
take the display away, and consumer Turing cards have no vGPU/SR-IOV. The
worker VM is therefore CPU/RAM only. For GPU from the cluster, call the host
Ollama endpoint (`gpu-openai-compatible-inference`) through a selector-less
Service, or add a second, dedicated GPU first.

## Prepared IaC (CODED 30/11/2026, not applied)

- `terraform/workstation/` (provider `dmacvicar/libvirt` 0.8.x) +
  `infrastructure/workstation/terragrunt.hcl`: one VM `taloswkws`, 8 GiB fixed
  (no balloon: on 30/11 TrueNAS ballooned taloscp01 to its 2 GiB floor and
  starved kube-apiserver), 4 vCPU, 32 GiB qcow2, UEFI, MAC `02:00:00:00:20:03`,
  `enabled=false` and `autostart=false` by default.
- `config/talos/nodes/taloswkws.yaml`: `172.17.0.53/24` static, hostname,
  label + taint `node-role.nabla/test=true:NoSchedule`. Contract in
  `tests/test_talos_node_network_contract.py`.
- **Prerequisite, not done**: the workstation has no LAN bridge (`eno1` holds
  `172.17.0.57` directly). Creating `br0` on `eno1` is a host network change
  owned by `ansible-workstation`. The libvirt NAT networks are deliberately
  not used.
- Plan from the workstation (`WORKSTATION_TALOS_ENABLED=true`,
  `WORKSTATION_TALOS_ISO_PATH=<iso>`); locally checked with `tofu validate` and a
  backend-less plan (2 to add) on 30/11.

## Join procedure (outline)

1. **Image**: build the Talos worker image from `config/talos/image-factory.yaml`
   (same schematic as the TrueNAS VMs); pin `config/talos/VERSION` (v1.14.4) and
   `config/talos/KUBERNETES_VERSION`.
2. **VM**: `terragrunt plan` then `apply` in `infrastructure/workstation/`
   (NOT `terraform/truenas/` — different host/provider), once `br0` exists.
3. **Machine config**: patch the existing `.talos/generated/worker.yaml` (same
   cluster CA/token as cp01) with `config/talos/nodes/taloswkws.yaml`, e.g.
   `talosctl machineconfig patch worker.yaml --patch @config/talos/nodes/taloswkws.yaml -o <private path>`,
   so it never DHCPs an outside lease. Keep the result out of Git.
4. **Apply**: the VM boots in maintenance mode on a DHCP address; find it in the
   console, then `talosctl apply-config --insecure -n <maintenance-ip> --file <patched worker.yaml>`.
   It reboots on `172.17.0.53`; `kubectl get nodes` shows `taloswkws` `Ready`.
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
