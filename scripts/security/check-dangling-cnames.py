#!/usr/bin/env python3
"""Find dangling CNAMEs: an owned name whose CNAME chain ends on a name that no
longer exists (NXDOMAIN). Whoever registers that target, or recreates the
deleted cloud resource, serves content under our name (subdomain takeover).

The public report holds counts per owned domain only: in a public repository a
named dangling CNAME is an invitation. --private-output writes the names to a
0600 file, for a run on the workstation.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SCOPE = ROOT / "config/security/public-mail-domains.json"
NAME = re.compile(r"^(?=.{1,253}$)([a-z0-9_]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
STATUS = re.compile(r"status: ([A-Z]+)")


def owned_domains(file: Path = SCOPE) -> list[str]:
    return [row["name"] for row in json.loads(file.read_text(encoding="utf-8"))["domains"]]


def apex(name: str, domains: list[str]) -> str | None:
    return next((d for d in domains if name == d or name.endswith("." + d)), None)


def parse_dig(output: str) -> tuple[str, list[str]]:
    """(rcode, CNAME targets in answer order) from `dig +noall +comments +answer`."""
    match = STATUS.search(output)
    status = match.group(1) if match else "NO_ANSWER"
    cnames = [parts[4].rstrip(".").lower() for parts in (line.split() for line in output.splitlines())
              if len(parts) >= 5 and parts[3] == "CNAME"]
    return status, cnames


def classify(status: str, cnames: list[str]) -> str:
    if status == "NXDOMAIN" and cnames:
        return "dangling"
    if status in ("NOERROR", "NXDOMAIN"):
        return "ok"
    return "unresolved"


def lookup(name: str) -> tuple[str, list[str]]:
    done = subprocess.run(["dig", "+time=3", "+tries=2", "+noall", "+comments", "+answer", name, "A"],
                          capture_output=True, text=True, timeout=30, check=False)
    return parse_dig(done.stdout)


def audit(names: list[str], domains: list[str]) -> tuple[dict, list[dict]]:
    counts: dict[str, Counter] = {}
    private = []
    for name in sorted(set(names)):
        domain = apex(name, domains)
        if domain is None or not NAME.fullmatch(name):
            continue
        status, cnames = lookup(name)
        verdict = classify(status, cnames)
        counts.setdefault(domain, Counter())[verdict] += 1
        if verdict != "ok":
            private.append({"name": name, "verdict": verdict, "status": status, "cname_chain": cnames})
    total = Counter()
    for c in counts.values():
        total.update(c)
    report = {
        "status": "INCOMPLETE" if total["unresolved"] else "OBSERVED_NOT_CERTIFIED",
        "names_checked": sum(total.values()),
        "dangling": total["dangling"],
        "unresolved": total["unresolved"],
        "per_domain": {d: {"dangling": c["dangling"], "unresolved": c["unresolved"]} for d, c in sorted(counts.items())},
    }
    return report, private


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", type=Path, help="one candidate name per line (subfinder output)")
    parser.add_argument("--output", required=True, type=Path, help="counts only, safe to publish")
    parser.add_argument("--private-output", type=Path, help="names of the dangling records, mode 0600")
    args = parser.parse_args()
    names = [line.strip().lower().rstrip(".") for line in args.names.read_text(encoding="utf-8").splitlines()]
    report, private = audit([n for n in names if n], owned_domains())
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.private_output:
        fd = os.open(args.private_output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(private, out, indent=2)
    print(f"names_checked={report['names_checked']} dangling={report['dangling']} "
          f"unresolved={report['unresolved']} status={report['status']}")
    return 1 if report["dangling"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
