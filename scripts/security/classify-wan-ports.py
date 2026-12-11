#!/usr/bin/env python3
"""Rate the TCP ports naabu found open on the WAN address; never write the address.

An admin, database or file-sharing service reachable from the Internet is the
classic first foothold: it is rated by what usually answers on the port. The
HTTPS front door is expected; anything else open needs an owner and a reason.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

# Port -> (service, severity) for what must never face the Internet directly.
RISKY_PORTS = {
    21: ("FTP", "critical"), 23: ("Telnet", "critical"), 135: ("Microsoft RPC", "critical"),
    139: ("NetBIOS", "critical"), 445: ("SMB", "critical"), 389: ("LDAP", "critical"),
    1433: ("SQL Server", "critical"), 2049: ("NFS", "critical"), 2375: ("Docker API", "critical"),
    2376: ("Docker API (TLS)", "high"), 2379: ("etcd", "critical"), 3306: ("MySQL", "critical"),
    3389: ("RDP", "critical"), 5432: ("PostgreSQL", "critical"), 5900: ("VNC", "critical"),
    5984: ("CouchDB", "critical"), 6379: ("Redis", "critical"), 6443: ("Kubernetes API", "high"),
    8006: ("Proxmox VE", "high"), 9000: ("Portainer / MinIO", "high"), 9090: ("Prometheus", "high"),
    9100: ("node_exporter", "high"), 9200: ("Elasticsearch", "critical"),
    9300: ("Elasticsearch transport", "critical"), 10250: ("kubelet", "critical"),
    11211: ("Memcached", "critical"), 11434: ("Ollama", "critical"), 27017: ("MongoDB", "critical"),
    22: ("SSH", "high"), 990: ("FTPS", "high"), 636: ("LDAPS", "high"), 8080: ("HTTP alt", "medium"),
    52190: ("Freebox OS remote access (HTTPS)", "high"), 60146: ("Freebox OS remote access (HTTP)", "high"),
}
# The HAProxy front door: open by design.
EXPECTED_PORTS = {80: "HTTP redirect to HTTPS", 443: "HTTPS front door (HAProxy)"}
SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "info": 3}


def open_ports(lines: list[str]) -> set[int]:
    ports = set()
    for line in lines:
        if not line.strip():
            continue
        row = json.loads(line)
        port = row.get("port")
        # naabu 2.x writes an integer; older releases nest it in an object.
        port = port.get("Port") if isinstance(port, dict) else port
        if not isinstance(port, int) or not 0 < port < 65536:
            raise ValueError("unexpected naabu row")
        ports.add(port)
    return ports


def rate(port: int) -> dict:
    if port in EXPECTED_PORTS:
        return {"port": port, "service": EXPECTED_PORTS[port], "severity": "info"}
    service, severity = RISKY_PORTS.get(port, ("Unidentified service", "medium"))
    return {"port": port, "service": service, "severity": severity}


def report(lines: list[str] | None) -> dict:
    if lines is None:
        return {"status": "NOT_RUN_OR_INCOMPLETE", "port_scope": "tcp_1-65535", "open_tcp": None}
    rows = sorted((rate(p) for p in open_ports(lines)), key=lambda r: (SEVERITY_RANK[r["severity"]], r["port"]))
    return {"status": "OBSERVED_NOT_CERTIFIED", "port_scope": "tcp_1-65535", "open_tcp": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("naabu_jsonl", type=Path, help="naabu -json output; missing means the scan did not finish")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    lines = args.naabu_jsonl.read_text(encoding="utf-8").splitlines() if args.naabu_jsonl.is_file() else None
    result = report(lines)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    rows = result["open_tcp"] or []
    print(f"wan_open_tcp={len(rows)} not_expected={sum(r['severity'] != 'info' for r in rows)} status={result['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
