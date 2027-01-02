---
name: pfsense-api-debugging
description: >-
  Historical pfSense/Netgate maintenance and explicit regression or appliance
  tasks; shell, REST API v2, firewall and network diagnostics. Not for generic
  HAProxy, Suricata, Unbound or Freebox/R7000 tasks.
---

# pfSense API and network debugging

## Scope and current edge

Read `AGENTS.md` first. The catalog and roadmap record pfSense/Netgate as
retired since 18 November 2026; **Freebox/R7000 is the current edge**.
Do not infer that Snort, Unbound, HAProxy or a pfSense API is deployed from
historical code. Load this skill only for explicit pfSense work, historical
regression maintenance or a confirmed pfSense deployment. For other network
tasks use the current catalog and operator runbooks. No LAN or API probing
in offline mode; the historical procedures are not authorization to apply.

Keep policy and observed facts separate; revalidate volatile runtime facts
only on an authorized workstation. Maintain semantic alignment with the
corresponding skill in related Nabla repositories, including moved references.

## Load only the relevant reference

| Task | Reference |
| --- | --- |
| csh/tcsh, safe pasted commands, workstation diagnostics output | [SHELL.md](SHELL.md) |
| Netgate OOM, CrowdSec, Unbound, DNSBL, Snort, Kea, pflow/IPFIX | [HISTORICAL-MEMORY-DNS.md](HISTORICAL-MEMORY-DNS.md) |
| REST API v2, dedicated exporter/posture/security keys, observer | [API-IDENTITIES.md](API-IDENTITIES.md) |
| Old topology, WAN :7000, Snort attribution, HAProxy, packet capture, PF/NAT | [HISTORICAL-NETWORK.md](HISTORICAL-NETWORK.md) |
| Individual command examples | [COMMANDS.md](COMMANDS.md) |

Use csh/tcsh syntax on the appliance (`set`, backticks, `setenv`);
use explicit `/bin/sh -c` for POSIX syntax. Prefer one bounded command per
code block, never echo keys, and preserve the exit code in workstation
pipelines. Read SHELL.md before issuing appliance-facing commands.

## Diagnostic sequence

When a public service behind pfSense/HAProxy fails, use this order:

1. resolve DNS from the actual client context;
2. identify the actual current client/source IP when cloud egress can rotate;
3. test TCP/TLS/HTTP from that same context;
4. inspect `snort2c` and relevant Snort/PF evidence before blaming HAProxy;
5. inspect the HAProxy frontend/backend generated config and runtime backend status;
6. inspect HAProxy/syslog evidence;
7. resolve WAN/LAN real interfaces;
8. capture WAN and LAN simultaneously if the fault domain is still unclear;
9. inspect firewall/NAT states and rule logs;
10. test the backend directly from the LAN while preserving hostname/SNI where relevant;
11. only then change firewall, NAT, HAProxy, Snort or TLS configuration.

A LAN hairpin/NAT-reflection success does not prove a true Internet-to-WAN path. For external failures, test from a genuinely external source as well.

## TLS interpretation

TLS certificates authenticate hostnames, not TCP ports. For example, the certificate name is checked against:

```text
truenas.albandrieu.com
```

not against:

```text
truenas.albandrieu.com:7000
```

However, omitting `:7000` changes the destination listener from TCP 7000 to the HTTPS default TCP 443. Different listeners can present different certificates, which can create an apparent hostname mismatch even though the real bug is the wrong target port.

On WAN `:7000`, Snort sees encrypted TLS records before HAProxy terminates TLS. Do not interpret HTTP Inspect anomalies on that ciphertext as evidence that the TrueNAS application generated malformed clear-text HTTP.

## Safety rules

- Default to read-only API calls and inspection commands.
- Never expose or log `PFSENSE_POSTURE_API_KEY` or `PFSENSE_SECURITY_API_KEY`.
- Do not reintroduce the generic `PFSENSE_API_KEY` as production configuration.
- Never commit API keys, passwords, certificates/private keys or cookies.
- Do not disable TLS verification as a permanent workaround.
- Do not make `10443` generally public merely to simplify monitoring; it is a tracked `trusted_sources_only` exception and requires an independent negative Internet probe.
- Do not edit `/conf/config.xml` directly for ordinary configuration changes; prefer supported UI/API mechanisms and preserve rollback.
- Do not install or alter FreeBSD/pfSense packages unless the task explicitly requires it and compatibility is verified.
- Treat firewall/NAT/HAProxy/Snort mutations as potentially connectivity-breaking; inspect current state before writing.
- Never automatically mutate firewall aliases or Snort pass lists from observed FastAPI Cloud egress IPs.
- After every mutation, re-run the read-only checks that motivated the change.

## Evidence to capture in a bug report

Prefer a compact bundle:

```text
pfSense version
resolved WAN/LAN interface names
client source/network context and current source IP
target hostname:port
HTTP/TLS result
snort2c membership and matching alert/SID when relevant
relevant HAProxy frontend/backend excerpts
relevant firewall/NAT rule labels
WAN/LAN tcpdump outcome (not full unrelated captures)
REST endpoint + HTTP status, with credentials redacted
```

This is normally enough to localize the failure without exposing sensitive configuration.
