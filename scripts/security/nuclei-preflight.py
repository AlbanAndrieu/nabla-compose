#!/usr/bin/env python3
"""Fail closed on blocked, redirected or incoherent Nuclei HTTP preflight.

Adapted from nabla-site-bababou #307 without exposing response headers.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys

# BEGIN SHARED HTTP PREFLIGHT v1 sha256=6f0bf2f066f5dcc4d2ea241a5f6503416d6b1014fa22e9a2d6e89f4e9f066188
MAX_HEADERS = 16_384
STATUS = re.compile(r"^HTTP/(?:1\.[01]|2|3)(?:\.\d+)?[ \t]+([0-9]{3})(?:[ \t]|$)", re.I | re.ASCII)
HEADER = re.compile(r"^([!#$%&'*+.^_`|~0-9A-Za-z-]+):[ \t]*(.*)$", re.ASCII)
CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")
LOGIN = re.compile(r"^https://vercel\.com/(?:login|sso-api)(?:[/?#]|$)", re.I | re.ASCII)
MITIGATION = {"x-vercel-mitigated", "cf-mitigated"}
BLOCKERS = {"x-vercel-challenge-token", "cf-chl-out", "retry-after"}


def valid_header(line: str) -> bool:
    match = HEADER.fullmatch(line)
    return bool(match and not CONTROL.search(match[2]))


def classify_fields(status: str, fields: list[tuple[str, str]], mode: str = "2xx") -> str:
    """Use ordered pairs rather than a dict; duplicate mitigation cannot vanish."""
    if not isinstance(status, str) or not re.fullmatch(r"[0-9]{3}", status) or mode not in {"exact200", "2xx", "preview"}:
        return "INVALID_INPUT"
    auth = login = blocked = proxy_auth = duplicate = False
    locations = 0
    seen = set()
    size = 0
    for name, value in fields:
        if not isinstance(name, str) or not isinstance(value, str) or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name) or not valid_header(f"{name}:{value}"):
            return "INVALID_HEADERS"
        size += len(f"{name}:{value}\r\n".encode("utf-8"))
        if size > MAX_HEADERS:
            return "INVALID_INPUT"
        name, value = name.lower(), value.strip()
        if name in MITIGATION:
            duplicate |= name in seen
            seen.add(name)
            blocked |= value.lower() != "none"
        if name in BLOCKERS:
            blocked = True
        if name == "proxy-authenticate":
            proxy_auth = True
        if name == "www-authenticate":
            auth = True
        if name == "location":
            locations += 1
            if locations > 1:
                return "INVALID_HEADERS"
            login = bool(LOGIN.match(value))
    if status == "402":
        return "QUOTA_BLOCKED"
    if blocked or status == "429":
        return "WAF_BLOCKED"
    if duplicate:
        return "INVALID_HEADERS"
    if proxy_auth:
        return "HTTP_BLOCKED"
    if mode == "preview" and (status in {"401", "403"} or (login and status.startswith("3"))):
        return "AUTH_REJECTED"
    if auth or login:
        return "HTTP_BLOCKED"
    if (mode == "exact200" and status != "200") or (mode != "exact200" and not status.startswith("2")):
        return "HTTP_BLOCKED"
    return "OK"


def classify_preflight(status: str, raw: str, mode: str = "exact200") -> str:
    if not isinstance(status, str) or not re.fullmatch(r"[0-9]{3}", status) or not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_HEADERS or mode not in {"exact200", "2xx", "preview"}:
        return "INVALID_INPUT"
    normalized = raw.replace("\r\n", "\n")
    if not normalized.endswith("\n\n"):
        return "INVALID_HEADERS"
    blocks = normalized[:-2].split("\n\n")
    for block in blocks[:-1]:
        line, *fields = block.split("\n")
        match = STATUS.match(line)
        if not match or CONTROL.search(line) or not all(map(valid_header, fields)):
            return "INVALID_HEADERS"
        code = match[1]
        if not code.startswith("1") and not (code == "200" and "connection established" in line.lower()):
            return "INVALID_HEADERS"
    line, *fields = blocks[-1].split("\n")
    match = STATUS.match(line)
    if not match or match[1] != status or CONTROL.search(line) or "connection established" in line.lower():
        return "INVALID_HEADERS"
    pairs = []
    for field in fields:
        if not valid_header(field):
            return "INVALID_HEADERS"
        name, value = field.split(":", 1)
        pairs.append((name, value))
    return classify_fields(status, pairs, mode)


def read_headers(path: Path) -> str:
    """Open a bounded regular file without following a final-component symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_HEADERS:
            raise ValueError("SCAN_PREFLIGHT_INVALID_HEADERS")
        raw = stream.read(MAX_HEADERS + 1)
        if len(raw) > MAX_HEADERS:
            raise ValueError("SCAN_PREFLIGHT_INVALID_HEADERS")
    return raw.decode("utf-8", errors="strict")
# END SHARED HTTP PREFLIGHT v1


def validate(status: str, raw: bytes) -> bool:
    verdict = classify_preflight(status, raw.decode("utf-8", errors="strict"), "2xx")
    if verdict != "OK":
        raise ValueError(f"NUCLEI_PREFLIGHT_{verdict}")
    return True


ACCESS_PROTECTED_EXIT = 10
ACCESS_LOGIN = re.compile(
    r"^https://[a-z0-9-]{1,63}[.]cloudflareaccess[.]com/cdn-cgi/access/login/[a-z0-9.-]{1,253}(?:[?]|$)"
)


def access_protected(status: str, raw: bytes) -> bool:
    """Keep the existing closed-door state, never a successful scan."""
    try:
        text = raw.decode("utf-8", errors="strict")
        if status != "302" or classify_preflight(status, text, "2xx") != "HTTP_BLOCKED":
            return False
        normalized = text.replace("\r\n", "\n")
        blocks = normalized[:-2].split("\n\n")
        if len(blocks) != 1:
            return False
        pairs = [tuple(line.split(":", 1)) for line in blocks[0].split("\n")[1:]]
        # Access annonce son propre schéma avec la redirection ; tout autre schéma reste bloquant.
        others = [(name, value) for name, value in pairs
                  if not (name.lower() == "www-authenticate" and value.strip().startswith("Cloudflare-Access "))]
        if classify_fields("200", others, "2xx") != "OK":
            return False
        locations = [value.strip() for name, value in pairs if name.lower() == "location"]
        return len(locations) == 1 and ACCESS_LOGIN.match(locations[0]) is not None
    except (ValueError, UnicodeError):
        return False


REDIRECT_ONLY_EXIT = 11
EDGE_BLOCKED_EXIT = 12
OWNED = Path(__file__).resolve().parents[2] / "config/security/public-mail-domains.json"
REDIRECT = re.compile(r"^https://([a-z0-9-]+(?:[.][a-z0-9-]+)+)/[^\s]*$")


def redirect_only(status: str, raw: bytes) -> bool:
    """Apex en simple redirection HTTPS vers un domaine possédé : edge à scanner, pas un blocage."""
    try:
        text = raw.decode("utf-8", errors="strict")
        if status not in {"301", "302", "307", "308"} or classify_preflight(status, text, "2xx") != "HTTP_BLOCKED":
            return False
        blocks = text.replace("\r\n", "\n")[:-2].split("\n\n")
        if len(blocks) != 1:
            return False
        pairs = [tuple(line.split(":", 1)) for line in blocks[0].split("\n")[1:]]
        if classify_fields("200", pairs, "2xx") != "OK":
            return False  # en-têtes WAF, authentification ou login : pas une simple redirection
        locations = [value.strip() for name, value in pairs if name.lower() == "location"]
        target = REDIRECT.match(locations[0]) if len(locations) == 1 else None
        if target is None:
            return False
        domains = [d["name"] for d in json.loads(OWNED.read_text(encoding="utf-8"))["domains"]]
        return any(target[1] == d or target[1].endswith("." + d) for d in domains)
    except (ValueError, UnicodeError, OSError, KeyError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("status")
    parser.add_argument("headers", type=Path)
    args = parser.parse_args()
    try:
        raw = read_headers(args.headers)
        if access_protected(args.status, raw.encode("utf-8")):
            print("NUCLEI_PREFLIGHT_ACCESS_PROTECTED: gated by Cloudflare Access; not scanned")
            return ACCESS_PROTECTED_EXIT
        if redirect_only(args.status, raw.encode("utf-8")):
            print("NUCLEI_PREFLIGHT_REDIRECT_ONLY: owned HTTPS redirect; edge scanned")
            return REDIRECT_ONLY_EXIT
        verdict = classify_preflight(args.status, raw, "2xx")
        if verdict in {"WAF_BLOCKED", "QUOTA_BLOCKED"}:
            print(f"NUCLEI_PREFLIGHT_{verdict}: edge refused the probe; not scanned, coverage INCOMPLETE")
            return EDGE_BLOCKED_EXIT
        if verdict != "OK":
            raise ValueError(f"NUCLEI_PREFLIGHT_{verdict}")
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
