"""Rate SSH, TLS and PQC scan results against the cited crypto standards.

Outputs a fixed vocabulary (check id, severity, standard algorithm names):
never hosts, addresses, certificate subjects or raw scanner text.
"""
from __future__ import annotations

from pathlib import Path
import re

STANDARDS = Path(__file__).resolve().parents[2] / "config/security/ssh-crypto-standards.txt"
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")
CATEGORIES = {"kex": "kex", "key": "hostkey", "enc": "cipher", "mac": "mac"}
ANSSI26 = {"pq-hybrid", "pq-transitional", "ge384", "lt384", "size", "-"}
ROW = re.compile(r"(kex|hostkey|cipher|mac)\s+(\S+)\s+(CRITICAL|HIGH|MEDIUM|LOW|-)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.+)")

# ANSSI notice of 2026-12-18: hybrid ML-KEM exchange on Internet-facing services,
# curves of 384 bits or more and RSA of 3072 bits or more meanwhile.
ANSSI_RSA_BITS, ANSSI_EC_BITS, RSA_FLOOR = 3072, 384, 2048
TLS_HYBRID = {"x25519mlkem768": "pq-transitional", "secp256r1mlkem768": "pq-transitional",
              "secp384r1mlkem1024": "pq-hybrid"}
TLS_CURVE_BITS = {"prime256v1": 256, "secp256r1": 256, "brainpoolp256r1": 256, "x25519": 256,
                  "secp384r1": 384, "brainpoolp384r1": 384, "secp521r1": 521,
                  "brainpoolp512r1": 512, "x448": 448}


def load_standards(path: Path = STANDARDS) -> dict[tuple[str, str], dict]:
    table = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        match = ROW.fullmatch(line.strip())
        if not match or match.group(7) not in ANSSI26 or (match.group(1), match.group(2)) in table:
            raise ValueError(f"invalid standards row {number}")
        category, name, severity, bsi, anssi15, rfc, anssi26, reason = match.groups()
        table[(category, name)] = {"severity": None if severity == "-" else severity, "bsi": bsi,
                                   "anssi15": anssi15, "rfc9142": rfc, "anssi26": anssi26,
                                   "reason": None if reason == "-" else reason}
    return table


def base_name(category: str, name: str) -> str:
    if category == "hostkey":
        return name.removesuffix("-cert-v01@openssh.com")
    if category == "mac":
        return name.replace("-etm@openssh.com", "")
    return name


def rate_ssh(data: object, table: dict[tuple[str, str], dict]) -> dict:
    """ssh-audit --json -> findings; ssh-audit's own verdicts are not used."""
    if not isinstance(data, dict):
        raise ValueError("unexpected ssh-audit report")
    findings, unrated, offered = [], set(), {c: [] for c in CATEGORIES.values()}
    for field, category in CATEGORIES.items():
        items = data.get(field)
        if not isinstance(items, list):
            raise ValueError(f"ssh-audit report without {field}")
        for item in items:
            # ssh-audit 3.x writes "algorithm"; older fixtures use "name".
            name = item.get("algorithm", item.get("name")) if isinstance(item, dict) else item
            if not isinstance(name, str) or not 0 < len(name) <= 200:
                raise ValueError("invalid algorithm name")
            bits = item.get("keysize") if isinstance(item, dict) else None
            rating = table.get((category, base_name(category, name)))
            offered[category].append((name, rating, bits if type(bits) is int else None))
            if rating is None:
                unrated.add(f"{category}:{name}")
            elif rating["severity"]:
                findings.append({"id": "ssh-rejected-algorithm", "severity": rating["severity"],
                                 "category": category, "algorithm": name, "reason": rating["reason"]})
            if category == "hostkey" and bits is not None and name.startswith(("ssh-rsa", "rsa-")) and bits < RSA_FLOOR:
                findings.append({"id": "ssh-rsa-key-too-short", "severity": "CRITICAL",
                                 "category": category, "algorithm": name, "reason": f"RSA {bits} bits"})
    kex = {rating["anssi26"] for _, rating, _ in offered["kex"] if rating}
    if not kex & {"pq-hybrid", "pq-transitional"}:
        findings.append({"id": "ssh-no-pqc-kex", "severity": "HIGH",
                         "reason": "no ML-KEM hybrid key exchange (ANSSI 2026-12)"})
        if "ge384" not in kex:
            findings.append({"id": "ssh-kex-below-anssi", "severity": "MEDIUM",
                             "reason": "no key exchange of 384 bits or more"})
    keys = [(rating["anssi26"] if rating else "-", bits) for _, rating, bits in offered["hostkey"]]
    if keys and not any(level in {"ge384", "pq-hybrid"} or level == "size" and (bits or 0) >= ANSSI_RSA_BITS
                        for level, bits in keys):
        findings.append({"id": "ssh-hostkey-below-anssi", "severity": "MEDIUM",
                         "reason": "no host key of P-384, Ed448 or RSA-3072 and more"})
    findings.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["id"], f.get("algorithm", "")))
    return {"findings": findings, "unrated": sorted(unrated)}


def rate_testssl(rows: list[dict]) -> list[dict]:
    """testssl.sh JSON rows -> ANSSI/baseline checks, decided before text is dropped."""
    text = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("id"), str) and isinstance(row.get("finding"), str):
            text.setdefault(re.sub(r" ?<(?:hostCert)?#[1-9][0-9]?>", "", row["id"]), []).append(row["finding"].lower())
    found = []

    def offered(code: str) -> bool:
        return any(value.startswith("offered") for value in text.get(code, []))

    if any(offered(code) for code in ("SSLv2", "SSLv3", "TLS1", "TLS1_1")):
        found.append(("tls-legacy-protocol", "CRITICAL"))
    if offered("cipherlist_3DES_IDEA"):
        found.append(("tls-64bit-block-cipher", "CRITICAL"))
    if any(re.search(r"\b(sha-?1|md5)\b", value) for value in text.get("cert_signatureAlgorithm", [])):
        found.append(("cert-weak-signature", "CRITICAL"))
    for value in text.get("cert_keySize", []):
        match = re.match(r"(rsa|ec|ecdsa|dsa)\s+(\d+)\s+bits", value)
        if not match:
            continue
        kind, bits = match.group(1), int(match.group(2))
        if kind == "dsa" or kind == "rsa" and bits < RSA_FLOOR:
            found.append(("cert-key-too-short", "CRITICAL"))
        elif bits < (ANSSI_RSA_BITS if kind == "rsa" else ANSSI_EC_BITS):
            found.append(("cert-key-below-anssi", "MEDIUM"))
    if "TLS1_3" in text and not offered("TLS1_3"):
        found.append(("tls13-not-offered", "MEDIUM"))
    groups = " ".join(text.get("FS_ECDHE_curves", [])).split()
    if groups and not any(TLS_CURVE_BITS.get(g, 0) >= ANSSI_EC_BITS or g in TLS_HYBRID for g in groups):
        # pqcscan may still see an ML-KEM hybrid that this testssl release cannot probe.
        found.append(("tls-group-below-anssi", "MEDIUM"))
    return [{"id": code, "severity": level} for code, level in sorted(set(found), key=lambda f: (SEVERITIES.index(f[1]), f[0]))]
