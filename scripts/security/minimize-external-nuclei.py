#!/usr/bin/env python3
"""Privacy boundary: never upload Nuclei raw HTTP data to public Actions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

HOST_RE = re.compile(r"^(?:82\.66\.4\.247|[a-z0-9-]+(?:\.[a-z0-9-]+)+)$")
OWNED = Path(__file__).resolve().parents[2] / "config/security/public-mail-domains.json"


def owned_host(host: str) -> bool:
    """Hôte = domaine possédé déclaré ou l'un de ses sous-domaines (adresse WAN retirée admise)."""
    if not HOST_RE.fullmatch(host):
        return False
    if host == "82.66.4.247":
        return True
    domains = [d["name"] for d in json.loads(OWNED.read_text(encoding="utf-8"))["domains"]]
    return any(host == d or host.endswith("." + d) for d in domains)
ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
LEVELS = {"info", "low", "medium", "high", "critical"}


def sanitize(source: Path, target: Path) -> int:
    if source.resolve() == target.resolve():
        raise ValueError("input must differ from output")
    count = 0
    with source.open(encoding="utf-8") as src, target.open("w", encoding="utf-8") as dst:
        for line in src:
            if not line.strip():
                continue
            item = json.loads(line)
            host = item.get("host")
            severity = item.get("info", {}).get("severity")
            template_id = item.get("template-id")
            if not (isinstance(host, str) and owned_host(host)
                    and severity in LEVELS and isinstance(template_id, str)
                    and ID_RE.fullmatch(template_id)):
                raise ValueError("unexpected Nuclei result; raw upload forbidden")
            row = {"host": host, "severity": severity, "template_id": template_id}
            matcher = item.get("matcher-name")
            if isinstance(matcher, str) and ID_RE.fullmatch(matcher):
                row["matcher"] = matcher
            dst.write(json.dumps(row, sort_keys=True) + "\n")
            count += 1
    return count


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check-target", help="valide une URL https://<hôte possédé> (exit 2 sinon)")
    cli.add_argument("source", type=Path, nargs="?")
    cli.add_argument("target", type=Path, nargs="?")
    args = cli.parse_args()
    if args.check_target is not None:
        url = re.fullmatch(r"https://([a-z0-9.-]+)", args.check_target)
        raise SystemExit(0 if url and owned_host(url[1]) else 2)
    if args.source is None or args.target is None:
        cli.error("source and target are required")
    print(f"minimized_findings={sanitize(args.source, args.target)}")
