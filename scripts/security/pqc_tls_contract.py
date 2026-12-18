"""Validate the pinned pqcscan 0.8.0 TLS report and its safe projection."""
from __future__ import annotations

# Upstream support/tls_groups.json, tag 0.8.0. No unknown algorithm is
# silently accepted; a scanner upgrade requires review of this contract.
HYBRID = frozenset({"X25519MLKEM768", "SECP256R1MLKEM768", "SECP384R1MLKEM1024"})
PQC = frozenset({"MLKEM512", "MLKEM768", "MLKEM1024"})
VERSION = "0.8.0"
OBSERVED = "OBSERVED_NOT_CERTIFIED"


def groups(values: object, allowed: frozenset[str]) -> list[str]:
    if (not isinstance(values, list) or len(values) > len(allowed)
            or any(not isinstance(value, str) or value not in allowed for value in values)
            or len(set(values)) != len(values)):
        raise ValueError("invalid PQC groups")
    return sorted(values)


def support(value: object, hybrid: object, pqc: object) -> dict:
    hybrid_names, pqc_names = groups(hybrid, HYBRID), groups(pqc, PQC)
    if type(value) is not bool or value != bool(hybrid_names or pqc_names):
        raise ValueError("inconsistent PQC support")
    # ANSSI notice of 2026-12-18: a hybrid ML-KEM exchange is expected as soon as
    # possible on Internet-facing services; on a 256-bit curve it is only accepted
    # transitionally, and pure ML-KEM without a classical half is not hybrid.
    anssi = ("pq-hybrid" if "SECP384R1MLKEM1024" in hybrid_names
             else "pq-transitional" if hybrid_names else "missing")
    return {"pqc_supported": value, "hybrid_algos": hybrid_names, "pqc_algos": pqc_names,
            "anssi": anssi, "severity": "info" if hybrid_names else "high"}


def target_once(target: object, expected: set[str], seen: set[str]) -> None:
    if not isinstance(target, str) or target not in expected or target in seen:
        raise ValueError("unexpected or duplicate TLS target")
    seen.add(target)


def project(raw: object, targets: tuple[str, ...]) -> list[dict]:
    expected, seen = set(targets), set()
    if (not isinstance(raw, dict) or raw.get("version") != VERSION
            or raw.get("scan_type") != "Tls" or not isinstance(raw.get("results"), list)
            or len(raw["results"]) > len(expected)):
        raise ValueError("invalid PQC envelope")
    rows = []
    for result in raw["results"]:
        tls = result.get("Tls") if isinstance(result, dict) else None
        if not isinstance(tls, dict) or not isinstance(tls.get("targetspec"), dict) or "error" not in tls:
            raise ValueError("invalid PQC row")
        spec = tls["targetspec"]
        if not isinstance(spec.get("host"), str) or type(spec.get("port")) is not int:
            raise ValueError("invalid TLS target")
        target = f"{spec['host']}:{spec['port']}"
        target_once(target, expected, seen)
        if tls["error"] is not None:
            if not isinstance(tls["error"], str) or not tls["error"]:
                raise ValueError("invalid PQC error")
            rows.append({"target": target, "status": "CONNECT_ERROR"})
        else:
            rows.append({"target": target, "status": OBSERVED, **support(
                tls.get("pqc_supported"), tls.get("hybrid_algos"), tls.get("pqc_algos"))})
    return sorted(rows, key=lambda row: row["target"])


def validate_complete(report: object, targets: tuple[str, ...], run_ref: str) -> None:
    """Revalidate the minimized companion report before consuming a TLS bundle."""
    expected, seen = set(targets), set()
    if (not isinstance(report, dict) or set(report) != {"scan_run_ref", "status", "results"}
            or report["scan_run_ref"] != run_ref or report["status"] != OBSERVED
            or not isinstance(report["results"], list) or len(report["results"]) != len(expected)):
        raise ValueError("incomplete or unbound PQC evidence")
    for row in report["results"]:
        if (not isinstance(row, dict) or row.get("status") != OBSERVED
                or set(row) != {"target", "status", "pqc_supported", "hybrid_algos", "pqc_algos", "anssi", "severity"}):
            raise ValueError("invalid projected PQC row")
        target_once(row["target"], expected, seen)
        data = support(row["pqc_supported"], row["hybrid_algos"], row["pqc_algos"])
        if (row["severity"], row["anssi"]) != (data["severity"], data["anssi"]):
            raise ValueError("invalid PQC severity")
    if seen != expected:
        raise ValueError("incomplete PQC coverage")
