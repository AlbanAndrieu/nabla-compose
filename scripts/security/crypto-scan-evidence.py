#!/usr/bin/env python3
"""Stage private crypto scan evidence; no scan execution or import."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nabla_ops import private_io  # noqa: E402

SCANNERS = ("ssh-audit", "pqcscan-ssh", "pqcscan-tls", "cbomkit-theia", "ssh-key-inventory")
SEGMENTS = {
    "ssh-audit": {"lan-ssh", "wan-ssh"},
    "ssh-key-inventory": {"workstation", "host-public-keys"},
    "pqcscan-ssh": {"lan-ssh", "wan-ssh"},
    "pqcscan-tls": {"wan-edge", "lan-ingress", "origin"},
    "cbomkit-theia": {"image", "directory"},
}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,199}")
HEX = re.compile(r"[0-9a-f]{64}")
LIMIT = 16 * 1024 * 1024
CATALOG = Path(__file__).resolve().parents[2] / "catalog/generated/entities.json"
CATALOG_LIMIT = 8 * 1024 * 1024
CATALOG_REVISION = re.compile(r"sha256:[0-9a-f]{64}\Z")
PQC_TLS = runpy.run_path(str(Path(__file__).with_name("pqc_tls_contract.py")))
TARGET = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}:([0-9]{1,5})")



# Local triage profile, not a normative compliance verdict. Exact names only:
# unknown or ambiguous tokens are counted, never published or silently accepted.
POLICY_REVISION = "nabla-crypto-2026-12-14-v4"
PREVIOUS_POLICY_REVISIONS = {"nabla-crypto-2026-12-07-v2", "nabla-crypto-2026-12-14-v3"}
POLICY_GROUPS = {
    "kex": {
        "FIPS203_HYBRID_OFFER": {"mlkem768x25519-sha256", "x25519mlkem768", "mlkem768nistp256-sha256", "mlkem1024nistp384-sha384"},
        "HYBRID_OTHER_REVIEW": {"sntrup761x25519-sha512", "sntrup761x25519-sha512@openssh.com"},
        "LEGACY_REVIEW": {"diffie-hellman-group1-sha1", "diffie-hellman-group14-sha1",
                          "diffie-hellman-group-exchange-sha1"},
        "CLASSICAL_MIGRATION": {"curve25519-sha256", "curve25519-sha256@libssh.org",
                                "ecdh-sha2-nistp256", "ecdh-sha2-nistp384",
                                "ecdh-sha2-nistp521", "diffie-hellman-group14-sha256",
                                "diffie-hellman-group16-sha512",
                                "diffie-hellman-group18-sha512",
                                "diffie-hellman-group-exchange-sha256"},
    },
    "key": {
        "LEGACY_REVIEW": {"ssh-dss", "ssh-rsa"},
        "CLASSICAL_MIGRATION": {"ssh-ed25519", "rsa-sha2-256", "rsa-sha2-512",
                                "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384",
                                "ecdsa-sha2-nistp521", "sk-ssh-ed25519@openssh.com", "sk-ecdsa-sha2-nistp256@openssh.com"},
        "HYBRID_OTHER_REVIEW": {"ssh-mldsa44-ed25519", "ssh-mldsa44-ed25519@openssh.com", "ssh-mldsa44-ed25519-cert"},
    },
    "enc": {
        "LEGACY_REVIEW": {"3des-cbc", "arcfour", "arcfour128", "arcfour256", "none"},
        "MODE_REVIEW": {"aes128-cbc", "aes192-cbc", "aes256-cbc"},
        "PQ_MARGIN_REVIEW": {"aes128-ctr", "aes128-gcm@openssh.com", "aes192-ctr"},
        "MODERN_INVENTORY": {"aes256-ctr", "aes256-gcm@openssh.com", "chacha20-poly1305@openssh.com"},
    },
    "mac": {
        "LEGACY_REVIEW": {"hmac-md5", "hmac-md5-96", "none"},
        "MAC_CONTEXT_REVIEW": {"hmac-sha1", "hmac-sha1-96", "hmac-sha1-etm@openssh.com"},
        "MODERN_INVENTORY": {"hmac-sha2-256", "hmac-sha2-512",
                             "hmac-sha2-256-etm@openssh.com", "hmac-sha2-512-etm@openssh.com"},
    },
    "hash": {
        "LEGACY_REVIEW": {"md5", "sha1", "sha-1"},
        "HASH_CONTEXT_REVIEW": {"sha256", "sha-256", "sha3-256"},
        "MODERN_INVENTORY": {"sha384", "sha-384", "sha512", "sha-512", "sha3-384", "sha3-512"},
    },
    "kem": {
        "FIPS203_ALGORITHM_INVENTORY": {"ml-kem-512", "ml-kem-768", "ml-kem-1024"},
    },
    "symmetric": {
        "LEGACY_REVIEW": {"des", "3des", "triple-des", "rc4", "arcfour"},
        "MODE_REVIEW": {"aes-128-cbc", "aes-192-cbc", "aes-256-cbc"},
        "PQ_MARGIN_REVIEW": {"aes-128", "aes-192", "aes-128-gcm", "aes-192-gcm"},
        "MODERN_INVENTORY": {"aes-256", "aes-256-gcm", "chacha20-poly1305"},
    },
    "kdf": {
        "KDF_PARAMETERS_REVIEW": {"argon2id", "argon2i", "scrypt", "pbkdf2", "hkdf", "bcrypt",
                                  "pbkdf2-hmac-sha256", "pbkdf2-hmac-sha512"},
    },
    "protocol": {
        "LEGACY_REVIEW": {"ssl:2.0", "ssl:3.0", "tls:1.0", "tls:1.1", "ssh:1.0"},
        "PROTOCOL_CONTEXT_REVIEW": {"tls:1.2", "tls:1.3", "ssh:2.0", "dtls:1.2", "dtls:1.3"},
    },
    "signature": {
        "CLASSICAL_MIGRATION": {"rsa", "ecdsa", "ed25519", "rsassa-pkcs1-v1_5", "rsassa-pss"},
        "FIPS204_ALGORITHM_INVENTORY": {"ml-dsa-44", "ml-dsa-65", "ml-dsa-87"},
        "FIPS205_ALGORITHM_INVENTORY": {
            f"slh-dsa-{family}-{strength}{variant}"
            for family in ("sha2", "shake") for strength in (128, 192, 256)
            for variant in ("s", "f")
        },
    },
}
POLICY_CLASSES = {
    "UNKNOWN_REVIEW", "KEY_BELOW_TARGET", "CERTIFICATE_INVENTORY",
    "CERTIFICATE_EXPIRED_REVIEW", "CERTIFICATE_NOT_YET_VALID_REVIEW",
    "CERTIFICATE_EXPIRING_REVIEW", "PQC_NO_GROUP_OFFER_REVIEW",
    "PQC_HYBRID_NOT_INDICATED_REVIEW",
} | {
    group for groups in POLICY_GROUPS.values() for group in groups
}


def classify(role: str, name: str) -> str:
    for group, names in POLICY_GROUPS.get(role, {}).items():
        if name.lower() in names:
            return group
    return "UNKNOWN_REVIEW"


def policy_projection(scanner: str, data: object, *,
                      observed_at: datetime | None = None,
                      expected_target: str | None = None) -> dict:
    """Only count explicit algorithm fields; never echo source strings."""
    counts: dict[str, int] = {}
    seen: set[tuple[str, str]] = set()
    missing = 0

    def add(role: str, name: object) -> None:
        nonlocal missing
        if not isinstance(name, str) or not 0 < len(name) <= 200:
            missing += 1
            return
        identity = (role, name.lower())
        if identity in seen:
            return
        seen.add(identity)
        group = classify(role, name)
        counts[group] = counts.get(group, 0) + 1

    basis = "UNVALIDATED_FORMAT"
    if scanner == "ssh-audit" and isinstance(data, dict):
        basis = "SSH_ADVERTISED_ONLY"
        for field in ("kex", "key", "enc", "mac"):
            items = data.get(field)
            if not isinstance(items, list):
                missing += 1
                continue
            for item in items:
                add(field, item.get("name") if isinstance(item, dict) else item)
    elif scanner == "ssh-key-inventory" and isinstance(data, dict):
        basis = "SSH_PUBLIC_FILES_ONLY"
        counts = key_inventory_counts(data)
    elif scanner == "cbomkit-theia" and isinstance(data, dict):
        basis = "CBOM_DECLARED_ONLY"
        # Traverse only the native CycloneDX component hierarchy. Do not recurse
        # through arbitrary metadata or related key material.
        pending: list[tuple[object, int]] = []
        components = data.get("components", [])
        if not isinstance(components, list):
            missing += 1
        else:
            pending.extend((item, 0) for item in components)
        metadata = data.get("metadata")
        if isinstance(metadata, dict) and "component" in metadata:
            pending.append((metadata["component"], 0))
        visited = 0
        assets = 0

        def increment(group: str) -> None:
            counts[group] = counts.get(group, 0) + 1

        while pending:
            if len(pending) + visited > 20000:
                raise ValueError("CBOM component budget exceeded")
            item, depth = pending.pop()
            visited += 1
            if depth > 64:
                raise ValueError("CBOM component depth exceeded")
            if not isinstance(item, dict):
                missing += 1
                continue
            children = item.get("components", [])
            if not isinstance(children, list):
                missing += 1
            else:
                pending.extend((child, depth + 1) for child in children)
            if item.get("type") != "cryptographic-asset":
                continue
            assets += 1
            props = item.get("cryptoProperties")
            if not isinstance(props, dict):
                missing += 1
                continue
            kind = props.get("assetType")
            if kind == "algorithm":
                algorithm = props.get("algorithmProperties")
                primitive = algorithm.get("primitive") if isinstance(algorithm, dict) else None
                if not isinstance(primitive, str):
                    missing += 1
                role = {"hash": "hash", "kem": "kem", "signature": "signature",
                        "key-agree": "kex", "mac": "mac", "block-cipher": "symmetric",
                        "stream-cipher": "symmetric", "ae": "symmetric", "kdf": "kdf"}.get(
                            primitive if isinstance(primitive, str) else "", "unknown")
                add(role, item.get("name"))
            elif kind == "protocol":
                protocol = props.get("protocolProperties")
                if not isinstance(protocol, dict):
                    missing += 1
                    continue
                name, version = protocol.get("type"), protocol.get("version")
                if not isinstance(name, str) or not isinstance(version, str):
                    missing += 1
                    continue
                add("protocol", f"{name}:{version}")
            elif kind == "certificate":
                increment("CERTIFICATE_INVENTORY")
                certificate = props.get("certificateProperties")
                try:
                    if not isinstance(certificate, dict):
                        raise ValueError("certificate metadata missing")
                    start, end = (datetime.fromisoformat(certificate[key].replace("Z", "+00:00"))
                                  for key in ("notValidBefore", "notValidAfter"))
                    if start.tzinfo is None or end.tzinfo is None or start >= end:
                        raise ValueError("invalid validity")
                    if observed_at is not None:
                        if observed_at < start:
                            increment("CERTIFICATE_NOT_YET_VALID_REVIEW")
                        elif observed_at >= end:
                            increment("CERTIFICATE_EXPIRED_REVIEW")
                        elif end - observed_at <= timedelta(days=30):
                            increment("CERTIFICATE_EXPIRING_REVIEW")
                except (ValueError, KeyError, TypeError, AttributeError):
                    missing += 1
            elif kind != "related-crypto-material":
                missing += 1
            # Never include names, values, identifiers or fingerprints of key material.
        if not assets:
            missing += 1
    elif scanner == "pqcscan-tls" and expected_target is not None:
        match = TARGET.fullmatch(expected_target)
        if not match or not 1 <= int(match.group(1)) <= 65535:
            raise ValueError("invalid expected TLS target")
        rows = PQC_TLS["project"](data, (expected_target,))
        if len(rows) != 1 or rows[0]["status"] != PQC_TLS["OBSERVED"]:
            raise ValueError("missing or failed TLS target")
        row = rows[0]
        basis = "PQC_TLS_ADVERTISED_ONLY"
        if row["hybrid_algos"]:
            counts["FIPS203_HYBRID_OFFER"] = len(row["hybrid_algos"])
        else:
            counts["PQC_HYBRID_NOT_INDICATED_REVIEW"] = 1
        if row["pqc_algos"]:
            counts["FIPS203_ALGORITHM_INVENTORY"] = len(row["pqc_algos"])
        if not row["pqc_supported"]:
            counts["PQC_NO_GROUP_OFFER_REVIEW"] = 1
    # Other pqcscan versions/SSH or unbound TLS remain unvalidated.
    return {"revision": POLICY_REVISION, "basis": basis,
            "counts": counts, "missing_or_invalid_fields": missing,
            "negotiation_verified": False, "compliance_verified": False}


def key_inventory_counts(data: dict) -> dict:
    """Recompute classification from public metadata, never copy fingerprints."""
    if (data.get("schema") != "nabla.ssh-public-inventory.v1"
            or data.get("scope") != "current-user-and-host-public-files"
            or data.get("status") != "OBSERVED_NOT_CERTIFIED" or data.get("errors") != 0
            or data.get("authorization_verified") is not False
            or data.get("negotiation_verified") is not False
            or not isinstance(data.get("keys"), list) or not 1 <= len(data["keys"]) <= 4096):
        raise ValueError("incomplete public key inventory")
    counts: dict[str, int] = {}
    classical = {"RSA", "RSA-CERT", "DSA", "DSA-CERT", "ED25519", "ECDSA",
                 "ED25519-SK", "ECDSA-SK", "ED25519-CERT", "ECDSA-CERT",
                 "ED25519-SK-CERT", "ECDSA-SK-CERT"}
    for row in data["keys"]:
        if (not isinstance(row, dict) or type(row.get("bits")) is not int
                or not 0 < row["bits"] <= 65536 or not isinstance(row.get("algorithm"), str)
                or row.get("scope") not in {"user_public", "user_authorized", "host_public"}):
            raise ValueError("invalid public key metadata")
        kind, bits = row["algorithm"], row["bits"]
        group = ("LEGACY_REVIEW" if kind in {"DSA", "DSA-CERT"} or
                 kind in {"RSA", "RSA-CERT"} and bits < 2048 else
                 "KEY_BELOW_TARGET" if kind in {"RSA", "RSA-CERT"} and bits < 3072 else
                 "CLASSICAL_MIGRATION" if kind in classical else "UNKNOWN_REVIEW")
        counts[group] = counts.get(group, 0) + 1
    return counts


def valid_policy(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    counts = value.get("counts")
    return (value.get("revision") in {POLICY_REVISION, *PREVIOUS_POLICY_REVISIONS}
            and value.get("basis") in {"SSH_ADVERTISED_ONLY", "CBOM_DECLARED_ONLY",
                                       "UNVALIDATED_FORMAT", "SSH_PUBLIC_FILES_ONLY",
                                       "PQC_TLS_ADVERTISED_ONLY"}
            and isinstance(counts, dict)
            and all(k in POLICY_CLASSES and type(v) is int and 0 < v <= 100000
                    for k, v in counts.items())
            and type(value.get("missing_or_invalid_fields")) is int
            and 0 <= value["missing_or_invalid_fields"] <= 100000
            and value.get("negotiation_verified") is False
            and value.get("compliance_verified") is False)


def load_catalog(path: Path = CATALOG) -> dict:
    """Bind staged evidence to an immutable Backstage V2 catalog revision.

    This proves file integrity and catalog membership, not live deployment,
    ownership approval, scan provenance or cryptographic safety.
    """
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= CATALOG_LIMIT:
        raise ValueError("invalid V2 catalog file")
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("schemaVersion") != 2
            or data.get("model") != "backstage"
            or not isinstance(data.get("entities"), list)
            or not data["entities"]):
        raise ValueError("missing Backstage V2 contract")
    revision = data.get("catalogRevision")
    if not isinstance(revision, str) or not CATALOG_REVISION.fullmatch(revision):
        raise ValueError("invalid catalog revision")
    refs: set[str] = set()
    active: set[str] = set()
    for item in data["entities"]:
        if not isinstance(item, dict):
            raise ValueError("malformed catalog entity")
        ref = item.get("entityRef")
        if not isinstance(ref, str) or not ref or ref in refs:
            raise ValueError("ambiguous catalog entity")
        refs.add(ref)
        labels = (item.get("metadata") or {}).get("labels") or {}
        if not isinstance(labels, dict):
            raise ValueError("invalid catalog labels")
        if (item.get("kind") in {"Component", "Resource", "API"}
                and labels.get("albandrieu.com/operational-state", "active") == "active"):
            active.add(ref)
    canonical = json.dumps(sorted(data["entities"], key=lambda row: row["entityRef"]),
                           sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest() != revision:
        raise ValueError("catalog digest mismatch")
    return {"revision": revision, "active_refs": active}


def private_dir(path: Path) -> None:
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077):
        raise ValueError("private owned directory required")


def read_private(path: Path, limit: int = LIMIT, *, allow_empty: bool = False) -> bytes:
    private_dir(path.parent)
    data = private_io.read_private_bytes(path, limit)
    if not allow_empty and not data:
        raise ValueError("unsafe report")
    return data


def write_private(path: Path, value: dict) -> None:
    private_dir(path.parent)
    fd, name = tempfile.mkstemp(prefix=".crypto-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def shape(scanner: str, data: object) -> str:
    """Coarse envelope checks only, not upstream schema validation."""
    if scanner == "cbomkit-theia":
        if (isinstance(data, dict) and data.get("bomFormat") == "CycloneDX"
                and data.get("specVersion") in {"1.6", "1.7"}
                and (isinstance(data.get("components"), list)
                     or isinstance(data.get("metadata"), dict)
                     and isinstance(data["metadata"].get("component"), dict))):
            return "CBOM_ENVELOPE_ONLY"
    elif scanner == "ssh-key-inventory":
        if isinstance(data, dict):
            key_inventory_counts(data)
            return "SSH_PUBLIC_METADATA_ONLY"
    elif scanner == "ssh-audit":
        if isinstance(data, dict) and isinstance(data.get("kex"), list) and data["kex"]:
            return "SSH_KEX_LIST_PRESENT"
    elif scanner in SCANNERS and isinstance(data, (dict, list)) and data:
        return "PQC_JSON_UNVALIDATED"
    raise ValueError("unexpected scanner report")


def identity(scanner: str, entity: str, segment: str) -> str:
    key = hashlib.sha256(f"{scanner}|{entity}|{segment}".encode()).hexdigest()
    return f"{scanner}-{key}.json"


def stage(scanner: str, raw: Path, directory: Path, *, entity: str,
          revision: str, segment: str, version: str, exit_code: int,
          observed_at: str, catalog: dict | None = None,
          expected_target: str | None = None) -> dict:
    private_dir(directory)
    source = catalog if catalog is not None else load_catalog()
    if revision != source["revision"] or entity not in source["active_refs"]:
        raise ValueError("unbound catalog revision or inactive entity")
    if (scanner not in SCANNERS or segment not in SEGMENTS[scanner]
            or any(not TOKEN.fullmatch(x) for x in (entity, revision, version))
            or not entity.startswith(("component:", "resource:", "api:", "system:"))):
        raise ValueError("invalid scope metadata")
    if expected_target is not None and (scanner != "pqcscan-tls" or version != PQC_TLS["VERSION"]):
        raise ValueError("expected target requires pinned TLS scanner version")
    stamp = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if stamp.tzinfo is None or not timedelta(0) <= now - stamp <= timedelta(days=8):
        raise ValueError("invalid observation time")
    if type(exit_code) is not int or not 0 <= exit_code <= 255:
        raise ValueError("invalid exit code")
    # A failed run supersedes earlier evidence even without a raw report.
    try:
        data = read_private(raw, allow_empty=True)
    except FileNotFoundError:
        data = None
    projection = policy_projection(scanner, None)
    if not data:
        envelope = "NO_REPORT"
    else:
        try:
            parsed = json.loads(data)
            envelope = shape(scanner, parsed)
            projection = policy_projection(scanner, parsed, observed_at=stamp,
                                           expected_target=expected_target)
        except (ValueError, UnicodeError, RecursionError):
            envelope = "INVALID_JSON_OR_ENVELOPE"
    status = ("STAGED_NOT_VALIDATED" if exit_code == 0
              and envelope not in {"INVALID_JSON_OR_ENVELOPE", "NO_REPORT"} else "INCOMPLETE")
    receipt = {"schema": "nabla.crypto-evidence.v1", "scanner": scanner,
               "entityRef": entity, "catalogRevision": revision, "segment": segment,
               "version": version, "observed_at": stamp.isoformat(),
               "sha256": hashlib.sha256(data).hexdigest() if data is not None else None,
               "exit_code": exit_code,
               "status": status, "format_check": envelope,
               "policy": projection,
               "findings": None, "scan_validated": False}
    path = directory / identity(scanner, entity, segment)
    if path.exists() or path.is_symlink():
        previous = json.loads(read_private(path, 8192))
        old = datetime.fromisoformat(previous["observed_at"])
        if old.tzinfo is None or old > stamp:
            raise ValueError("older observation cannot supersede newer receipt")
    write_private(path, receipt)
    return receipt


def summarize(directory: Path, now: datetime, catalog: dict | None = None) -> dict:
    source = catalog if catalog is not None else load_catalog()
    rows = {name: {"staged": 0, "incomplete": 0, "stale": 0,
                   "catalog_drift": 0, "entity_unbound": 0} for name in SCANNERS}
    segment_rows = {(name, segment): dict(counts) for name, counts in rows.items()
                    for segment in SEGMENTS[name]}
    invalid = 0
    policy_counts: dict[str, int] = {}
    policy_receipts = 0
    incomplete_review: dict[str, int] = {}
    if directory.exists() or directory.is_symlink():
        private_dir(directory)
        paths = sorted(directory.glob("*.json"))
        if len(paths) > 1024:
            raise ValueError("too many receipts")
        for path in paths:
            try:
                item = json.loads(read_private(path, 8192))
                scanner = item["scanner"]
                if (item["schema"] != "nabla.crypto-evidence.v1"
                        or scanner not in rows
                        or not (isinstance(item["sha256"], str) and HEX.fullmatch(item["sha256"])
                                or item["sha256"] is None and item["status"] == "INCOMPLETE"
                                and item["format_check"] == "NO_REPORT")
                        or item["segment"] not in SEGMENTS[scanner]
                        or not all(TOKEN.fullmatch(item[k]) for k in ("entityRef", "catalogRevision", "version"))
                        or item["scan_validated"] is not False or item["findings"] is not None
                        or item["status"] not in {"STAGED_NOT_VALIDATED", "INCOMPLETE"}
                        or type(item["exit_code"]) is not int
                        or not 0 <= item["exit_code"] <= 255
                        or path.name != identity(scanner, item["entityRef"], item["segment"])):
                    raise ValueError("invalid receipt")
                policy = item.get("policy")
                if policy is not None and not valid_policy(policy):
                    raise ValueError("invalid policy projection")
                if item["catalogRevision"] != source["revision"]:
                    rows[scanner]["catalog_drift"] += 1
                    segment_rows[(scanner, item["segment"])]["catalog_drift"] += 1
                    continue
                if item["entityRef"] not in source["active_refs"]:
                    rows[scanner]["entity_unbound"] += 1
                    segment_rows[(scanner, item["segment"])]["entity_unbound"] += 1
                    continue
                stamp = datetime.fromisoformat(item["observed_at"])
                if stamp.tzinfo is None or not timedelta(0) <= now - stamp <= timedelta(days=8):
                    rows[scanner]["stale"] += 1
                    segment_rows[(scanner, item["segment"])]["stale"] += 1
                elif item["status"] == "INCOMPLETE" or item["exit_code"] != 0:
                    rows[scanner]["incomplete"] += 1
                    segment_rows[(scanner, item["segment"])]["incomplete"] += 1
                    # A non-zero ssh-audit exit may be a policy warning/failure.
                    # Retain known adverse offers separately; not verified coverage.
                    if (policy is not None and policy["revision"] == POLICY_REVISION
                            and policy["basis"] == "SSH_ADVERTISED_ONLY"):
                        for group in ("LEGACY_REVIEW", "MODE_REVIEW", "UNKNOWN_REVIEW"):
                            if group in policy["counts"]:
                                incomplete_review[group] = (
                                    incomplete_review.get(group, 0) + policy["counts"][group])
                else:
                    rows[scanner]["staged"] += 1
                    segment_rows[(scanner, item["segment"])]["staged"] += 1
                    if (policy is not None and policy["revision"] == POLICY_REVISION
                            and policy["basis"] != "UNVALIDATED_FORMAT"):
                        policy_receipts += 1
                        for group, count in policy["counts"].items():
                            policy_counts[group] = policy_counts.get(group, 0) + count
            except (OSError, ValueError, TypeError, KeyError):
                invalid += 1
    def coverage(counts: dict) -> str:
        return ("INVALID_EVIDENCE" if invalid else
                "CATALOG_DRIFT" if counts["catalog_drift"] else
                "ENTITY_UNBOUND" if counts["entity_unbound"] else
                "INCOMPLETE" if counts["incomplete"] else
                "STALE_OR_MISSING_REPORT" if counts["stale"] else
                "STAGED_NOT_VALIDATED" if counts["staged"] else "NOT_RUN")

    return {"schema": "nabla.crypto-status.v1", "generated_at": now.isoformat(),
            "catalogRevision": source["revision"], "runtime_binding_verified": False,
            "scope": "operator-staged receipts only; no runtime or policy attestation",
            "findings": None, "scan_validated": False, "invalid_receipts": invalid,
            "policy": {"revision": POLICY_REVISION, "eligible_receipts": policy_receipts,
                       "counts": policy_counts if not invalid and policy_receipts else None,
                       "incomplete_review_counts": incomplete_review if not invalid and incomplete_review else None,
                       "compliance_verified": False},
            "controls": [{"id": name, **counts, "coverage": coverage(counts)}
                         for name, counts in rows.items()],
            "segments": [{"id": name, "segment": segment, **counts,
                          "coverage": coverage(counts)}
                         for (name, segment), counts in sorted(segment_rows.items())]}



def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stage", choices=SCANNERS)
    mode.add_argument("--report", action="store_true")
    parser.add_argument("--evidence-dir", required=True, type=Path)
    parser.add_argument("--catalog", type=Path, default=CATALOG,
                        help="Backstage V2 entities.json from the same authorized checkout")
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--entity-ref")
    parser.add_argument("--catalog-revision")
    parser.add_argument("--segment")
    parser.add_argument("--version")
    parser.add_argument("--exit-code", type=int)
    parser.add_argument("--observed-at")
    parser.add_argument("--expected-target", help="exact operator-approved host:port for pinned PQC TLS evidence")
    args = parser.parse_args()
    catalog = load_catalog(args.catalog)
    if args.report:
        print(json.dumps(summarize(args.evidence_dir, datetime.now(timezone.utc),
                                   catalog=catalog)))
        return 0
    required = (args.raw, args.entity_ref, args.catalog_revision, args.segment,
                args.version, args.exit_code, args.observed_at)
    if any(value is None for value in required):
        parser.error("--stage requires report and observation metadata")
    receipt = stage(args.stage, args.raw, args.evidence_dir, entity=args.entity_ref,
                    revision=args.catalog_revision, segment=args.segment, version=args.version,
                    exit_code=args.exit_code, observed_at=args.observed_at, catalog=catalog,
                    expected_target=args.expected_target)
    print(receipt["status"])
    return 3 if receipt["status"] == "INCOMPLETE" else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("CRYPTO_EVIDENCE_REJECTED") from None
