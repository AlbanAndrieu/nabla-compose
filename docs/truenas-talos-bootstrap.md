# TrueNAS → Talos → Kubernetes bootstrap

This runbook documents the small set of TrueNAS operations that should remain manual before OpenTofu/Terragrunt takes over.

Current lab baseline:

- TrueNAS SCALE: `26.0.0-BETA.2` (intentional rollback/hold; do not upgrade independently of the pinned API client);
- OpenTofu/Terragrunt: existing `nabla-compose` stack;
- TrueNAS provider: `PjSalty/truenas ~> 2.4`;
- local AI inspection: read-only `@profanter-dev/truenas-mcp@1.0.6`, using the TrueNAS 25.10+/26 `/api/current` JSON-RPC endpoint;
- transitional secret source: existing Vaultwarden deployment, consumed by Doco-CD through the Bitwarden Vault Management API sidecar;
- future Kubernetes secret manager: Vault or OpenBao, to be evaluated only after the first cluster exists.

The initial goal is deliberately limited:

1. prepare TrueNAS networking and storage;
2. create dedicated TrueNAS service accounts and credentials when the manual bootstrap is ready;
3. validate the `PjSalty/truenas` provider with Terragrunt;
4. create three minimal Talos VMs;
5. bootstrap Talos/Kubernetes only after the TrueNAS resources are proven stable.

The existing Docker Compose stack remains the bootstrap/control environment during this phase.

## 1. TrueNAS 26 compatibility

TrueNAS 26 removes the legacy REST API and uses the JSON-RPC 2.0 WebSocket API. The `PjSalty/truenas` v1.x provider line must therefore not be used on this host.

The repository targets the current v2 line:

```hcl
truenas = {
  source  = "PjSalty/truenas"
  version = "~> 2.4"
}
```

TrueNAS 26 is still a beta target for the provider. Treat every first `plan`/`apply` as an integration test and keep provider safety rails enabled.

The provider is configured with both the service-account username and API key. This uses the modern authentication path and avoids relying on `auth.login_with_api_key`, which is deprecated since TrueNAS 26 (renamed 27) and planned for removal in TrueNAS 28.


### Direct TrueNAS TLS state — 2026-09-04

TrueNAS now presents a certificate valid for `truenas.albandrieu.com` on the direct LAN HTTPS/API listener. The direct backend path was validated without `-k`:

```sh
curl --resolve truenas.albandrieu.com:7000:172.17.0.24 \
  https://truenas.albandrieu.com:7000/ -I
# HTTP/2 302
# location: https://truenas.albandrieu.com:7000/ui/
```

Keep:

```dotenv
TRUENAS_URL=https://truenas.albandrieu.com:7000
TRUENAS_INSECURE_SKIP_VERIFY=false
```

The public path can present the pfSense/HAProxy frontend certificate independently from the certificate presented by TrueNAS on the re-encrypted backend hop. The remaining hardening task is tracked in [`roadmap.md`](./roadmap.md) and the [pfSense ingress exposure policy](pfsense/runbooks/pfsense-ingress-exposure-policy.md): HAProxy must verify the TrueNAS backend certificate and SNI so the steady-state chain becomes `Client --verified TLS--> HAProxy --verified TLS--> TrueNAS`.

## 2. Manual TrueNAS bootstrap boundary

Keep these operations manual for the first cluster:

- TrueNAS management network and bridge;
- the parent ZFS datasets used by Talos/Kubernetes;
- initial service accounts, privileges and API keys;
- the initial Talos ISO placement;
- recovery access to the TrueNAS console.

Everything after that should be reproducible through Terragrunt/OpenTofu and, later, GitOps.

## 3. Create the VM bridge

> Network changes can disconnect the TrueNAS host. Perform this step with physical/IPMI/console access available and during a maintenance window.

For a host with one physical NIC, follow the TrueNAS bridge procedure:

1. Stop applications, VMs and containers using the interface.
2. Go to **Network → Interfaces**.
3. Record the current host IP, mask, default gateway and physical interface name.
4. Remove the IP alias from the physical interface.
5. Create a bridge, normally `br0`.
6. Add the physical interface as a bridge member.
7. Assign the previous TrueNAS management IP to `br0`.
8. Test and save the network configuration.
9. Verify from another machine that TrueNAS is reachable before continuing.

The Terragrunt configuration defaults to `br0`, but this can be overridden:

```bash
export TRUENAS_VM_BRIDGE=br0
```

Talos VM NICs are attached to this bridge with VirtIO.


### Implemented bridge state — 2026-09-04

The first Talos bridge has now been created and tested on the TrueNAS host:

```text
LAN 172.17.0.0/24
        |
     enp10s0
   physical uplink
        |
        v
       br0
  172.17.0.24/24
        |
        +-- TrueNAS host
        +-- future taloscp01 VirtIO NIC
        +-- future taloswk01 VirtIO NIC
        +-- future taloswk02 VirtIO NIC
```

Observed configuration:

- physical uplink: `enp10s0`, MAC `04:7c:16:d5:61:5e`;
- `enp10s0` is a bridge member and carries no IPv4 address;
- bridge: `br0`;
- TrueNAS management address: static `172.17.0.24/24` on `br0`;
- default gateway: `172.17.0.1` through `br0`;
- MTU: `1500`;
- bridge learning: enabled;
- pfSense dynamic DHCP pool: `172.17.0.100-172.17.0.200`, so `172.17.0.24` is outside the dynamic range;
- pfSense retains the static mapping `04:7c:16:d5:61:5e -> 172.17.0.24`.

The TrueNAS **Test Changes** rollback mechanism was used before committing the bridge. During the test window, ICMP and direct HTTPS remained healthy. After saving, the observed host state was:

```sh
ip -br addr show br0
# br0 UP 172.17.0.24/24

ip -br addr show enp10s0
# enp10s0 UP

ip route show default
# default via 172.17.0.1 dev br0 proto static

bridge link show
# enp10s0 ... master br0 state forwarding
```

The reboot-persistence check completed successfully on 2026-09-05: `br0` retained `172.17.0.24/24`, `enp10s0` remained a forwarding bridge member without IPv4, the default route remained on `br0`, and direct HTTPS validation still returned HTTP 302 without disabling certificate verification.

One service-level regression was found and corrected after the reboot: SSH had **Bind Interfaces** pinned to `enp10s0`. Because the management IPv4 moved from `enp10s0` to `br0`, sshd no longer had an IPv4 address on its selected interface. SSH recovered after changing **Bind Interfaces** to `br0`. Audit other services with explicit interface or bind-IP restrictions (especially SMB and NFS) after bridge migration.

## 4. Create the parent ZFS datasets

Do not use the pool root directly for Kubernetes/NFS shares.

Choose an existing pool and create a small hierarchy such as:

```text
<POOL>/k8s
├── talos-vms    # zvol parent for Talos boot disks
├── nfs          # manually managed NFS datasets/shares
└── csi          # future democratic-csi parent
```

Recommended initial settings:

| Dataset | Preset | Purpose |
| --- | --- | --- |
| `k8s` | Generic | parent only |
| `k8s/talos-vms` | Generic | Talos VM zvols |
| `k8s/nfs` | Generic | explicit NFS-backed application data |
| `k8s/csi` | Generic | future democratic-csi provisioning root |

Keep compression enabled (`LZ4`/inherited) and keep `Sync=Standard` initially.

The OpenTofu test module creates only the VM zvols below the existing `k8s/talos-vms` parent. It does not create or alter the pool hierarchy during the first experiment.


### Post-bridge service binding audit — 2026-09-05

After the reboot, the management bridge remained stable and the principal TrueNAS listeners were audited:

| Service | Listener / published port | Binding after bridge migration | Observed state |
| --- | --- | --- | --- |
| SSH | TCP/9922 | `br0` / `172.17.0.24` plus localhost and link-local IPv6 | RUNNING |
| SMB/CIFS | TCP/445 | explicit `172.17.0.24` | RUNNING |
| NFSv4 | TCP/2049 | all host addresses | RUNNING |
| iSCSI target | TCP/3260 | portal `0.0.0.0` | RUNNING |
| TrueNAS GUI/API | TCP/7000 | all host addresses | RUNNING; direct TLS returns HTTP 302 |
| Traefik | TCP/80, TCP/443 | Docker-published on all host addresses | RUNNING |
| Garage S3 | TCP/3900 | Docker-published on all host addresses | RUNNING; unauthenticated root request returns HTTP 403 |
| Garage RPC | TCP/3901 | Docker-published on all host addresses | RUNNING |
| Garage Admin API | TCP/3903 | Docker-published on all host addresses | RUNNING; authenticated ListBuckets succeeds |
| Garage WebUI | TCP/3909 | Docker-published on all host addresses | healthy |
| Vaultwarden | TCP/30032 -> container TCP/80 | Docker-published on all host addresses | healthy |
| Pi-hole DNS | TCP/53 + UDP/53 | Docker-published on all host addresses | healthy |
| Pi-hole Web/API | TCP/20720 | Docker-published on all host addresses | healthy |
| Prometheus | TCP/9090 | Docker-published on all host addresses | running |
| Alertmanager | TCP/9093 | Docker bridge/published by Compose | **restart loop**: cannot read `/etc/alertmanager/config.yml` |
| Scrutiny | LAN TCP/31054 -> web TCP/8080 | `http://172.17.0.24:31054/`; public navigation is `https://scrutiny.albandrieu.com/` through Cloudflare Tunnel + Access | native app stopped after functional validation; split web/collector migration prepared in `apps/scrutiny/` |
| InfluxDB | host-loopback TCP/31055 -> TCP/8086 | Docker consumers use `http://influxdb:8086` on `intranet`; no LAN/Internet listener by default | standalone reusable target prepared in `apps/influxdb/`; migration not yet executed |
| OpenSearch primary | TCP/9200, TCP/9600 | Docker-published on all host addresses | healthy |
| OpenSearch security test node | host `127.0.0.1:9201` -> container TCP/9200 | loopback only | **unhealthy**: data path permission denied |
| Open WebUI | TCP/31028 -> 8080 | Docker-published on all host addresses | healthy after reboot |
| Docker socket proxy | TCP/2375 | currently published on all host addresses | running; security hardening required |

The TrueNAS services `cifs`, `iscsitarget`, `nfs`, `snmp`, and `ssh` were all observed in `RUNNING` state with automatic start enabled.

Known post-reboot application issues are not attributable to `br0` based on their current errors:

- Alertmanager is now backed by the tracked `apps/prometheus/alertmanager.yml`; Prometheus points at `172.17.0.24:9093`, and repository rule files are mounted/read from `/etc/prometheus/rules/*.rules.yml`. The current default receiver intentionally sends no external notification until a real receiver is configured;

- Alertmanager exits because `/etc/alertmanager/config.yml` is not readable by the container process (`permission denied`);
- `opensearch-security` cannot create `/usr/share/opensearch/data/nodes` because the bind-mounted dataset permissions/ACL do not permit the container user to write there;
- Scrutiny is running but its healthcheck is failing; inspect its health output and logs before changing its network configuration;
- Open WebUI is now healthy;
- Tailscale is intentionally not used and can remain stopped/deferred;
- other explicitly stopped applications are not Talos bootstrap dependencies unless they provide DNS, reverse proxy, state storage, or another bootstrap-critical path.

Do not treat a TrueNAS Apps `DEPLOYING` state alone as a bridge failure. Correlate it with container status, healthcheck output, and logs.

When auditing SSH, do **not** dump the full `ssh.config` object because it contains private host-key material. Use a field projection such as:

```sh
midclt call ssh.config |
  jq '{bindiface, tcpport, passwordauth, kerberosauth, tcpfwd, weak_ciphers}'
```

The current SSH configuration also exposes the optional weak-cipher list. Review and remove `AES128-CBC` and `NONE` unless a documented legacy compatibility requirement exists.

### Implemented storage and Talos ISO state — 2026-09-04

The bootstrap datasets now exist on `cpool`:

```text
cpool/k8s
├── talos-vms
├── nfs
└── csi
cpool/iso
```

The Talos Image Factory schematic pinned by the repository produced the following bootable ISO, which has been downloaded directly to TrueNAS:

```text
Talos version: v1.13.9
Schematic ID:  ce4c980550dd2ab1b17bbf2b08801c7eb59418eafe8f279833297925d67c7515
ISO path:      /mnt/cpool/iso/talos-v1.13.9-ce4c9805-amd64.iso
SHA-256:       1185a383d02d987db0bd7c7feab7e6f5bb919b8ef91e26a73299278cc2b6773c
```

The file was verified as a bootable ISO 9660 Talos image. The local bootstrap configuration can therefore use:

```dotenv
TRUENAS_POOL=cpool
TRUENAS_VM_BRIDGE=br0
TALOS_ISO_PATH=/mnt/cpool/iso/talos-v1.13.9-ce4c9805-amd64.iso
```

Set the pool name locally:

```bash
export TRUENAS_POOL='<POOL>'
```

### NFS

Create NFS shares only for dedicated datasets, never for the pool root. Restrict the allowed network to the Kubernetes/Talos subnet when possible.

Do not export `k8s` expecting clients to traverse every child dataset: NFS treats child datasets as separate filesystems. Export the required dataset explicitly, or let democratic-csi manage its own shares later.

## 5. Credentials and service accounts to create when the bootstrap is ready

Do not create or distribute long-lived API keys until the bridge, datasets and intended privilege boundaries have been reviewed.

When the manual TrueNAS preparation is complete, create **separate identities for separate trust domains**.

### 5.1 MCP read-only identity

The repository currently selects `@profanter-dev/truenas-mcp@1.0.6` for local AI inspection. It targets TrueNAS SCALE 25.10+, connects to the `/api/current` JSON-RPC 2.0 API and exposes no mutating MCP tools. Read-only enforcement must still come from a dedicated TrueNAS identity and RBAC rather than from reusing an infrastructure-write credential.

Create a dedicated service identity rather than using `root` or `truenas_admin`:

1. Create a local group, for example `mcp_readonly`.
2. Assign the built-in **Read-Only Administrator** privilege (`READONLY_ADMIN`).
3. Create a local service user, for example `mcp_reader`.
4. Add it to `mcp_readonly`.
5. Do not grant sudo or shell privileges that are not needed.
6. Create a user-linked API key for this account.
7. Store the API key outside Git.

The repository contains `.mcp.json` and `.cursor/mcp.json` and expects:

```bash
export TRUENAS_MCP_HOST='truenas.example.internal:443'
export TRUENAS_MCP_API_KEY='...read-only key...'
export TRUENAS_MCP_INSECURE=false
```

`TRUENAS_MCP_HOST` is `host[:port]`, without an `https://` prefix. If TrueNAS uses a private/self-signed CA, prefer trusting that CA locally rather than disabling TLS verification.

The selected MCP currently authenticates with `auth.login_with_api_key`, which is deprecated since TrueNAS 26 (renamed 27). Reassess it before TrueNAS 28 or replace it with an MCP/wrapper built on the modern `truenas/api_client`/SCRAM path. The official `truenas/truenas-mcp` Research Preview is not selected for this TrueNAS 26 configuration because its current transport still targets the legacy `/websocket` DDP-style connection.

Cursor and other local agents can use `truenas-readonly` to inspect pools, datasets, interfaces, alerts and VMs without receiving infrastructure write credentials.

### 5.2 OpenTofu/Terragrunt identity

Do **not** reuse the MCP key for infrastructure writes.

Do **not** reuse the FastAPI Sample observer identity either. `fastapi_observer` remains scoped to application/runtime observation through `TRUENAS_API_USERNAME` + `TRUENAS_API_KEY`; OpenTofu/Terragrunt reads only `TRUENAS_INFRA_API_USERNAME` + `TRUENAS_INFRA_API_KEY`.

Current supervised bootstrap status: `TRUENAS_INFRA_API_USERNAME=albandrieu` owns the dedicated infrastructure API key used for the read-only plan. This is acceptable for the supervised bootstrap, but it is not the steady-state least-privilege design. Before unattended or recurring automation, create a dedicated service account such as `tofu_truenas` with a custom privilege containing only the roles required by this module:

- `READONLY_ADMIN` — inspect existing system/resource state;
- `VM_WRITE` — create/update the three VMs;
- `VM_DEVICE_WRITE` — attach VirtIO disks, NICs and the optional CDROM;
- `DATASET_WRITE` — create/update the backing zvols used by the provider's `pool.dataset.*` calls.

Do not grant `FULL_ADMIN` by default. If a plan/apply reports a permission error, add only the specific role required by the failing JSON-RPC method and document why it is needed.

Export both the username and key:

```bash
export TRUENAS_INFRA_API_USERNAME='albandrieu'
export TRUENAS_INFRA_API_KEY='...current operator API key...'
```

### 5.3 Future credentials

Later phases will likely require additional, separate identities rather than extending the OpenTofu identity indefinitely:

| Identity | Intended use | Initial privilege direction |
| --- | --- | --- |
| `mcp_reader` | AI/local inspection | `READONLY_ADMIN` only |
| `tofu_truenas` | VM/zvol provisioning | minimal VM + dataset write roles |
| `democratic_csi` | Kubernetes CSI storage | dataset/NFS or iSCSI roles only |
| `backup_operator` | backups/replication | replication-specific roles only |

This keeps credential rotation and compromise impact bounded to each subsystem.

## 6. Test the provider with Terragrunt

The test stack is isolated in:

```text
infrastructure/truenas/terragrunt.hcl
terraform/truenas/
```

It reuses the repository-wide `root.hcl` and existing remote-state backend.

### Phase A — init and safe plan

Garage state is currently operated under the repository single-writer contract. Run TrueNAS Terragrunt operations through the serialized wrapper from the repository root:

```bash
export TRUENAS_URL='https://truenas.example.internal'
export TRUENAS_INFRA_API_USERNAME='albandrieu'
export TRUENAS_INFRA_API_KEY='...terraform key...'
# Optional overrides; repository defaults are cpool and br0.
export TRUENAS_POOL='cpool'
export TRUENAS_VM_BRIDGE='br0'
export TRUENAS_ENABLED=true
export TRUENAS_READ_ONLY=true
export TRUENAS_DESTROY_PROTECTION=true

bash scripts/infra/preflight-truenas-talos.sh plan
scripts/infra/terragrunt-safe.sh infrastructure/truenas init -reconfigure
scripts/infra/terragrunt-safe.sh infrastructure/truenas validate
scripts/infra/terragrunt-safe.sh infrastructure/truenas plan
```

Expected resources for the default test configuration:

```text
3 x truenas_vm
3 x truenas_zvol
3 x truenas_vm_device (DISK)
3 x truenas_vm_device (NIC)
3 x truenas_vm_device (CDROM, when TALOS_ISO_PATH is set)
```

No VM is started automatically.

### Validated read-only plan — 2026-09-05

The workstation preflight now passes with zero warnings. The Garage backend read/write/delete probe succeeds but confirms that `If-None-Match: *` is not enforced, so the single-writer wrapper remains mandatory.

The first TrueNAS read-only plan completed successfully:

```text
Plan: 15 to add, 0 to change, 0 to destroy.
```

Expected resources were present:

- three Talos VMs with `autostart=false`;
- three 32 GiB `LZ4` zvols under `cpool/k8s/talos-vms`;
- three VirtIO disk devices;
- three VirtIO NIC devices attached to `br0` with deterministic MAC addresses;
- three CDROM devices because `TALOS_ISO_PATH` is configured.

The deferred TrueNAS reboot-persistence check for `br0` has passed, the post-bridge service binding audit is complete for the bootstrap-critical TrueNAS listeners, Garage S3/Admin connectivity is restored, and the Garage read/write/delete probe passes. The remaining unhealthy application containers above are tracked separately and are not required to provision the stopped Talos VMs.

### Final reviewed create plan — 2026-09-05

After the TrueNAS reboot, bridge validation, Garage recovery, and provider initialization, the workstation plan was repeated and remained create-only:

```text
Plan: 15 to add, 0 to change, 0 to destroy.
```

The apply completed successfully on 2026-09-05 with `15 added, 0 changed, 0 destroyed`. The created objects are:

- 3 UEFI Talos VMs: `taloscp01`, `taloswk01`, `taloswk02`;
- each VM: 4 GiB RAM, 2 cores, host CPU passthrough, `autostart=false`;
- 3 x 32 GiB LZ4 zvols below `cpool/k8s/talos-vms`;
- 3 VirtIO disks, explicitly ordered first at device order `1000`;
- 3 Talos ISO CDROM devices, explicitly ordered next at device order `1001`;
- 3 VirtIO NICs on `br0`, explicitly ordered at `1002`.

The deterministic NIC MAC addresses remain:

```text
taloscp01  02:00:00:00:10:01
taloswk01  02:00:00:00:20:01
taloswk02  02:00:00:00:20:02
```

During the original bootstrap, autostart was intentionally disabled so VM creation did not implicitly boot the cluster. The cluster is now bootstrapped; the steady-state IaC default is `TALOS_VM_AUTOSTART=true`, so all three Talos VMs recover automatically after a TrueNAS reboot. Set it to `false` only for deliberate maintenance/bootstrap work.

### First control-plane boot: DHCP/IP discovery

After the successful infrastructure apply, start only `taloscp01`. Talos 1.13 uses DHCP by default on every linked interface before machine configuration is applied. If no IP appears in pfSense, distinguish a boot problem from a layer-2/DHCP problem before generating Talos configuration.

On TrueNAS, first confirm the VM and device state:

```sh
midclt call vm.query '[["id","=",6]]' |
  jq '.[] | {id, name, status}'

midclt call vm.device.query '[["vm","=",6]]' |
  jq '.[] | {id, dtype, order, attributes}'
```

The expected MAC is `02:00:00:00:10:01`, attached to `br0`.

Check whether the VM MAC is visible on the bridge:

```sh
bridge fdb show br br0 |
  grep -i '02:00:00:00:10:01'
```

Then capture only DHCP/ARP traffic for that VM while restarting it:

```sh
tcpdump -eni br0 \
  'ether host 02:00:00:00:10:01 and (arp or udp port 67 or udp port 68)'
```

Interpretation:

- no frames from the VM MAC: verify that the VM actually booted the Talos ISO and inspect device order/CDROM path;
- DHCPDISCOVER but no DHCPOFFER: troubleshoot pfSense DHCP/bridge/LAN policy;
- DISCOVER/OFFER/REQUEST/ACK: the network is healthy; locate the lease/ARP entry in pfSense using the MAC;
- after a lease exists, reserve a stable IP outside the dynamic pool before generating Talos machine configuration.

Do not run `talosctl apply-config` until the node address and the actual install disk have both been observed.

Talos maintenance-mode discovery succeeded at `172.17.0.50`:

- Talos client/server: `v1.13.9`;
- API TCP/50000 reachable;
- NIC: `ens2`, MAC `02:00:00:00:10:01`, link up;
- install disk: `/dev/vda`, 34 GB, VirtIO, writable;
- ISO device: `/dev/sr0`, 337 MB, QEMU DVD-ROM;
- pfSense static mapping: `02:00:00:00:10:01 -> 172.17.0.50`.

The next Talos machine-config generation can therefore use `https://172.17.0.50:6443` as the initial single-control-plane endpoint and `/dev/vda` as the install disk.


### Reviewed boot-order normalization plan — 2026-09-06

After stopping `taloscp01` (the worker VMs were already stopped), the repository device-order change was planned against the created resources:

```text
Plan: 0 to add, 6 to change, 0 to destroy.
```

The six in-place updates are exactly:

```text
taloscp01 DISK   1001 -> 1000
taloswk01 DISK   1001 -> 1000
taloswk02 DISK   1001 -> 1000
taloscp01 CDROM  1000 -> 1001
taloswk01 CDROM  1000 -> 1001
taloswk02 CDROM  1000 -> 1001
```

NIC order remains `1002`. No VM, zvol or VM device is recreated or destroyed. With all Talos VMs stopped, this is the expected safe normalization before Talos installs to `/dev/vda`.

Apply only while the plan remains exactly this six-update/no-destroy shape:

```bash
mise exec -- \
  scripts/infra/terragrunt-safe.sh \
  infrastructure/truenas apply
```

After the update, keep the Talos VMs stopped until the next bootstrap phase deliberately starts `taloscp01`.

### Boot-order state converged — 2026-09-06

A later refresh after the reviewed six-device-order plan reported **no resource actions**. The only plan delta was the derived VM-status output changing from the previously stored `STOPPED` values to the live `RUNNING` values for all three Talos VMs:

```text
Resources: 0 added, 0 changed, 0 destroyed.

taloscp01 = RUNNING
taloswk01 = RUNNING
taloswk02 = RUNNING
```

The serialized apply created a remote-state backup and then completed with `0 added, 0 changed, 0 destroyed`. This proves the DISK/CDROM/NIC ordering is already converged in TrueNAS; do not keep applying solely to change the `talos_vm_status` output.

`talos_vm_status` is observational output from the provider's current VM status. It is **not** desired power-state management. `autostart` controls reboot recovery only; it does not itself define the live power state of an already-running VM.

Before applying Talos machine configuration, decide the operator sequence explicitly:

1. use `taloscp01` at its reserved `172.17.0.50` address for the first control-plane configuration;
2. either stop both workers until the control plane is installed/bootstrap-ready, or keep them in maintenance mode only long enough to discover their DHCP addresses and confirm `/dev/vda`;
3. never run `talosctl bootstrap` more than once for the cluster.

### Kubernetes bootstrap reached — 2026-09-06

`taloscp01` was configured, rebooted from the installed `/dev/vda` system disk, and authenticated with the generated Talos PKI. Persistent Talos volumes are present on `/dev/vda2` (META), `/dev/vda3` (STATE) and `/dev/vda4` (EPHEMERAL).

The one-time Talos bootstrap completed successfully:

- `etcd`: `Running` / `OK`;
- `kubelet`: `Running` / `OK`;
- Kubernetes API: `https://172.17.0.50:6443`;
- CoreDNS, kube-proxy and flannel pods are running;
- workers are already registered from `172.17.0.51` and `172.17.0.52` with the expected MAC addresses and `/dev/vda` install disks.

The first Kubernetes node names are Talos-generated stable names:

```text
172.17.0.50  talos-ib5-q5a  control-plane
172.17.0.51  talos-lvs-nhe  worker
172.17.0.52  talos-7fc-fdt  worker
```

Do not re-run `talosctl apply-config --insecure` against `.51` or `.52` once they require a client certificate and are visible to Kubernetes. `--insecure` is only for maintenance mode before the first machine configuration is installed. A `tls: certificate required` response means the node has already left maintenance mode; use the generated `talosconfig` for authenticated Talos API operations instead.

After bootstrap, a short `NotReady` interval is expected while CNI and kubelet node conditions settle. If it persists, inspect Kubernetes node conditions/events rather than reapplying machine configuration.

### TrueNAS reboot recovery incident — 2026-09-08

A TrueNAS reboot exposed a steady-state lifecycle gap: all three Talos VMs
remained `STOPPED` because their persisted VM configuration still had
`autostart=false`. Manual starts restored ICMP and Talos API TCP/50000 on
`172.17.0.50`, `172.17.0.51` and `172.17.0.52`.

The steady-state infrastructure contract is now
`TALOS_VM_AUTOSTART=true`. Apply this only if the reviewed OpenTofu plan is
exactly three in-place VM autostart updates and contains no create, replace or
destroy action. After the next TrueNAS reboot, re-run
`scripts/talos/validate-cluster.sh` to close the persistence gate.

### Base cluster healthy — 2026-09-06

The three-node Talos/Kubernetes base cluster is now healthy:

```text
talos-ib5-q5a  172.17.0.50  control-plane  Ready
talos-lvs-nhe  172.17.0.51  worker         Ready
talos-7fc-fdt  172.17.0.52  worker         Ready
```

Validated state:

- Talos v1.13.9 with RBAC enabled on all three nodes;
- kubelet `Running` / `OK` on both workers;
- worker persistent Talos partitions present on `/dev/vda2` (META), `/dev/vda3` (STATE) and `/dev/vda4` (EPHEMERAL);
- Kubernetes 1.36.3 on all nodes;
- `Ready=True` on all three nodes;
- `NetworkUnavailable=False` with reason `FlannelIsUp` on all three nodes;
- one expected etcd member for the current single-control-plane topology, at `172.17.0.50:2380` / `172.17.0.50:2379`;
- Talos client context keeps only `172.17.0.50` as an endpoint and all three node IPs as managed nodes.

A read-only repeatable validator is available:

```bash
mise exec -- scripts/talos/validate-cluster.sh
```

The base-cluster milestone is complete. The next reviewed phases are: Kubernetes DNS/network validation, then TrueNAS-backed persistent storage (democratic-csi), then GitOps/workload migration. Do not mix storage-driver rollout with base-cluster recovery changes.

### Phase B — first controlled create

Only after reviewing the plan:

```bash
export TRUENAS_READ_ONLY=false
export TRUENAS_DESTROY_PROTECTION=true
bash scripts/infra/preflight-truenas-talos.sh apply
scripts/infra/terragrunt-safe.sh infrastructure/truenas apply
```

This allows create/update operations while retaining provider-level protection against deletion. The wrapper serializes the local writer and snapshots existing state before apply.

There is no Terragrunt CD workflow: plan and apply run only from the operator workstation through `scripts/infra/terragrunt-safe.sh`, because the Garage state backend is LAN-only and has a single writer. GitHub Actions (`terragrunt-ci.yaml`) only runs backend-less static checks. Do not add a CI plan or apply until a shared lock service or equivalent distributed locking contract is in place, together with a reviewed trusted runner.

The default test nodes are intentionally small:

| VM | Role | RAM (max / min balloon) | CPU | Disk | State |
| --- | --- | ---: | ---: | ---: | --- |
| `taloscp01` | control plane, schedulable | 3 GiB / 2 GiB | 2 cores | 32 GiB | running |
| `taloswk01` | worker | 2 GiB / 1 GiB | 2 cores | 32 GiB | stopped |
| `taloswk02` | worker | 2 GiB / 1 GiB | 2 cores | 32 GiB | stopped |

Single-node mode (29/11/2026): the cluster has no workload yet, so only `taloscp01` runs. `config/talos/patches/single-node-scheduling.yaml` sets `cluster.allowSchedulingOnControlPlanes: true`, which removes the `NoSchedule` taint. `min_memory_mib` turns on virtio-balloon: TrueNAS gives the guest `memory_mib` at boot and can reclaim down to `min_memory_mib` when the host needs RAM.

Stopped workers do not block the cluster. etcd runs only on the control plane, so quorum stays 1/1. Their Node objects are deleted (`kubectl delete node taloswk01 taloswk02`) so no NotReady node lingers.

To scale out again, start the VM (`midclt call vm.start <id>`). The worker boots from its zvol with the same machine config, its kubelet registers again, and Cilium schedules on it. Nothing needs to be regenerated. Raise `memory_mib` first if the workload needs it.

TrueNAS VM names are kept alphanumeric because the provider/TrueNAS VM API rejects hyphens and underscores in VM names.

## 7. Optional Talos ISO

The first provider test does not require a boot ISO. To attach one, place a Talos ISO on TrueNAS and set the TrueNAS-local path:

```bash
export TALOS_ISO_PATH='/mnt/cpool/iso/talos-v1.13.9-ce4c9805-amd64.iso'
scripts/infra/terragrunt-safe.sh infrastructure/truenas plan

# Apply only after the reviewed plan remains create-only:
export TRUENAS_READ_ONLY=false
bash scripts/infra/preflight-truenas-talos.sh apply
scripts/infra/terragrunt-safe.sh infrastructure/truenas apply
```

A CDROM device is created for each VM only when `TALOS_ISO_PATH` is non-empty.

### 7.1 Talos Image Factory boot artifact

The public, non-sensitive inputs are versioned: `config/talos/VERSION` pins the
Talos release and `config/talos/image-factory.yaml` holds the schematic. The
schematic stays minimal and only adds `siderolabs/qemu-guest-agent`; treat
guest-agent shutdown/reporting as optional until the TrueNAS guest-agent
channel is validated, and never make bootstrap depend on it. Never embed
machine configuration, cluster secrets, certificates or tokens in the
schematic: its ID is content-addressed public metadata.

From a trusted workstation (needs `curl` and `jq`):

```bash
bash scripts/talos/image-factory.sh
```

It prints only `TALOS_VERSION`, `TALOS_SCHEMATIC_ID`, `TALOS_ISO_URL` and
`TALOS_INSTALLER_IMAGE`; the same schematic always returns the same ID.
`TALOS_IMAGE_FACTORY_URL` overrides the public factory only for a deliberately
configured compatible one. The ISO placement stays manual: download
`TALOS_ISO_URL`, place it under `/mnt/<POOL>/iso/`, set `TALOS_ISO_PATH` and run
the Terragrunt plan above before any apply. Creating boot artifacts never
implies an automatic `terragrunt apply`.

Do not add iSCSI tooling to the base image just because democratic-csi might
use it: `siderolabs/iscsi-tools` is an explicit, tested storage decision after
checking the pinned Talos and democratic-csi releases (extension packaging
changes have broken CSI drivers expecting host-visible `iscsiadm`). NFS
provisioning needs no iSCSI support.

### 7.2 Local machine configuration

`scripts/talos/generate-config.sh` prepares the machine configuration locally.
It does **not** contact a node, apply configuration, bootstrap etcd/Kubernetes
or start VMs. `talosctl` is a workstation tool pinned in `mise.toml`
(`mise install`, then `mise exec -- talosctl version --client`); it is not
needed on TrueNAS.

```bash
export TALOS_CLUSTER_NAME=nabla-talos
export TALOS_CONTROL_PLANE_ENDPOINT=https://<control-plane-ip>:6443
export TALOS_INSTALL_DISK=/dev/vda
export TALOS_NAMESERVER=172.17.0.1
scripts/talos/generate-config.sh
```

- `TALOS_VERSION` defaults to `config/talos/VERSION` and must be a full
  `vMAJOR.MINOR.PATCH` release, never `latest`.
- Output (`secrets.yaml`, `controlplane.yaml`, `worker.yaml`, `talosconfig`)
  goes to the Git-ignored `.talos/generated/` only, with `umask 077`, directory
  `0700` and files `0600`. Never copy them to Git, CI artifacts, issues, chat
  or shared storage.
- One strategic-merge patch pins `machine.network.nameservers` to the
  recovery-safe resolver, then strict Talos `metal` validation runs for both
  machine types.
- `secrets.yaml` is generated once and reused: regenerating it rotates the
  cluster PKI and identity. The script stops when configs exist;
  `TALOS_OVERWRITE=true` rebuilds only the configs from the existing secrets.
- `/dev/vda` (VirtIO zvol) is expected, not assumed: check
  `talosctl get disks --insecure --nodes <NODE_IP>` in maintenance mode before
  the first `apply-config`, and regenerate with the observed disk if needed.

Applying configs, `talosctl bootstrap` (exactly once, on one control-plane
node), kubeconfig retrieval and CNI/CSI changes stay separate reviewed steps,
so no checkout or CI run can mutate the homelab.

### DNS bootstrap dependency guard — 2026-09-27

> Incident de référence : [pfSense/Talos DNS — 2026-09-27](pfsense/incidents/2026-09-27-pfsense-dns-truenas-dependency.md). Ce runbook doit préserver l'indépendance du DNS de bootstrap Talos vis-à-vis des Apps TrueNAS.


A post-reboot LAN incident proved that pfSense Kea was distributing TrueNAS
(`172.17.0.24`) as the general LAN DNS server while no resolver was listening
on TrueNAS port 53. This created a fragile dependency chain for clients and is
also unsafe for Talos/Kubernetes bootstrap.

Required steady-state contract:

```text
Talos nodes / Kubernetes
        |
        v
pfSense / Unbound 172.17.0.1
        |
        +--> Internet DNS
        +--> optional conditional delegation to TrueNAS private zones
```

Before bootstrap or after a TrueNAS reboot:

- generate future machine configs with `scripts/talos/generate-config.sh`; it pins `machine.network.nameservers` to `172.17.0.1` by default through `TALOS_NAMESERVER`;
- prove `dig @172.17.0.1 example.com` succeeds independently of TrueNAS Apps;
- do not make Talos machine bootstrap, kubelet startup or CoreDNS depend on a
  resolver hosted by TrueNAS Apps;
- test TrueNAS-hosted private-zone DNS separately as an optional dependency;
- if private zones are delegated to TrueNAS, failure of that delegated resolver
  must not remove general Internet DNS for the nodes.

See
[`docs/pfsense/incidents/2026-09-27-pfsense-dns-truenas-dependency.md`](pfsense/incidents/2026-09-27-pfsense-dns-truenas-dependency.md).


## 8. Transitional secrets: Vaultwarden + Doco-CD

The existing 1Password integration is not currently considered a functional bootstrap dependency. Do not make the Talos project depend on finishing that migration first.

Vaultwarden can be used **now** as a transitional source for Docker Compose secrets, but with an important distinction:

- Vaultwarden does **not** implement Bitwarden Secrets Manager;
- therefore the `bws` Secrets Manager CLI and Bitwarden Machine Account access tokens are not available;
- the normal Bitwarden Password Manager CLI (`bw`) works against Vaultwarden;
- Doco-CD has explicit support for **Bitwarden Vault / Vaultwarden** through a webhook secret provider and a small Vault Management API sidecar.

### 8.1 Existing repository state

`apps/vaultwarden/compose.yml` already contains the required sidecar:

```text
Vaultwarden
    │
    │ Bitwarden-compatible client API
    ▼
bitwarden-api
(ghcr.io/kimdre/bitwarden-rest-api-server)
    │
    │ internal HTTP / Vault Management API
    ▼
Doco-CD webhook secret provider
    │
    ▼
Docker Compose variable interpolation
```

This is the same architecture documented by Doco-CD, so no Vault/OpenBao deployment is required for the first migration step.

The existing Doco-CD bootstrap configuration still uses `SECRET_PROVIDER=1password`; migrate that configuration separately after validating the sidecar credentials and network path.

### 8.2 Vaultwarden bootstrap credentials

The sidecar needs:

```text
BW_HOST
BW_CLIENTID
BW_CLIENTSECRET
BW_PASSWORD
```

These values are a **bootstrap secret** and cannot be fetched from the same Vaultwarden integration that they are required to unlock.

Until a dedicated machine-secret manager exists, keep this tiny bootstrap set outside Git in a root-restricted file/dataset on TrueNAS (for example a local Doco-CD environment file with mode `0600`). Do not place those values directly in tracked Compose files.

All ordinary application secrets can then live as Vaultwarden items/custom fields and be resolved by Doco-CD.

### 8.3 Validate the Vaultwarden CLI path

Use the official Bitwarden Password Manager CLI, pointed at Vaultwarden:

```bash
bw logout || true
bw config server https://vaultwarden.example.com
bw login
bw sync
bw list items
```

Useful lookups include:

```bash
bw get item '<item UUID or unique name>'
bw get password '<unique item name>'
bw get item '<item UUID>' | jq -r '.login.password'
```

For the homelab, keep the first migration in the `TrueNAS` folder identified by `44a92b83-2762-4fa5-a238-f84396fd26f9`. This folder organizes items but does not restrict access; use a dedicated organization collection and automation account for Doco-CD. The import and `.env` rendering procedure is maintained in [`secrets-migration-roadmap.md`](./secrets-migration-roadmap.md) and [`secrets-runtime-initialization.md`](./secrets-runtime-initialization.md).

Do **not** use `bws` for this integration: `bws` is the Bitwarden Secrets Manager CLI and Vaultwarden does not implement that service.

The optional local MCP declared in `.mcp.json` wraps these same `bw` client flows. Keep it local over stdio; do not expose it on the LAN or use the MCP server's Bitwarden Public API administration tools against Vaultwarden.

### 8.4 Doco-CD target configuration

Doco-CD's Vaultwarden integration uses the webhook provider:

```yaml
# Doco-CD service environment
SECRET_PROVIDER: webhook
SECRET_PROVIDER_WEBHOOK_STORES_FILE: /secret-store.yml
```

The Doco-CD container and `bitwarden-api` sidecar must share the existing private `secrets-backend` Docker network.

A store file can expose only the fields needed by deployments:

```yaml
stores:
  bitwarden-login:
    version: v1
    url: "http://bitwarden-api:8087/object/item/{{ .remote_ref.key }}"
    method: GET
    headers:
      Content-Type: application/json
    json_path: "data.login.{{ .remote_ref.property }}"

  bitwarden-fields:
    version: v1
    url: "http://bitwarden-api:8087/object/item/{{ .remote_ref.key }}"
    method: GET
    json_path: "data.fields[?name=='{{ .remote_ref.property }}'].value"
```

Then `.doco-cd.yml` can map a Vaultwarden item UUID to a Compose variable without storing the value in Git:

```yaml
external_secrets:
  DB_PASSWORD:
    store_ref: bitwarden-login
    remote_ref:
      key: <VAULTWARDEN_ITEM_UUID>
      property: password

  TRUENAS_INFRA_API_KEY:
    store_ref: bitwarden-fields
    remote_ref:
      key: <VAULTWARDEN_ITEM_UUID>
      property: api_key
```

Only UUIDs and field names are committed; secret values are resolved during deployment.

### 8.5 Security limitations of the transitional design

This is suitable as a **bootstrap/transitional secret source**, not a full replacement for Vault/OpenBao:

- there are no Bitwarden Secrets Manager machine accounts;
- the sidecar unlocks a normal vault account;
- least-privilege automation is therefore weaker than a dedicated secrets engine;
- dynamic credentials, short-lived leases, PKI issuance and native Kubernetes auth are not provided;
- compromise of the sidecar account can expose all Vaultwarden items visible to that account.

Mitigate this by creating a dedicated Vaultwarden automation user/organization/collection with access only to infrastructure secrets needed by Doco-CD, rather than using the primary personal vault account.

The long-term direction can therefore remain:

```text
Now
Vaultwarden + bw/Vault Management API
        ↓
Doco-CD
        ↓
Docker Compose

Later
Vault or OpenBao
        ↓
External Secrets / Kubernetes auth
        ↓
Talos Kubernetes
```

## 9. Vault versus OpenBao later

Vault remains a valid future choice, especially when it is already familiar operationally. OpenBao is attractive mainly because it is the community-governed open-source fork and retains broad Vault API compatibility.

There is no need to choose either before the first Kubernetes cluster exists. The immediate objective is to remove secret values from Git and restore a working Doco-CD secret path using the Vaultwarden infrastructure already deployed.

## 10. Success criteria before Talos bootstrap

Do not continue to Kubernetes until all of the following are true:

- [ ] TrueNAS is reachable through the bridge after a reboot.
- [ ] **Do not forget the reboot persistence test before the first VM apply:** `br0` must retain `172.17.0.24/24`, `enp10s0` must remain a bridge member without IPv4, and the default route must remain on `br0`.
- [ ] Parent `k8s`, `k8s/talos-vms`, `k8s/nfs` and `k8s/csi` datasets exist as intended.
- [ ] The `mcp_reader` identity can list resources but cannot mutate them.
- [ ] Before unattended/recurring automation, replace the supervised `albandrieu` bootstrap identity with a dedicated `tofu_truenas` account and user-linked API key containing only the required roles.
- [ ] `TRUENAS_INFRA_API_USERNAME` and `TRUENAS_INFRA_API_KEY` are stored outside Git.
- [ ] `terragrunt plan` reports exactly three VMs, three zvols and their devices.
- [ ] The first `terragrunt apply` creates those resources successfully.
- [ ] `TRUENAS_DESTROY_PROTECTION=true` remains enabled.
- [ ] Each VM NIC is attached to the expected bridge.
- [ ] Each VM disk points to the intended ZFS pool/dataset.
- [ ] Vaultwarden/Doco-CD secret resolution is validated independently from Kubernetes.

Only then proceed with Talos machine configuration, `talosctl bootstrap`, CNI, democratic-csi and Kubara/Argo CD.

## 11. External references

### TrueNAS and Kubernetes

- TrueNAS 26 API: https://api.truenas.com/v26.0/
- TrueNAS 26 RBAC: https://api.truenas.com/v26.0/rbac.html
- TrueNAS API migration/reference: https://www.truenas.com/docs/scale/api/
- Kubernetes on TrueNAS 25.04: https://onigoetz.ch/blog/install-kubernetes-on-truenas-25-04
- Talos + TrueNAS + democratic-csi: https://wazaari.dev/blog/truenas-talos-democratic-csi

### TrueNAS automation

- `PjSalty/terraform-provider-truenas`: https://github.com/PjSalty/terraform-provider-truenas
- Provider registry documentation: https://registry.terraform.io/providers/PjSalty/truenas/latest/docs
- Selected read-only MCP: https://www.npmjs.com/package/@profanter-dev/truenas-mcp
- Native TrueNAS Python client: https://github.com/truenas/api_client
- Official TrueNAS MCP Research Preview (not selected for this TrueNAS 26 configuration): https://github.com/truenas/truenas-mcp

### Vaultwarden / Bitwarden / Doco-CD

- Vaultwarden: https://github.com/dani-garcia/vaultwarden
- Bitwarden Password Manager CLI: https://bitwarden.com/help/cli/
- Configure Bitwarden CLI for a self-hosted server: https://bitwarden.com/help/change-client-environment/
- Bitwarden Vault Management API: https://bitwarden.com/help/vault-management-api/
- Doco-CD external secrets: https://doco.cd/latest/External-Secrets/
- Doco-CD Bitwarden Vault / Vaultwarden integration: https://doco.cd/latest/External-Secrets/Bitwarden-Vault-Vaultwarden/
- Doco-CD Bitwarden REST API sidecar: https://github.com/kimdre/bitwarden-rest-api-server
- Official Bitwarden MCP server: https://github.com/bitwarden/mcp-server

### Platform bootstrap

- Kubara bootstrap: https://docs.kubara.io/v0.14.0/1_getting_started/bootstrapping/
- Talos documentation: https://www.talos.dev/
