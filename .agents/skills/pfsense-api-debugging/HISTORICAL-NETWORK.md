# Historical pfSense WAN/HAProxy path — retired 2026-11-18

## Known Nabla topology

Historical pfSense shell/runtime facts validated on pfSense 26.07-RELEASE:

- shell: `csh`/`tcsh` semantics, not Bourne/bash assignment syntax;
- WAN real interface: `mvneta0.4090`;
- LAN real interface: `mvneta0.4091`;
- pfSense API/admin HTTPS endpoint currently consumed by FastAPI Sample: `https://home.albandrieu.com:10443`;
- TrueNAS public HTTPS/API listener: `https://truenas.albandrieu.com:7000` through pfSense HAProxy;
- TrueNAS backend: `172.17.0.24:7000`;
- public TrueNAS path: `FastAPI Cloud -> pfSense WAN:7000 -> HAProxy TLS termination -> TLS re-encryption -> TrueNAS:7000`.

Treat interface names and public source IPs as observed facts, not immutable constants. Re-resolve interfaces after upgrades/VLAN changes and re-observe FastAPI Cloud egress instead of treating a previously seen address as a stable contract.

## Snort / PF attribution on WAN :7000

A controlled 2026-09-02 A/B test proved this failure chain:

```text
TLS traffic on WAN :7000 incorrectly classified by HTTP Inspect
  -> http_inspect 120:3 / 120:18 alerts
  -> Block Offenders
  -> FastAPI Cloud source inserted into snort2c
  -> PF quick block + Kill States
  -> repeated inbound SYN without SYN,ACK
  -> HAProxy/TLS/TrueNAS never reached
```

The public `:7000` hop carries TLS **before** HAProxy termination. Do not configure TCP 7000 as a WAN `http_inspect_server` clear-text HTTP port. The remediation target is to remove `7000` from WAN HTTP Inspect and, if appropriate for the deployed package, classify it under the SSL/TLS preprocessor instead.

Do not globally suppress all `120:*` events to hide the symptom and do not add rotating FastAPI Cloud/AWS egress addresses to a permanent Snort Pass List.

Direct block evidence:

```csh
pfctl -t snort2c -T show
```

For one observed source:

```csh
pfctl -t snort2c -T test <SOURCE_IP>
```

`1/1 addresses match` proves membership in `snort2c`; `0/1` means that exact IP is not currently in the table. A running Snort service alone is not proof that Snort blocked a request.

When isolating an intermittent failure, correlate:

1. current source IP on WAN capture;
2. `snort2c` membership;
3. matching Snort alert/SID;
4. PF log/rule evidence;
5. TCP handshake outcome.

## HAProxy configuration inspection

HAProxy's generated runtime configuration is typically available at:

```text
/var/etc/haproxy/haproxy.cfg
```

Read it before guessing frontend/backend behavior:

```csh
sed -n '1,260p' /var/etc/haproxy/haproxy.cfg
```

Find frontends/backends and the TrueNAS listener:

```csh
grep -nE '^(frontend|backend)|7000|truenas|freenas' /var/etc/haproxy/haproxy.cfg
```

Find configured HAProxy log destinations:

```csh
grep -nE '^[[:space:]]*log[[:space:]]' /var/etc/haproxy/haproxy.cfg
```

HAProxy normally sends logs to syslog; it does not inherently write `/var/log/haproxy.log`. An empty file does not prove HAProxy is not handling traffic. Inspect the configured syslog destination before assuming a log path.

Useful syslog discovery:

```csh
grep -RniE 'haproxy|local[0-7]' \
  /etc/syslog.conf /var/etc/syslog.conf /var/etc/syslog.d 2>/dev/null
```

## TrueNAS :7000 path diagnostics

Current intended path:

```text
Internet/client
  -> pfSense WAN :7000
  -> HAProxy frontend / public TLS termination
  -> TLS re-encryption
  -> TrueNAS 172.17.0.24:7000
```

A basic HTTPS test from outside pfSense:

```bash
curl -v --http1.1 --max-time 15 https://truenas.albandrieu.com:7000/
```

A WebSocket upgrade returning `101 Switching Protocols` proves the HTTP upgrade reached a WebSocket-capable backend. A later `curl --max-time` timeout is expected if no WebSocket JSON-RPC frames are sent; it is not by itself an HAProxy tunnel failure.

Do not manually inject HAProxy `Upgrade` headers merely because WebSockets are used. HAProxy HTTP mode can proxy a valid WebSocket upgrade natively; first prove an actual upgrade failure.

## Packet capture

Always resolve the real interfaces first:

```csh
set WAN_IF = `php -r 'require_once("/etc/inc/interfaces.inc"); echo get_real_interface("wan");'`
set LAN_IF = `php -r 'require_once("/etc/inc/interfaces.inc"); echo get_real_interface("lan");'`
```

Capture the public listener on WAN:

```csh
tcpdump -nni "$WAN_IF" 'tcp port 7000'
```

Capture HAProxy-to-TrueNAS traffic on LAN:

```csh
tcpdump -nni "$LAN_IF" 'host 172.17.0.24 and tcp port 7000'
```

For a specific external source, narrow the capture:

```csh
tcpdump -nni "$WAN_IF" "host <SOURCE_IP> and tcp port 7000"
```

Compare WAN and LAN captures to answer three different questions:

1. did the client reach pfSense WAN?;
2. did HAProxy initiate the backend connection to TrueNAS?;
3. which side sent FIN/RST or stopped responding?

Interpretation:

- `SYN -> SYN,ACK -> ACK` means TCP established and TLS may start;
- repeated inbound SYN with no SYN,ACK/RST usually means a silent filter/drop before TLS;
- RST is an explicit reject/reset;
- a completed handshake followed by failure moves the fault domain toward TLS/HAProxy/backend/application.

Do not capture broadly for long periods when a host/port filter can answer the question.

## Firewall/NAT state inspection

Safe read-only commands include:

```csh
pfctl -sr
pfctl -sn
pfctl -ss | grep -E '(:7000|:10443|172\.17\.0\.24)'
pfctl -sr -vv | grep -B4 -A6 snort2c
```

For large rulesets, filter the output rather than pasting the entire ruleset into an issue or chat. Preserve rule labels and IDs when available so a UI rule can be mapped back to runtime behavior.

The broad WAN Easy Rule remains P0 security debt. Do not remove or rewrite it while isolating another failure unless that firewall change is the explicit task; changing several security layers at once destroys causality.
