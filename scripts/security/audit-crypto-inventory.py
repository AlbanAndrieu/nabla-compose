#!/usr/bin/env python3
"""Read-only cryptographic candidate inventory of committed homelab source."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

# Explicit scope: no runtime directories, untracked files, docs, tests, submodules,
# secret stores, certificates or private-key files. Only Git objects are read.
DIRECTORIES = ("apps", "config", "infrastructure", "kubernetes", ".talos", "terraform",
               "scripts", ".github/workflows", "bootstrap")
EXTENSIONS = ("yml", "yaml", "tf", "hcl", "py", "sh", "conf", "toml", "ini", "json", "sql")
SCOPE = tuple(f":(glob){directory}/**/*.{ext}" for directory in DIRECTORIES for ext in EXTENSIONS) + (
    ":(glob)compose*.yml", ":(glob)compose*.yaml", ":(glob)docker-compose*.yml", "nginx.conf",
    ":(exclude,glob)**/.env*", ":(exclude,glob)**/*.sops.*", ":(exclude,glob)**/*secret*.yaml",
    ":(exclude,glob)**/*secret*.yml", ":(exclude,glob)**/*credentials*.json",
    ":(exclude,glob)**/*.lock.json", ":(exclude,glob)**/examples/**",
    ":(exclude,glob)**/fixtures/**", ":(exclude,glob)**/testdata/**",
)
# POSIX ERE patterns for git grep. Each match is a review candidate, NOT a
# vulnerability or a compliance finding: it may be a denylist/test/identifier.
RULES = {
    "legacy-hash": ("(^|[^[:alnum:]])(md5|sha[-_]?1)([^[:alnum:]]|$)", "REVIEW_LEGACY", "ANSSI-HASH"),
    "legacy-cipher": ("(^|[^[:alnum:]])(3des|des-cbc|des-ede3|rc4|arcfour)([^[:alnum:]]|$)", "REVIEW_LEGACY", "ANSSI-SYMMETRIC"),
    "legacy-tls": ("(^|[^[:alnum:]])(sslv[23]|tlsv?1[._][01]|tls_1_[01])([^[:alnum:]]|$)", "REVIEW_LEGACY", "ANSSI-TLS"),
    "verification": ("insecure(skip)?verify[[:space:]\"']*[:=][[:space:]\"']*true|sslmode[[:space:]\"']*[:=][[:space:]\"']*(disable|allow|prefer|require)([^[:alnum:]-]|$)", "REVIEW_TRUST", "ANSSI-TLS"),
    "classical-asymmetric": ("(^|[^[:alnum:]])(rsa([-_]?(2048|3072|4096))?|ecdsa|ecdh|ed25519|x25519|p-256|p-384|secp256r1|secp384r1|curve25519|diffie-hellman)([^[:alnum:]]|$)", "MIGRATION_CANDIDATE", "NIST-8547"),
    "symmetric-128": ("(^|[^[:alnum:]])aes[-_]?128([^[:alnum:]]|$)", "REVIEW_PQ_MARGIN", "ANSSI-SYMMETRIC"),
    "hash-256": ("(^|[^[:alnum:]])(sha[-_]?256|sha2[-_]?256|sha3[-_]?256)([^[:alnum:]]|$)", "REVIEW_CONTEXT", "ANSSI-HASH"),
    "symmetric-256": ("(^|[^[:alnum:]])(aes[-_]?256|chacha20-poly1305)([^[:alnum:]]|$)", "INVENTORY_ONLY", "ANSSI-SYMMETRIC"),
    "hash-384-512": ("(^|[^[:alnum:]])(sha[-_]?(384|512)|sha[23][-_](384|512))([^[:alnum:]]|$)", "INVENTORY_ONLY", "ANSSI-HASH"),
    "pqc-kex": ("(^|[^[:alnum:]])(ml[-_]?kem|x25519mlkem768|mlkem768x25519|sntrup761x25519)([^[:alpha:]]|$)", "INVENTORY_ONLY", "NIST-8547"),
    "pqc-signature": ("(^|[^[:alnum:]])(ml[-_]?dsa|slh[-_]?dsa)([^[:alpha:]]|$)", "INVENTORY_ONLY", "NIST-8547"),
}
SAFE_PATH = re.compile(r"[A-Za-z0-9_./+@-]+\Z")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def git(repo: Path, args: list[str], allowed: tuple[int, ...] = (0,)) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), "-c", "grep.recurseSubmodules=false", *args],
        capture_output=True, check=False, timeout=60,
    )
    if result.returncode not in allowed:
        # Git diagnostics may contain matched source or local environment details.
        raise ValueError("Git inventory command failed")
    return result.stdout


def context_hint(source: bytes, rule: str) -> str:
    """Conservative metadata only; a hint must never become a compliance result."""
    if rule == "hash-256":
        if re.search(rb"scram[-_]sha[-_]256", source, re.I):
            return "PROTOCOL_BOUND"
        if re.search(rb"sha256:[0-9a-f]{64}|sha256sum\b|checksum|digest", source, re.I):
            return "DIGEST_CONTEXT"
    if rule == "legacy-hash" and re.search(rb"hmac", source, re.I):
        return "MAC_CONTEXT"
    if rule == "verification" and re.search(rb"probe|not in|\bin\s+edge_command", source, re.I):
        return "POSSIBLE_NEGATIVE_CHECK"
    return "REVIEW_SOURCE_CONTEXT"


def project_matches(raw: bytes, sha: str, rule: str) -> list[dict]:
    _, classification, policy = RULES[rule]
    prefix = sha.encode("ascii") + b":"
    findings = []
    for row in raw.split(b"\n"):
        if not row:
            continue
        parts = row.split(b"\0", 2)
        if len(parts) != 3 or not parts[0].startswith(prefix):
            raise ValueError("Unexpected Git evidence format")
        path = parts[0][len(prefix):].decode("ascii")
        if not SAFE_PATH.fullmatch(path) or not parts[1].isdigit():
            raise ValueError("Unexpected Git evidence location")
        # Suppress comments, never print or persist any source line or match value.
        if parts[2].lstrip().startswith((b"#", b"//", b";", b"<!--")):
            continue
        findings.append({"path": path, "line": int(parts[1]), "rule": rule,
                         "classification": classification, "policy": policy,
                         "context_hint": context_hint(parts[2], rule)})
    return findings


def inventory(repo: Path, ref: str) -> dict:
    sha = git(repo, ["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"]).decode().strip()
    if not SHA.fullmatch(sha):
        raise ValueError("Unexpected source revision")
    files = git(repo, ["grep", "-l", "-z", "-I", "--no-color", "--no-textconv",
                       "-e", ".", sha, "--", *SCOPE], (0, 1)).split(b"\0")
    files_scanned = sum(bool(item) for item in files)
    if not files_scanned:
        raise ValueError("No eligible nonempty text files")
    findings = []
    for rule, (pattern, _, _) in RULES.items():
        raw = git(repo, ["grep", "-n", "-z", "-I", "-i", "-E", "--no-color",
                         "--no-textconv", "-e", pattern, sha, "--", *SCOPE], (0, 1))
        findings.extend(project_matches(raw, sha, rule))
    findings.sort(key=lambda entry: (entry["path"], entry["line"], entry["rule"]))
    return {"schema": "nabla.crypto-inventory.v1", "source_sha": sha,
            "vantage": "committed-source-only", "status": "CANDIDATES_NOT_CERTIFIED",
            "runtime_status": "NOT_RUN", "scope": list(SCOPE),
            "eligible_nonempty_text_files": files_scanned,
            "counts_by_rule": dict(Counter(entry["rule"] for entry in findings)),
            "candidate_count": len(findings), "findings": findings}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--ref", default="HEAD")
    args = parser.parse_args()
    try:
        report = inventory(args.repo, args.ref)
    except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired):
        print("INCOMPLETE: source inventory failed", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
