#!/usr/bin/env python3
"""Fail closed on blocked, redirected or incoherent Nuclei HTTP preflight.

Adapted from nabla-site-bababou #307 without exposing response headers.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import stat
import sys

MAX_HEADERS_BYTES = 16_384
STATUS_LINE = re.compile(
    rb"^HTTP/(?:1[.]0|1[.]1|2|3)(?:[.][0-9]+)?[ \t]+([0-9]{3})(?:[ \t]|$)",
    re.I,
)
HEADER_NAME = re.compile(rb"^[!#$%&'*+.^_\x60|~0-9A-Za-z-]+$")
# Cloudflare Access login of the owner's team: the host is gated, which is
# the expected closed-door state, not an unreachable or challenged origin.
ACCESS_LOGIN = re.compile(
    rb"^https://[a-z0-9-]{1,63}[.]cloudflareaccess[.]com/cdn-cgi/access/login/[a-z0-9.-]{1,253}(?:[?]|$)"
)
ACCESS_PROTECTED_EXIT = 10


def validate(status: str, raw: bytes) -> bool:
    """Check only the final HTTP response; proxy CONNECT is not the origin."""
    if not re.fullmatch(r"[0-9]{3}", status) or len(raw) > MAX_HEADERS_BYTES:
        raise ValueError("NUCLEI_PREFLIGHT_INVALID_INPUT")
    blocks = [
        block.strip()
        for block in raw.replace(b"\r\n", b"\n").split(b"\n\n")
        if block.strip()
    ]
    if not blocks:
        raise ValueError("NUCLEI_PREFLIGHT_INVALID_HEADERS")
    lines = blocks[-1].split(b"\n")
    match = STATUS_LINE.match(lines[0])
    if not match or match[1] != status.encode("ascii"):
        raise ValueError("NUCLEI_PREFLIGHT_HTTP_BLOCKED")
    if not 200 <= int(status) < 300:
        raise ValueError("NUCLEI_PREFLIGHT_HTTP_BLOCKED")
    for line in lines[1:]:
        if not line:
            continue
        if line.startswith((b" ", b"\t")) or b":" not in line:
            raise ValueError("NUCLEI_PREFLIGHT_INVALID_HEADERS")
        name, value = line.split(b":", 1)
        if not HEADER_NAME.fullmatch(name):
            raise ValueError("NUCLEI_PREFLIGHT_INVALID_HEADERS")
        if any(char < 32 and char != 9 for char in value):
            raise ValueError("NUCLEI_PREFLIGHT_INVALID_HEADERS")
        key, val = name.lower(), value.strip().lower()
        if key in (b"cf-mitigated", b"x-vercel-mitigated") and val != b"none":
            raise ValueError("NUCLEI_PREFLIGHT_WAF_BLOCKED")
        if key in (
            b"www-authenticate",
            b"retry-after",
            b"x-vercel-challenge-token",
            b"cf-chl-out",
        ):
            raise ValueError("NUCLEI_PREFLIGHT_ACCESS_BLOCKED")
    return True


def access_protected(status: str, raw: bytes) -> bool:
    """True only for a single 302 to the Cloudflare Access login, nothing else."""
    if status != "302" or len(raw) > MAX_HEADERS_BYTES:
        return False
    blocks = [
        block.strip()
        for block in raw.replace(b"\r\n", b"\n").split(b"\n\n")
        if block.strip()
    ]
    if len(blocks) != 1:
        return False
    lines = blocks[0].split(b"\n")
    match = STATUS_LINE.match(lines[0])
    if not match or match[1] != b"302":
        return False
    locations = []
    for line in lines[1:]:
        if line.startswith((b" ", b"\t")) or b":" not in line:
            return False
        name, value = line.split(b":", 1)
        if not HEADER_NAME.fullmatch(name) or any(c < 32 and c != 9 for c in value):
            return False
        if name.lower() == b"location":
            locations.append(value.strip())
    return len(locations) == 1 and ACCESS_LOGIN.match(locations[0]) is not None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("status")
    parser.add_argument("headers", type=Path)
    args = parser.parse_args()
    try:
        info = args.headers.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_HEADERS_BYTES:
            raise ValueError("NUCLEI_PREFLIGHT_HEADERS_BUDGET")
        raw = args.headers.read_bytes()
        if access_protected(args.status, raw):
            print("NUCLEI_PREFLIGHT_ACCESS_PROTECTED: gated by Cloudflare Access; not scanned")
            return ACCESS_PROTECTED_EXIT
        validate(args.status, raw)
    except (OSError, ValueError, UnicodeError):
        print(
            "NUCLEI_PREFLIGHT_BLOCKED: incomplete coverage; scanner NOT_RUN",
            file=sys.stderr,
        )
        return 1
    print("NUCLEI_PREFLIGHT_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
