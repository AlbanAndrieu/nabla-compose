# Runbook — the workstation as a Talos worker node

Status: **DEPLOYED** (2026-12-07 21:21): `taloswkws` Ready on 172.17.0.53, seed removed, OpenHands worker `agent-server-taloswkws` running. Goal: give the single-node `nabla-talos`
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
  locally-administered MAC (`02:…`), a DHCP reservation on the R7000 (it serves
  172.17.0.0/24 with a .2-.254 pool; the Freebox LAN is 192.168.1.0/24).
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
  `enabled=false` by default; `autostart=true` since 07/12 (regular worker: Loki
  and Alloy land on it, so a workstation reboot must bring it back).
- `config/talos/nodes/taloswkws.yaml`: `172.17.0.53/24` static, hostname,
  label + taint `node-role.nabla/test=true:NoSchedule`. Contract in
  `tests/test_talos_node_network_contract.py`.
- The workstation has no LAN bridge (`eno1` holds `172.17.0.57` directly);
  `br0` is a host network change owned by `ansible-workstation`. Since 07/12 the
  module also takes a macvtap attachment, which needs no host change (see the
  join procedure). The libvirt NAT networks are deliberately not used.
- 07/12: nocloud base image + copy-on-write system disk + uploaded `cidata`
  volume replace the installer ISO; `tofu validate` passes without a backend.

## Join procedure (nocloud + macvtap, CODED 07/12/2026, not applied)

The installer-ISO path needed a LAN bridge and a maintenance-mode boot on DHCP
(the 14/11 lease risk), then an `apply-config --insecure` from the workstation.
It is replaced by the nocloud image: the node reads its machine config from a
local `cidata` volume at first boot and comes up on `172.17.0.53` directly.

- **Network**: `WORKSTATION_LAN_MACVTAP=eno1` attaches the VM by macvtap (bridge
  mode), with no host network change. Known limit: the workstation itself cannot
  reach the VM (macvtap isolates host and guest). talosctl goes through cp01
  (`talosctl -e 172.17.0.50 -n 172.17.0.53`). Pods on this node cannot reach
  services on the workstation host (host Ollama). A `br0` owned by
  ansible-workstation remains the target and lifts both limits
  (`WORKSTATION_LAN_BRIDGE=br0`, macvtap unset).
- **Version**: the cluster runs Talos v1.13.9 (`worker.yaml` installer and kubelet
  v1.36.3), not `config/talos/VERSION` (v1.14.4, the upgrade target). Use the
  nocloud image of the cluster version and the existing schematic `ce4c9805…`
  (qemu-guest-agent only, same as the TrueNAS ISO).

1. Image: `https://factory.talos.dev/image/<schematic>/v1.13.9/nocloud-amd64.raw.xz`,
   checksum noted, decompressed to a workstation path (`WORKSTATION_TALOS_IMAGE_PATH`).
2. Seed: `scripts/talos/build-workstation-worker-seed.sh` patches
   `.talos/generated/worker.yaml` with `config/talos/nodes/taloswkws.yaml` into a
   private `cidata` ISO (0600, `~/.config/nabla/talos/seed/`), label checked by
   the contract test. Its path goes in `WORKSTATION_TALOS_SEED_ISO_PATH`.
3. VM: from `infrastructure/workstation/`, with the Garage state credentials
   (`bw-session run`), `WORKSTATION_TALOS_ENABLED=true` `terragrunt plan`, then
   `apply`. The seed is uploaded to the libvirt pool; its content never enters
   the OpenTofu state (no `libvirt_cloudinit_disk`).
4. Join: `kubectl get nodes` shows `taloswkws` Ready, with label and taint
   `node-role.nabla/test`. Then delete the seed volume and file (Talos keeps the
   config in STATE).
5. OpenHands worker: add an `agent-server-taloswkws` Deployment to
   `kubernetes/openhands/agent-servers.yaml` (toleration of the test taint,
   `kubernetes.io/hostname: taloswkws`), then `install-openhands.sh apply`.

**Applied 07/12/2026** (logs in `~/w/nabla-ops/taloswkws-*`). Lessons, now in the module:
- dmacvicar/libvirt 0.8 `type='volume'` disks stay out of the VM AppArmor profile
  (backing chain and seed denied): disks are attached by `file` (volume path).
- A `file` disk is always declared raw: `qcow2-driver.xsl` sets the qcow2 driver
  on the system disk, else UEFI finds no boot device.
- An `.iso` file becomes an IDE CD-ROM that Talos did not read (maintenance mode
  on a LAN DHCP lease, 172.17.0.26): the seed is a raw virtio `.img` disk.
- The provider "updates" a domain in place without changing its disks: add
  `-replace='libvirt_domain.talos_worker["taloswkws"]'` when disks change.
- Kubernetes 1.36 forbids a node to modify its own taints, so Talos'
  NodeApplyController failed and applied neither the label nor the taint:
  set them once as admin, `kubectl taint node taloswkws node-role.nabla/test=true:NoSchedule`
  and `kubectl label node taloswkws node-role.nabla/test=true`.
- Seed removal: apply with `WORKSTATION_TALOS_SEED_ISO_PATH=` and the domain
  `-replace`; Talos boots from STATE.
- DHCP reservations: the R7000 pool covers .2-.254, so another client can be leased a
  node address. Reserve each node by hand (R7000 web UI, no API: ADVANCED > Setup >
  LAN Setup > Address Reservation), then `bw-session run just talos-dhcp-reservations-check`
  (exit 0 when `.50`-`.53` are reserved for their MAC; 2 until the Vaultwarden item
  `nabla/prod/r7000` holds the admin password). NOT_RUN on 07/12 (owner).

**07/12/2026, regular worker (owner):** the test label and taint are gone from
`config/talos/nodes/taloswkws.yaml` and from the node (`talosctl patch mc`, then
`kubectl taint node taloswkws node-role.nabla/test-` and
`kubectl label node taloswkws node-role.nabla/test-`), so node agents such as
Kubara's Alloy collect its logs. The OpenHands toleration is now a no-op.

## Catalogue

Represented as the Backstage Resource `talos-worker-ws` in
`catalog/catalog-info.yaml` (`x-nabla.topology`, `x-nabla.relations`:
`partOf kubernetes`, `hostedBy workstation`). Keep the
`albandrieu.com/operational-state` label `active` only while the node is
`Ready` and observed.

## Security / safety

- LAN-only; no WAN exposure, no public ingress to pods scheduled here.
- Test workloads only (taint/label); do not run Keycloak/Vault here without an
  explicit decision — identity/secret services stay on the control plane.
- Reversible: delete the VM + `kubectl delete node talos-worker-ws`; the cluster
  returns to single-node.

## R7000 — extension du contrôle aux réservations LAN (11/12)

Le contrôle reste en lecture seule. Les quatre Talos proviennent de l'IaC ;
les autres équipements sont attendus depuis un fichier TSV propriétaire
`~/.config/nabla/r7000-reservations.tsv` (0600, hors dépôt public). En-tête
`name`, `ip`, `mac`, séparés par des tabulations. Ne pas dupliquer les VM
Talos dans ce fichier. Le propriétaire a déclaré 23 autres lignes, soit 27 lignes au total
(26 IP distinctes). Les deux lignes partageant l'IP TrueNAS sont CONFLICT
jusqu'à revue des MAC ; les autres restent contrôlables. Ce relevé ne
prouve pas l'état de fonctionnement ni la présence dans le catalogue actif. Aucun retrait automatique.

```bash
bw-session run just talos-dhcp-reservations-check
# Périmètre historique, explicitement limité aux quatre VM :
bw-session run just talos-dhcp-reservations-check-nodes
```

Un inventaire privé absent ou invalide donne UNVERIFIED (2), jamais un
succès limité silencieusement aux VM. Les conflits IP sont affichés
CONFLICT et donnent 1 ; doublons de MAC ou de nom restent invalides.
Voir [rapprochement NetBox/Scanopy/ntopng](iot-network-inventory.md). Les résultats IP/MAC sont
privés ; ne pas publier les sorties réelles dans les logs GitHub.
La réception sur le R7000 reste à faire depuis le LAN.
