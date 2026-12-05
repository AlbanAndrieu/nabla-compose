#!/usr/bin/env python3
"""Plan TrueNAS App lifecycle order from the generated Nabla service topology."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SERVICES = ROOT / "catalog/generated/operator-inventory.json"
DEFAULT_TOPOLOGY = ROOT / "catalog/generated/operator-inventory.json"

TARGET_BEFORE_SOURCE = {
    "dependsOn",
    "consumesApi",
    "storesIn",
    "authenticatesVia",
    "routesTo",
}
SOURCE_BEFORE_TARGET = {"providesApi"}

# Declarative lifecycle metadata from the generated catalog is authoritative.
# These app-specific entries are compatibility fallbacks for legacy/runtime-only
# Apps while their topology ownership is migrated. They are deliberately kept
# small and visible in lifecycle_phase_by_app.source.
FALLBACK_APP_POLICIES: dict[str, tuple[str, int]] = {
    "docker-socket-proxy": ("bootstrap-runtime", 0),
    "adguard-home": ("foundation", 10),
    "pihole": ("foundation", 10),
    "traefik": ("foundation", 10),
    "vaultwarden": ("foundation", 10),
    "postgres": ("primary-data", 20),
    "mongo": ("primary-data", 20),
    "influxdb": ("primary-data", 20),
    "redis": ("primary-data", 20),
    "kafka": ("primary-data", 20),
    "sentry-clickhouse": ("secondary-data", 30),
    "clickhouse": ("secondary-data", 30),
    "opensearch": ("secondary-data", 30),
    "minio": ("secondary-data", 30),
    "garage": ("secondary-data", 30),
}
DATABASE_KINDS = {
    "database",
    "cache",
    "message-broker",
    "queue",
    "key-value-store",
}
SECONDARY_DATA_KINDS = {
    "search",
    "object-storage",
    "analytics",
    "metrics-storage",
    "log-storage",
    "time-series-database",
}
NETWORK_CATEGORIES = {"network", "infrastructure"}
PLATFORM_CATEGORIES = {"observability", "security", "operations", "automation"}
DEFAULT_PRIORITY = 50
ACTIVE_SERVICE_STATUS = "active"
SERVICE_STATUSES = {"active", "planned", "disabled"}


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def parse_states(raw: str) -> set[str]:
    return {item.strip().upper() for item in raw.split(",") if item.strip()}


def normalized_app_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def resolve_known_app(candidate: object, known_app_ids: set[str]) -> str | None:
    if not candidate:
        return None
    candidate_text = str(candidate)
    if candidate_text in known_app_ids:
        return candidate_text

    key = normalized_app_key(candidate_text)
    matches = sorted(app for app in known_app_ids if normalized_app_key(app) == key)
    if len(matches) == 1:
        return matches[0]
    return None


def infer_catalog_app(entry: dict, known_app_ids: set[str]) -> str | None:
    """Resolve a generated service/topology node to one concrete TrueNAS App."""

    runtime = entry.get("runtime") or {}
    if runtime.get("provider") != "truenas-app":
        return None

    explicit = resolve_known_app(runtime.get("appId"), known_app_ids)
    if explicit:
        return explicit

    source_path = str(entry.get("sourcePath") or "")
    parts = Path(source_path).parts
    if len(parts) >= 2 and parts[0] == "apps":
        inferred = resolve_known_app(parts[1], known_app_ids)
        if inferred:
            return inferred

    for candidate in (
        entry.get("id"),
        entry.get("composeService"),
        runtime.get("containerService"),
    ):
        inferred = resolve_known_app(candidate, known_app_ids)
        if inferred:
            return inferred
    return None


def catalog_entries(services: dict, topology: dict) -> list[dict]:
    """Return both service and logical topology declarations.

    Generated topology nodes mirror declared Compose services, so duplicate ids
    are expected. Logical/static nodes matter for runtime Apps that have no
    canonical Compose service yet, such as shared PostgreSQL or AdGuard Home.
    """

    entries: list[dict] = []
    for collection in (services.get("services", []), topology.get("nodes", [])):
        if not isinstance(collection, list):
            continue
        entries.extend(item for item in collection if isinstance(item, dict))
    return entries


def catalog_to_app(
    services: dict,
    topology: dict,
    known_app_ids: set[str],
) -> dict[str, str]:
    result: dict[str, str] = {}
    for entry in catalog_entries(services, topology):
        entry_id = entry.get("id")
        app_id = infer_catalog_app(entry, known_app_ids)
        if not entry_id or not app_id:
            continue
        key = str(entry_id)
        previous = result.get(key)
        if previous is not None and previous != app_id:
            raise ValueError(
                f"catalog id {key} maps to conflicting TrueNAS Apps: {previous}, {app_id}"
            )
        result[key] = app_id
    return result


def service_statuses(
    services: dict,
    topology: dict,
    mapping: dict[str, str],
) -> dict[str, str]:
    """Return one declared intent status per mapped TrueNAS App.

    Missing metadata falls back to active. Mixed status declarations for
    services belonging to one TrueNAS App fail closed.
    """
    values_by_app: dict[str, set[str]] = defaultdict(set)
    for entry in catalog_entries(services, topology):
        app = mapping.get(str(entry.get("id", "")))
        if not app:
            continue
        status = str(entry.get("status") or ACTIVE_SERVICE_STATUS)
        if status not in SERVICE_STATUSES:
            raise ValueError(
                f"unsupported service status {status!r} for TrueNAS App {app}"
            )
        values_by_app[app].add(status)

    result: dict[str, str] = {}
    for app, values in values_by_app.items():
        if len(values) > 1:
            raise ValueError(
                f"conflicting declared service status for TrueNAS App {app}: "
                + ", ".join(sorted(values))
            )
        result[app] = next(iter(values), ACTIVE_SERVICE_STATUS)
    return result


def declared_lifecycle(app: str, app_entries: list[dict]) -> dict | None:
    declared: set[tuple[str, int, bool]] = set()
    for entry in app_entries:
        lifecycle = entry.get("lifecycle")
        if not isinstance(lifecycle, dict):
            continue
        phase = lifecycle.get("phase")
        priority = lifecycle.get("priority")
        blocks_later_waves = lifecycle.get("blocksLaterWaves", True)
        if not isinstance(blocks_later_waves, bool):
            raise ValueError(
                f"lifecycle.blocksLaterWaves must be boolean for TrueNAS App {app}"
            )
        if (
            isinstance(phase, str)
            and isinstance(priority, int)
            and not isinstance(priority, bool)
        ):
            declared.add((phase, priority, blocks_later_waves))

    if len(declared) > 1:
        values = ", ".join(
            f"{phase}:{priority}:blocksLaterWaves={str(blocks).lower()}"
            for phase, priority, blocks in sorted(declared)
        )
        raise ValueError(
            f"conflicting declared lifecycle policy for TrueNAS App {app}: {values}"
        )
    if not declared:
        return None

    phase, priority, blocks_later_waves = next(iter(declared))
    return {
        "phase": phase,
        "priority": priority,
        "blocksLaterWaves": blocks_later_waves,
        "source": "catalog",
    }


def fallback_lifecycle(app: str, app_entries: list[dict]) -> dict:
    if app in FALLBACK_APP_POLICIES:
        phase, priority = FALLBACK_APP_POLICIES[app]
        return {"phase": phase, "priority": priority, "blocksLaterWaves": True, "source": "fallback-app"}

    kinds = {str(entry.get("kind") or "") for entry in app_entries}
    categories = {str(entry.get("category") or "") for entry in app_entries}

    if kinds & DATABASE_KINDS:
        return {"phase": "primary-data", "priority": 20, "blocksLaterWaves": True, "source": "fallback-kind"}
    if kinds & SECONDARY_DATA_KINDS or "data" in categories:
        return {"phase": "secondary-data", "priority": 30, "blocksLaterWaves": True, "source": "fallback-kind"}
    if categories & NETWORK_CATEGORIES:
        return {"phase": "network-edge", "priority": 15, "blocksLaterWaves": True, "source": "fallback-category"}
    if categories & PLATFORM_CATEGORIES:
        return {
            "phase": "platform-services",
            "priority": 40,
            "source": "fallback-category",
        }
    return {
        "phase": "applications",
        "priority": DEFAULT_PRIORITY,
        "source": "fallback-default",
    }


def lifecycle_policies(
    services: dict,
    topology: dict,
    mapping: dict[str, str],
    nodes: set[str],
) -> dict[str, dict]:
    entries_by_app: dict[str, list[dict]] = defaultdict(list)
    for entry in catalog_entries(services, topology):
        app = mapping.get(str(entry.get("id", "")))
        if app:
            entries_by_app[app].append(entry)

    result: dict[str, dict] = {}
    for app in nodes:
        app_entries = entries_by_app.get(app, [])
        result[app] = declared_lifecycle(app, app_entries) or fallback_lifecycle(
            app, app_entries
        )
    return result


def topo_waves(
    nodes: set[str],
    edges: set[tuple[str, str]],
    priorities: dict[str, int],
) -> list[list[str]]:
    incoming = {node: 0 for node in nodes}
    outgoing: dict[str, set[str]] = defaultdict(set)
    for before, after in edges:
        if before == after or before not in nodes or after not in nodes:
            continue
        if after not in outgoing[before]:
            outgoing[before].add(after)
            incoming[after] += 1

    ready = {node for node, degree in incoming.items() if degree == 0}
    waves: list[list[str]] = []
    visited: set[str] = set()

    while ready:
        earliest_priority = min(
            priorities.get(node, DEFAULT_PRIORITY) for node in ready
        )
        wave = sorted(
            node
            for node in ready
            if priorities.get(node, DEFAULT_PRIORITY) == earliest_priority
        )
        waves.append(wave)

        for node in wave:
            ready.remove(node)
            visited.add(node)
            for dependent in sorted(outgoing.get(node, ())):
                incoming[dependent] -= 1
                if incoming[dependent] == 0:
                    ready.add(dependent)

    remaining = sorted(nodes - visited)
    if remaining:
        raise ValueError(
            "required topology contains a dependency cycle among TrueNAS Apps: "
            + ", ".join(remaining)
        )
    return waves


def wave_phase(wave: list[str], policies: dict[str, dict]) -> str:
    phases = sorted(
        {
            str(policies.get(app, {}).get("phase", "applications"))
            for app in wave
        }
    )
    if not phases:
        return "applications"
    if len(phases) == 1:
        return phases[0]
    return "mixed:" + "+".join(phases)


PROFILE_OBSERVED_STATES = {
    "RUNNING", "STOPPED", "DEPLOYING", "CRASHED", "ERROR", "STOPPING", "STARTING",
}


def profile_app_states(apps: object) -> dict[str, str]:
    """Project only id/state; reject ambiguous inventory before mapping Apps.

    Unknown and missing state remain UNKNOWN, never STOPPED. Do not copy raw
    custom App config, secrets or unexpected state strings into the preview.
    """
    if not isinstance(apps, list) or len(apps) > 4096:
        raise ValueError("profile requires a bounded app.query array")
    result: dict[str, str] = {}
    for app in apps:
        if not isinstance(app, dict):
            raise ValueError("invalid App query row")
        app_id = app.get("id")
        if (
            not isinstance(app_id, str)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", app_id)
            or app_id in result
        ):
            raise ValueError("invalid or duplicate App id in profile snapshot")
        raw = app.get("state")
        if raw is not None and not isinstance(raw, str):
            raise ValueError("invalid App state in profile snapshot")
        normalized = raw.upper() if raw else "UNKNOWN"
        result[app_id] = normalized if normalized in PROFILE_OBSERVED_STATES else "UNKNOWN"
    return result


def profile_delta(
    app_states: dict[str, str],
    selected: set[str],
    mapping: dict[str, str],
    statuses: dict[str, str],
) -> dict:
    """Compare observations to candidate membership, never produce actions.

    STOPPED isn't evidence that a restart is wanted; RUNNING outside the
    candidate isn't evidence that shutdown is safe or authorized.
    """
    inside = selected
    outside = set(app_states) - inside
    canonical = json.dumps(app_states, sort_keys=True, separators=(",", ":")).encode()

    def with_state(members: set[str], state: str) -> list[str]:
        return sorted(app for app in members if app_states[app] == state)

    def needs_review(members: set[str]) -> list[str]:
        return sorted(app for app in members if app_states[app] not in {"RUNNING", "STOPPED"})

    return {
        "schemaVersion": 1,
        "mode": "REVIEW_ONLY",
        "snapshotRevision": "sha256:" + hashlib.sha256(canonical).hexdigest(),
        "snapshotState": "UNVERIFIED",
        "currentProfileVerified": False,
        "keptRunning": with_state(inside, "RUNNING"),
        "stoppedTargetReview": with_state(inside, "STOPPED"),
        "targetStateReview": needs_review(inside),
        "runningOutsideTargetReview": with_state(outside, "RUNNING"),
        "outsideStateReview": needs_review(outside),
        "outsideStopped": with_state(outside, "STOPPED"),
        "unmappedObservedApps": sorted(set(app_states) - set(mapping.values())),
        "nonActiveCatalogRunning": sorted(
            app for app, state in app_states.items()
            if state == "RUNNING" and statuses.get(app) in {"disabled", "planned"}
        ),
        "applySupported": False,
    }


def profile_preview(
    name: str,
    policy: dict,
    services: dict,
    topology: dict,
    mapping: dict[str, str],
    statuses: dict[str, str],
    app_states: dict[str, str],
) -> tuple[set[str], dict]:
    """Resolve candidate roots against V2 and close required local dependencies.

    This is planning evidence only, not a security or resource acceptance gate.
    Never use a preview to authorize an App start.
    """
    if policy.get("schemaVersion") != 1:
        raise ValueError("unsupported operational profile policy version")
    profiles = policy.get("profiles")
    names = [item.strip() for item in name.split(",")]
    if not isinstance(profiles, dict) or any(item not in profiles for item in names):
        raise ValueError(f"unknown operational profile: {name}")
    if len(set(names)) != len(names):
        raise ValueError("duplicate operational profile selection")
    root_set: set[str] = set()
    for item in names:
        profile = profiles[item]
        if item == "deception" or profile.get("exclusive") or profile.get("blocked"):
            raise ValueError("exclusive/blocked profile requires independent security gates")
        profile_roots = profile.get("rootEntityRefs")
        if (
            not isinstance(profile_roots, list)
            or not profile_roots
            or any(not isinstance(ref, str) or not ref for ref in profile_roots)
            or len(profile_roots) != len(set(profile_roots))
        ):
            raise ValueError("profile requires unique, nonempty rootEntityRefs")
        root_set.update(profile_roots)
    roots = sorted(root_set)
    for field in ("catalogRevision", "operatorRevision"):
        if not services.get(field) or services[field] != topology.get(field):
            raise ValueError(f"profile requires revision-matched V2 inventory: {field}")
    if services.get("schemaVersion") != 2 or topology.get("schemaVersion") != 2:
        raise ValueError("profile requires schemaVersion 2 operator inventory")
    bindings = services.get("identityBindings")
    if not isinstance(bindings, dict) or bindings != topology.get("identityBindings"):
        raise ValueError("profile requires matching V2 identityBindings")
    selected = set()
    for ref in roots:
        ids = {key for key, value in bindings.items() if value == ref}
        if not ids or any(key not in mapping for key in ids):
            raise ValueError(f"profile root is absent or not mapped to an installed App: {ref}")
        root_apps = {mapping[key] for key in ids}
        if len(root_apps) != 1:
            raise ValueError(f"profile root maps to multiple TrueNAS Apps: {ref}")
        selected.update(root_apps)

    root_apps = set(selected)
    entries = defaultdict(list)
    for entry in catalog_entries(services, topology):
        entries[str(entry.get("id"))].append(entry)
    external = set()
    changed = True
    while changed:
        changed = False
        for relation in topology.get("relations", []):
            if relation.get("strength") != "required":
                continue
            kind = relation.get("type")
            if kind in TARGET_BEFORE_SOURCE:
                dependent, provider = relation["source"], relation["target"]
            elif kind in SOURCE_BEFORE_TARGET:
                dependent, provider = relation["target"], relation["source"]
            else:
                continue
            if mapping.get(dependent) not in selected:
                continue
            provider_app = mapping.get(provider)
            if provider_app:
                if provider_app not in selected:
                    selected.add(provider_app)
                    changed = True
            elif provider not in entries or any(
                (entry.get("runtime") or {}).get("provider") == "truenas-app"
                for entry in entries[provider]
            ):
                raise ValueError(f"profile has unresolved required App dependency: {provider}")
            else:
                external.add(provider)

    inactive = sorted(app for app in selected if statuses.get(app) != ACTIVE_SERVICE_STATUS)
    if inactive:
        raise ValueError("profile requires non-active Apps: " + ", ".join(inactive))
    # Preserve the legacy field's membership semantics for existing consumers.
    observed = {
        app for app, state in app_states.items()
        if state in {"RUNNING", "DEPLOYING", "CRASHED", "ERROR", "STOPPING"}
    }
    policy_digest = hashlib.sha256(
        json.dumps(policy, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return selected, {
        "schemaVersion": 1,
        "mode": "read-only-preview",
        "profile": name,
        "profiles": sorted(names),
        "catalogRevision": services["catalogRevision"],
        "operatorRevision": services["operatorRevision"],
        "profileRevision": "sha256:" + policy_digest,
        "rootEntityRefs": sorted(roots),
        "rootApps": sorted(root_apps),
        "dependencyApps": sorted(selected - root_apps),
        "externalDependenciesNotVerified": sorted(external),
        "observedOutsideProfile": sorted(observed - selected),
        "delta": profile_delta(app_states, selected, mapping, statuses),
        "securityAccepted": False,
        "resourceBudgetAccepted": False,
        "applySupported": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apps", required=True, type=Path, help="app.query JSON snapshot")
    parser.add_argument("--states", default="RUNNING,DEPLOYING")
    parser.add_argument(
        "--include-apps",
        default="",
        help="comma/space separated app IDs to include regardless of current state",
    )
    parser.add_argument(
        "--keep-inactive",
        action="store_true",
        help="keep planned/disabled Apps: a stop plan must cover every running App",
    )
    parser.add_argument("--services", type=Path, default=DEFAULT_SERVICES)
    parser.add_argument("--topology", type=Path, default=DEFAULT_TOPOLOGY)
    parser.add_argument("--profile", help="read-only candidate profile preview (comma-separated names); never apply")
    parser.add_argument("--profiles-file", type=Path, default=ROOT / "config/truenas/operational-profiles.json")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()

    apps = load_json(args.apps)
    app_states = profile_app_states(apps) if args.profile is not None else {}
    services = load_json(args.services)
    topology = load_json(args.topology)
    states = parse_states(args.states)

    selected = {
        str(app["id"])
        for app in apps
        if str(app.get("state", "")).upper() in states
    }
    known_app_ids = {str(app["id"]) for app in apps}
    forced = {
        item for item in args.include_apps.replace(",", " ").split() if item
    }
    missing_forced = sorted(forced - known_app_ids)
    if missing_forced:
        raise ValueError(
            "explicitly included TrueNAS App(s) not found in app.query snapshot: "
            + ", ".join(missing_forced)
        )
    selected |= forced

    mapping = catalog_to_app(services, topology, known_app_ids)
    statuses = service_statuses(services, topology, mapping)
    preview = None
    if args.profile is not None:
        if states != {"__NONE__"} or forced or args.keep_inactive:
            parser.error("--profile requires --states __NONE__ and no explicit App overrides")
        selected, preview = profile_preview(
            args.profile, load_json(args.profiles_file), services, topology, mapping, statuses, app_states
        )
    suppressed_by_status = {
        app: statuses.get(app, ACTIVE_SERVICE_STATUS)
        for app in sorted(selected)
        if app not in forced
        and not args.keep_inactive
        and statuses.get(app, ACTIVE_SERVICE_STATUS) != ACTIVE_SERVICE_STATUS
    }
    selected -= set(suppressed_by_status)

    mapped_apps = set(mapping.values()) & selected
    unmapped_apps = sorted(selected - mapped_apps)
    policies = lifecycle_policies(services, topology, mapping, selected)
    priorities = {app: int(policy["priority"]) for app, policy in policies.items()}

    edges: set[tuple[str, str]] = set()
    used_relations = []
    ignored_relation_types: set[str] = set()

    for relation in topology.get("relations", []):
        if relation.get("strength") != "required":
            continue
        rel_type = str(relation.get("type", ""))
        source = mapping.get(str(relation.get("source", "")))
        target = mapping.get(str(relation.get("target", "")))
        if not source or not target or source == target:
            continue

        if rel_type in TARGET_BEFORE_SOURCE:
            before, after = target, source
        elif rel_type in SOURCE_BEFORE_TARGET:
            before, after = source, target
        else:
            ignored_relation_types.add(rel_type)
            continue

        if before in selected and after in selected:
            edges.add((before, after))
            used_relations.append(
                {
                    "before": before,
                    "after": after,
                    "source": relation.get("source"),
                    "target": relation.get("target"),
                    "type": rel_type,
                }
            )

    for app in sorted(selected):
        if policies.get(app, {}).get("blocksLaterWaves", True) is not False:
            continue
        required_dependents = sorted(
            after for before, after in edges if before == app
        )
        if required_dependents:
            raise ValueError(
                f"TrueNAS App {app} cannot set lifecycle.blocksLaterWaves=false "
                "while required lifecycle dependencies exist: "
                + ", ".join(required_dependents)
            )

    start_waves = topo_waves(selected, edges, priorities) if selected else []
    stop_waves = [list(reversed(wave)) for wave in reversed(start_waves)]

    result = {
        "states": sorted(states),
        "explicitly_included_apps": sorted(forced),
        "service_status_by_app": {
            app: statuses.get(app, ACTIVE_SERVICE_STATUS)
            for app in sorted(selected | set(suppressed_by_status))
        },
        "suppressed_apps_by_status": suppressed_by_status,
        "selected_apps": sorted(selected),
        "mapped_apps": sorted(mapped_apps),
        "unmapped_apps": unmapped_apps,
        "lifecycle_phase_by_app": {
            app: {
                **{
                    "order": priorities.get(app, DEFAULT_PRIORITY),
                    "name": policies.get(app, {}).get("phase", "applications"),
                    "source": policies.get(app, {}).get("source", "fallback-default"),
                },
                **(
                    {"blocksLaterWaves": False}
                    if policies.get(app, {}).get("blocksLaterWaves", True) is False
                    else {}
                ),
            }
            for app in sorted(selected)
        },
        "start_waves": start_waves,
        "start_wave_phases": [wave_phase(wave, policies) for wave in start_waves],
        "start_order": [app for wave in start_waves for app in wave],
        "stop_waves": stop_waves,
        "stop_order": [app for wave in stop_waves for app in wave],
        "required_edges": [
            {"before": before, "after": after}
            for before, after in sorted(edges)
        ],
        "relations_used": used_relations,
        "ignored_required_relation_types": sorted(ignored_relation_types),
    }
    if preview is not None:
        result["profile_preview"] = preview
    json.dump(result, sys.stdout, indent=2 if args.pretty else None, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
