#!/usr/bin/env python3
"""Check effective global SSH crypto; optionally remove TrueNAS weak ciphers."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess

ROLES = ("kexalgorithms", "ciphers", "macs", "hostkeyalgorithms",
         "pubkeyacceptedalgorithms", "casignaturealgorithms")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9@._+-]{0,127}")
HYBRID = {"mlkem768x25519-sha256", "sntrup761x25519-sha512",
          "sntrup761x25519-sha512@openssh.com"}


def weak(role: str, name: str) -> bool:
    if role == "kexalgorithms":
        return name.endswith("-sha1") or name == "none"
    if role == "ciphers":
        return name.endswith("-cbc") or name.startswith(("arcfour", "3des")) or name == "none"
    if role == "macs":
        return name.startswith(("hmac-md5", "hmac-sha1", "umac-64")) or name == "none"
    return name.startswith("ssh-dss") or name in {"ssh-rsa", "ssh-rsa-cert-v01@openssh.com"}


def project(output: str) -> dict:
    roles = {}
    rsa = None
    for line in output.splitlines():
        key, sep, value = line.partition(" ")
        if not sep:
            continue
        if key == "requiredrsasize":
            if rsa is not None or not value.isdecimal() or len(value) > 6:
                raise ValueError("invalid RSA minimum")
            rsa = int(value)
        if key not in ROLES:
            continue
        names = value.split(",")
        if (key in roles or len(names) > 1024
                or any(not TOKEN.fullmatch(name) for name in names)):
            raise ValueError("invalid algorithm list")
        roles[key] = {"algorithms": names,
                      "legacy": [name for name in names if weak(key, name)]}
    if set(roles) != set(ROLES) or rsa is None:
        raise ValueError("incomplete effective config")
    groups = roles["kexalgorithms"]["algorithms"]
    return {
        "scope": "sshd-global-effective-config",
        "roles": roles, "required_rsa_size": rsa,
        "hybrid_kex_configured": bool(HYBRID.intersection(groups)),
        "hybrid_only_configured": set(groups).issubset(HYBRID),
        "mlkem_configured": "mlkem768x25519-sha256" in groups,
        "legacy_configured": any(row["legacy"] for row in roles.values()),
        "rsa_below_local_target": rsa < 3072,
        "match_context_verified": False, "negotiation_verified": False,
    }


def effective(sshd: str) -> dict:
    result = subprocess.run([sshd, "-T"], capture_output=True, text=True,
                            timeout=10, check=False)
    if result.returncode or len(result.stdout) > 1024 * 1024:
        raise ValueError("sshd effective config unavailable")
    return project(result.stdout)


def clear_weak_ciphers(midclt: str, sshd: str, report: dict) -> dict:
    # Only the supported middleware setting is modified. The response may
    # include private key material: discard stdout and stderr, never parse it.
    if not set(report["roles"]["ciphers"]["legacy"]).intersection({"aes128-cbc", "none"}):
        return report
    subprocess.run([sshd, "-t"], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=10, check=True)
    subprocess.run([midclt, "call", "ssh.update", '{"weak_ciphers":[]}'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=45, check=True)
    subprocess.run([sshd, "-t"], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=10, check=True)
    return effective(sshd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--console-confirmed", action="store_true",
                        help="physical console and reviewed recovery config available")
    args = parser.parse_args()
    if os.environ.get("AGENT_EXECUTION_MODE") != "workstation":
        parser.error("local operator mode required; no offline host checks")
    try:
        sshd = shutil.which("sshd")
        if not sshd:
            raise ValueError("sshd unavailable")
        if args.apply:
            if (not args.console_confirmed or os.geteuid() != 0
                    or os.environ.get("NABLA_RUNTIME_CHANGE_APPROVED") != "yes"
                    or os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_CLIENT")):
                parser.error("approved local console required; do not apply over SSH")
            midclt = shutil.which("midclt")
            if not midclt:
                raise ValueError("TrueNAS middleware unavailable")
            report = clear_weak_ciphers(midclt, sshd, effective(sshd))
        else:
            report = effective(sshd)
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "NOT_VERIFIED", "error_class": type(error).__name__}))
        return 2
    print(json.dumps(report, indent=2))
    return 2 if (report["legacy_configured"] or not report["mlkem_configured"]
                 or report["rsa_below_local_target"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
