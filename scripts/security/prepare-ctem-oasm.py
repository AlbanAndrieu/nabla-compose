#!/usr/bin/env python3
"""Offline, value-blind OASM reuse preflight. Never connects, renders or deploys."""

import argparse
import datetime as dt
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "config/security/ctem/oasm-readiness.example.json"
SOURCE_REVISION = "d7c6091e081272ba3a22aa66d8d56326b76c096a"
COMPOSE_REVISION = "56dc2c657743200363b65cf2168ae4f91d0a953c"
MAX_AGE = dt.timedelta(hours=48)
MAX_BYTES = 16384

# Conservative proposed screening floors, NOT measured requirements or allocations.
# The shared cluster must preserve its existing workload even during backups.
FLOORS = {
    "truenas": {
        "observation_hours": 24,
        "min_available_mib": 4096,
        "min_idle_millicores": 1000,
        "free_data_mib": 10240,
    },
    "postgres": {"spare_connections": 50},
    "redis": {"spare_mib": 64},
    "garage": {},
    "control_plane": {},
    "workstation": {"isolated_vm_available_mib": 2048},
}
ATTESTATIONS = {
    "truenas": ("includes_backup_peak", "existing_workload_preserved"),
    "postgres": (
        "dedicated_db_and_role", "extensions_verified", "tls_ca_hostname_verified",
        "migration_and_restore_tested", "negative_cross_db_access_tested",
    ),
    "redis": (
        "dedicated_acl_identity", "all_key_families_isolated",
        "tls_ca_hostname_verified", "noeviction", "bullmq_load_tested",
    ),
    "garage": (
        "all_fixed_buckets_exclusive", "limited_service_key",
        "tls_ca_hostname_verified", "put_get_delete_presign_tested",
        "cors_policy_behavior_tested", "unsigned_private_read_denied",
        "anonymous_public_buckets_not_reachable_from_untrusted_networks",
        "sigv4_proxy_host_path_tested",
    ),
    "control_plane": (
        "image_digests_reviewed", "private_console_and_grpc",
        "persistent_audit_archive", "proxy_and_health_verified",
        "scope_approved_no_auto_scan",
        "no_external_exports", "control_plane_measured",
        "continuity_without_workstation",
    ),
    "workstation": (
        "isolated_docker_engine", "vm_and_child_container_limits_tested",
        "private_authenticated_encrypted_grpc", "unauthorized_join_denied",
        "connectors_cannot_access_production", "one_job_measured",
    ),
}
# Source review at SOURCE_REVISION: TypeORM's parseRedisUrl discards username
# and scheme. A rediss URL or an ACL user alone is not evidence that every
# client honors them. Do NOT clear this with a self-asserted JSON boolean.
SOURCE_BLOCKERS = {"redis": ("UPSTREAM_REDIS_CACHE_DROPS_ACL_USER_AND_TLS",)}
SECTIONS = tuple(FLOORS)
CORE_SECTIONS = tuple(x for x in SECTIONS if x != "workstation")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def read_evidence(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("evidence too large")
    return json.loads(raw, object_pairs_hook=unique_object)


def validate(evidence):
    keys = {"schema_version", "source_revision", "compose_revision", "observed_at", *SECTIONS}
    if not isinstance(evidence, dict) or set(evidence) != keys:
        raise ValueError("unexpected evidence fields")
    if type(evidence["schema_version"]) is not int or evidence["schema_version"] != 1:
        raise ValueError("unsupported schema")
    if (evidence["source_revision"] != SOURCE_REVISION
            or evidence["compose_revision"] != COMPOSE_REVISION):
        raise ValueError("unreviewed upstream revision")
    observed = evidence["observed_at"]
    if observed is not None:
        if not isinstance(observed, str):
            raise ValueError("invalid timestamp")
        timestamp = dt.datetime.strptime(observed, "%Y-%m-%dT%H:%M:%SZ")
        if timestamp.strftime("%Y-%m-%dT%H:%M:%SZ") != observed:
            raise ValueError("invalid timestamp")
    for section in SECTIONS:
        fields = evidence[section]
        expected = set(FLOORS[section]) | set(ATTESTATIONS[section])
        if not isinstance(fields, dict) or set(fields) != expected:
            raise ValueError("unexpected section fields")
        for key in FLOORS[section]:
            value = fields[key]
            if value is not None and (type(value) is not int or not 0 <= value <= 2**53):
                raise ValueError("invalid measurement")
        for key in ATTESTATIONS[section]:
            value = fields[key]
            if value is not None and type(value) is not bool:
                raise ValueError("invalid attestation")


def assess(evidence, now):
    validate(evidence)
    observed = evidence["observed_at"]
    age = (now - dt.datetime.strptime(observed, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=dt.timezone.utc)) if observed else None
    freshness = "NOT_RUN" if age is None else (
        "FRESH" if dt.timedelta(0) <= age <= MAX_AGE else "STALE_OR_FUTURE"
    )
    sections = {}
    for section in SECTIONS:
        blocked = list(SOURCE_BLOCKERS.get(section, ()))
        missing = []
        if freshness != "FRESH":
            missing.append("fresh_observation")
        for key, floor in FLOORS[section].items():
            value = evidence[section][key]
            if value is None:
                missing.append(key)
            elif value < floor:
                blocked.append(key)
        for key in ATTESTATIONS[section]:
            value = evidence[section][key]
            if value is None:
                missing.append(key)
            elif not value:
                blocked.append(key)
        status = "BLOCKED" if blocked else ("NOT_RUN" if missing else "EVIDENCE_REVIEWABLE")
        sections[section] = {"status": status, "blocked": blocked, "missing": missing}
    core_reviewable = all(sections[s]["status"] == "EVIDENCE_REVIEWABLE" for s in CORE_SECTIONS)
    worker_reviewable = sections["workstation"]["status"] == "EVIDENCE_REVIEWABLE"
    # This result is an operator-supplied planning receipt, never authorization.
    # Workstation evidence is deliberately NOT a prerequisite for the control plane.
    return {
        "schema_version": 1,
        "status": "EVIDENCE_REVIEWABLE" if core_reviewable else "BLOCKED",
        "evidence_freshness": freshness,
        "sections": sections,
        "additional_worker": (
            "EVIDENCE_REVIEWABLE" if core_reviewable and worker_reviewable else "DEFERRED"
        ),
        "existing_ctem": "KEEP_UNCHANGED",
        "deployment_authorized": False,
        "runtime": "NOT_RUN",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="validate blank tracked template only")
    mode.add_argument("--plan", type=Path, help="evaluate an explicit redacted evidence file")
    args = parser.parse_args()
    try:
        evidence = read_evidence(TEMPLATE if args.check else args.plan)
        result = assess(evidence, dt.datetime.now(dt.timezone.utc))
        if args.check:
            if (evidence["observed_at"] is not None
                    or any(v is not None for s in SECTIONS for v in evidence[s].values())
                    or result["deployment_authorized"]):
                raise ValueError("tracked template must contain no observations")
            print(json.dumps({"status": "CONTRACT_OK", "runtime": "NOT_RUN"}))
            return 0
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "EVIDENCE_REVIEWABLE" else 2
    except (OSError, ValueError, UnicodeError, RecursionError):
        # Never echo supplied field names/values, URLs, OS errors or file paths.
        print("OASM preflight: invalid or unreadable evidence", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
