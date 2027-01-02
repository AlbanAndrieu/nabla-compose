# Historical Netgate/pfSense incidents — do not assume current runtime

## Netgate 1100 memory and service-safety contract

The current edge appliance is a memory-constrained Netgate 1100 with roughly
1 GiB of RAM and no swap. Treat the firewall as a critical appliance first and
an analytics host second.

Before restarting several services or running a heavy pfBlockerNG reload,
capture evidence first:

```csh
date
```

```csh
dmesg | egrep -i 'killed|failed to reclaim|waited too long|out of swap' | tail -80
```

```csh
ps axo pid,rss,vsz,pcpu,pmem,command | sort -nr -k2 | head -25
```

```csh
vmstat 2
```

Stop `vmstat` after a bounded sample. Do not interpret one successful daemon
restart as proof that the system is healthy if the kernel is still reclaiming
aggressively or killing processes.

Observed failure signatures that indicate global memory pressure include:

```text
was killed: failed to reclaim memory
was killed: a thread waited too long to allocate a page
out of swap
```

Service restoration priority after an OOM is normally:

1. PF/routing and DNS/DHCP prerequisites;
2. Unbound and Kea;
3. HAProxy and required security helpers;
4. Snort only after memory headroom is stable;
5. monitoring agents such as Zabbix;
6. optional analytics.

Do not start ntopng on this appliance. Keep legacy softflowd disabled when
native pflow is providing the required exports.

### Current OOM/CrowdSec incident diagnostics

For active appliance incidents, prefer the canonical deep diagnostic before
reconstructing ad-hoc greps:

```bash
scripts/pfsense/diagnose-recover.sh --check
```

The helper now correlates current-boot and date-scoped system-log OOM evidence,
relevant cron jobs, effective generated PHP-FPM policy, exact Unbound process
state, CrowdSec engine vs firewall-bouncer state, CrowdSec
`pf-scan-multi_ports` failed-send pressure, pfBlockerNG ASN/IPinfo state and
recent WebConfigurator authentication sources.

Important incident lessons from 2026-10-08/09:

- use `pgrep -x unbound`, not a broad argument match; `lighttpd_pfb` and other
  commands can contain `/var/unbound` without being the resolver;
- on pfSense, compare package/default PHP-FPM files with
  `/usr/local/lib/php-fpm.conf`; the generated file is the relevant effective
  policy when they differ;
- a CrowdSec `stuck ... firewallservices/pf-scan-multi_ports` loop with
  million-scale `failed_sent/attempts` counters is abnormal pressure evidence;
- distinguish the CrowdSec engine from `crowdsec-firewall-bouncer`; the bouncer
  can remain running while the engine is deliberately isolated;
- when `asn.mmdb`/`asn.csv` and the IPinfo token are absent, repeated
  `Downloading [ IPinfo databases ]` lines are retry-loop evidence; disabling
  ASN Reporting is a valid bounded mitigation when ASN enrichment is not needed;
- one stable day with CrowdSec stopped while Snort and Unbound remain up
  strengthens CrowdSec as a contributor but does not prove sole causality when
  other pressure sources were fixed in the same window.

### Repository regression audit

When a workstation checkout of `nabla-compose` is available, prefer the
versioned audit over manually reconstructing the complete posture from chat
history:

```bash
scripts/pfsense/audit-posture.sh --ssh home.albandrieu.com
```

Use `--json` for automation and `--strict` when warnings should fail a
scheduled check. Do not assume pfSense SSH uses TCP/22: prefer the workstation's
existing `~/.ssh/config` alias, or pass `--port PORT` explicitly. The script emits the `nabla.pfsense.posture.v1` JSON schema.

A partial API-only view is available without SSH:

```bash
scripts/pfsense/audit-posture.sh --api https://fastapi-sample.fastapicloud.dev
```

Treat API-mode `SKIP` rows as an explicit capability boundary, not success.
The current FastAPI observer does not expose appliance-local DNSBL files,
`config.xml`, Unbound RSS, Snort generated configuration or `pflowctl`.

### Unbound and pfBlockerNG DNSBL

Current stable design uses pfBlockerNG DNSBL Python mode:

```text
dnsbl_mode = dnsbl_python
module-config: "python validator iterator"
python-script: pfb_unbound.py
```

Revalidate before relying on this:

```csh
grep -nEi '<dnsbl_mode>|<pfb_tld>|<regdhcp>|<regdhcpstatic>' /conf/config.xml
```

```csh
grep -nE 'module-config|python-script|msg-cache-size|rrset-cache-size' /var/unbound/unbound.conf
```

Do not assume a high Unbound RSS is caused by the native rrset/message caches.
Measure them:

```csh
unbound-control -c /var/unbound/unbound.conf stats_noreset | egrep '^mem\.'
```

The Python DNSBL data structures can dominate process RSS even when the source
text is much smaller on disk. A validated 2026-09-07 state with about 923k
DNSBL entries produced Unbound RSS above 300 MiB and was associated with
kernel OOM kills during reload/rebuild activity. Treat this as an observed
capacity warning, not as a universal hard threshold.

Before a Force Reload:

- keep PHP `memory_limit` at 128M unless a separately justified test requires
  a temporary change;
- do not use 256M/512M as a permanent workaround for oversized feeds;
- check current Unbound RSS and free memory;
- check for recent kernel OOM evidence;
- inventory feed sizes/line counts;
- reduce unnecessary feeds before forcing a rebuild;
- temporarily keep Snort stopped when memory headroom is marginal;
- verify the final pfBlockerNG completion marker and absence of new OOM kills.

The UT1 `adult` category was disabled after an oversized source triggered PHP
memory exhaustion. `Talos_BL_v4` is a Cisco Talos threat-intelligence feed;
it is unrelated to Sidero Labs Talos Linux/Kubernetes. A failed/403 Cisco Talos
feed can be disabled without affecting the Talos Kubernetes cluster.

Prefer disabling a broken or disproportionate **source/category** over
disabling an entire provider when useful categories remain.

Do not estimate memory savings by subtracting one processed feed's current line
count. pfBlockerNG deduplicates across feeds, so disabling one source can cause
domains previously attributed to it to reappear under another source. Also do
not sum every file in `dnsblorig`: helper artifacts such as `.md5.raw` are
not independent active domain sets.

A validated 2026-09-07 example illustrates this: `UT1_malware` contributed
about 672k of 923k processed entries, while `UT1_phishing.orig` contained
about 688k source lines but only about 621 processed entries because of heavy
overlap. Re-measure the **final processed total after each controlled feed
change** instead of predicting the new total from subtraction alone.

For the current Netgate 1100 posture, prefer a small targeted phishing
group (OpenPhish + PhishTank) over the very large UT1 `phishing` category.
Keep the targeted DNSBL group enabled and the UT1 `phishing` category disabled
once the migration has been validated. This avoids carrying two overlapping
phishing datasets and reduces Unbound Python memory pressure.

### Validated 2026-09-07 stabilized baseline

The successful remediation baseline was:

```text
DNSBL final entries        190804
Unbound RSS                ~108-111 MiB
pfb_py_data.txt             ~10 MiB
free RAM                   ~199-203 MiB
PHP memory_limit           128M
TLD                        off
UT1 adult                  disabled
UT1 malware                disabled
UT1 gambling               disabled
UT1 games                  disabled
UT1 dating                 disabled
UT1 phishing               disabled
targeted phishing          OpenPhish + PhishTank
StevenBlack Gambling       disabled
Unbound Service Watchdog   absent
Snort                      stopped during validation
Zabbix                     stopped during validation
ntopng                      stopped
softflowd                  disabled
pflow/IPFIX                enabled
```

The previous state was roughly 923k DNSBL entries and 331-340 MiB Unbound RSS,
with repeated kernel OOM kills. A controlled DNSBL-only rebuild with Unbound
stopped reduced the dataset by about 79% and Unbound RSS by about two thirds.

The installed pfBlockerNG `3.2.17_1` lacks the newer
`pfb_unbound_py_swap_fits_ram` guard. For a future large DNSBL rebuild on this
box, do not assume zero-downtime hot swap is safe. Reuse the proven sequence:
stop optional consumers, keep Unbound out of Service Watchdog, stop Unbound,
verify memory headroom, run **Force Reload -> DNSBL only**, then validate the
PASSED/ENDED markers and the new RSS/free-memory baseline.

`lighttpd_pfb` is not Unbound even though its command line references
`/var/unbound`. Exactly one instance should own `10.10.10.1:443`; do not
manually start another copy.

### Validated restored-service baseline

After the 2026-09-07 DNSBL reduction, Snort WAN and Zabbix were successfully
restored while preserving memory headroom:

```text
Unbound RSS              ~111-113 MiB
Snort WAN RSS            ~47 MiB
free RAM                 ~171-188 MiB
page-out                 0
Zabbix agent             running
snort2c                  empty
```

Snort WAN runs with DAQ pcap in passive mode. TCP 7000 is present in
`SSL_PORTS` and the SSL preprocessor but absent from the active
`http_inspect_server` block, which currently inspects only TCP 80. Preserve
that classification: the public 7000 listener carries TLS before HAProxy
termination.

The expected pfSense Zabbix process is
`/usr/local/sbin/zabbix_agentd -c /usr/local/etc/zabbix7/zabbix_agentd.conf`.
Do not use a workstation/container `zabbix_agent2` process as proof of the
pfSense service state.

### Snort memory posture

Run only the required WAN Snort instance on the Netgate 1100. The WAN HTTP
Inspect memcap was reduced from roughly 144 MiB to 32 MiB; validate the
generated configuration rather than hand-editing it.

```csh
grep -n 'http_inspect: global' -A8 /usr/local/etc/snort/snort_56408_mvneta0.4090/snort.conf
```

A configured preprocessor memcap is a ceiling, not proof of resident usage.
Measure actual RSS with `ps`.

If Unbound/pfBlockerNG is under memory pressure, stopping Snort temporarily is
an acceptable diagnostic/headroom measure. Restore Snort only after
`vmstat`, process RSS and kernel logs show stable headroom.

### Kea and Zabbix after memory incidents

Do not trust a stale UI status alone. Confirm process state and recent logs.

Kea:

```csh
pgrep -af kea-dhcp4
```

```csh
tail -80 /var/log/dhcpd.log
```

Service Watchdog may restart Kea after a memory incident, so a later running
PID does not disprove an earlier outage.

For Unbound, do not use `pgrep -af unbound` as the sole oracle: unrelated
processes such as `lighttpd_pfb` may match because their arguments contain
`/var/unbound/...`. Prefer `pgrep -x unbound` or match the exact daemon command
`/usr/local/sbin/unbound -c /var/unbound/unbound.conf`.

On the current Netgate 1100, keep Unbound out of Service Watchdog unless the
memory policy is deliberately reassessed. During the 2026-09-07 incident,
Service Watchdog repeatedly restarted Unbound after kernel OOM kills and
recreated the same allocation pressure; parallel restart attempts also produced
address-in-use races.

Zabbix is monitoring, not a routing/DNS prerequisite. If memory is constrained,
leave it stopped until core services are stable:

```csh
ps axww | grep '[z]abbix'
```

```csh
/bin/sh -c 'ls -l /var/run/zabbix-agent/zabbix_agentd.pid 2>/dev/null'
```

### Native pflow/IPFIX offload

Prefer pfSense Plus native Packet Flow Data / pflow over running ntopng or
softflowd locally for flow analytics.

Read-only runtime inventory:

```csh
pflowctl -v -l
```

The validated dual-export design is:

```text
pflow0: IPFIX domain 1, 172.17.0.1 -> 172.17.0.24:2055 (TrueNAS/Akvorado)
pflow1: IPFIX domain 2, WAN -> 162.159.65.1:2055 (Cloudflare Network Flow)
```

Revalidate these values because exporter IDs/source addresses can change.

WAN proof for Cloudflare:

```csh
tcpdump -ni mvneta0.4090 -c 20 'udp and dst host 162.159.65.1 and dst port 2055'
```

TrueNAS-side proof uses the actual host interface selected by its route to
pfSense; in the current topology this has been `br0`:

```bash
sudo tcpdump -ni br0 -c 30 'udp dst port 2055 and src host 172.17.0.1'
```

Do not run softflowd and pflow for the same destination without an explicit
migration/comparison reason.

### NetFlow/IPFIX end-to-end monitoring

Do not treat `pflowctl ... socket: connected` as proof that local flow analytics
is healthy. Use it only as exporter-side evidence.

The current local monitoring chain is:

```text
pfSense pflow domain 1
  -> 172.17.0.24:2055/udp
  -> Akvorado Inlet
  -> Kafka topic akvorado-flows
  -> Akvorado Outlet
  -> ClickHouse database akvorado
```

TrueNAS Prometheus scrapes:

```text
job="akvorado_inlet"  172.17.0.24:31057/api/v0/metrics
job="akvorado_outlet" 172.17.0.24:31058/api/v0/metrics
```

Use the stable recording rules when available:

```promql
nabla:telemetry:akvorado_inlet_up
nabla:telemetry:akvorado_outlet_up
nabla:network_flow:pfsense_packets_per_second
nabla:network_flow:pfsense_bytes_per_second
nabla:network_flow:pfsense_kafka_messages_per_second
nabla:network_flow:outlet_kafka_messages_per_second
nabla:network_flow:clickhouse_flows_per_second
nabla:network_flow:clickhouse_batches_per_second
```

Interpretation:

- exporter missing/silent: pfSense/pflow or UDP-path degradation;
- UDP receive errors/drops: Akvorado Inlet pressure;
- Kafka publish errors: Inlet-to-Kafka failure;
- Outlet Kafka input stalls: Kafka-to-Outlet consumer failure;
- ClickHouse errors or stalled flow writes while Inlet traffic rises:
  Outlet/persistence failure;
- scrape failure: telemetry blind spot, not proof that pfSense is down.

The provisioned Grafana drill-down is
`pfSense NetFlow/IPFIX → Akvorado`. Cloudflare Network Flow remains an
independent second collector for exporter corroboration.
