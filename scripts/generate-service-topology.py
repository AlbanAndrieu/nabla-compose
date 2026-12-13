#!/usr/bin/env python3
"""Generate declared service inventory and topology from Compose ``x-nabla`` metadata."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from nabla_ops.compose_paths import backstage_dependencies, operational_states  # noqa: E402
from nabla_ops.compose_paths import tracked_compose_paths as discover_compose_paths  # noqa: E402

ROOT = SCRIPTS_DIR.parent
STATIC_TOPOLOGY = ROOT / "catalog" / "service-topology.static.json"
ICON_CATALOG = ROOT / "catalog" / "service-icons.json"
OUTPUT_TOPOLOGY = ROOT / "catalog" / "service-topology.json"
OUTPUT_SERVICES = ROOT / "catalog" / "services.json"
IDENTIFIER_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RUNTIME_PROVIDERS = {"truenas-app", "truenas-vm", "logical", "external", "host"}
PRESENTATION_ROLES = {"service", "core", "support"}
CRITICALITIES = {"critical", "high", "medium", "low"}
SERVICE_STATUSES = {"active", "planned", "disabled"}
SECURITY_FUNCTIONS = {"govern", "identify", "protect", "detect", "respond", "recover"}
LIFECYCLE_PHASES = {
    "bootstrap-runtime",
    "foundation",
    "network-edge",
    "primary-data",
    "secondary-data",
    "platform-services",
    "applications",
}
RELATION_TYPES = {
    "dependsOn",
    "consumesApi",
    "providesApi",
    "partOf",
    "hostedBy",
    "routesTo",
    "observedBy",
    "storesIn",
    "authenticatesVia",
    "exposedBy",
    "automates",
}


def fail(message: str) -> None:
    raise ValueError(message)


def read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        fail(f"{path.relative_to(ROOT)} must contain a JSON object")
    return data


def tracked_compose_paths() -> list[Path]:
    """Return existing Compose files from a checkout or immutable archive."""
    return discover_compose_paths(ROOT)


def require_identifier(value: object, context: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER_RE.fullmatch(value):
        fail(f"{context} must be a lowercase kebab-case identifier")
    return value


def optional_text(metadata: dict[str, Any], key: str) -> str | None:
    value = metadata.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        fail(f"x-nabla.{key} must be a non-empty string")
    return value.strip()


def presentation_metadata(
    metadata: dict[str, Any], context: str
) -> dict[str, str]:
    """Validate UI role/criticality consistently for static and Compose nodes."""
    result: dict[str, str] = {}
    presentation_role = optional_text(metadata, "presentationRole")
    if presentation_role is not None:
        if presentation_role not in PRESENTATION_ROLES:
            supported = ", ".join(sorted(PRESENTATION_ROLES))
            fail(f"{context}.presentationRole must be one of: {supported}")
        result["presentationRole"] = presentation_role

    criticality = optional_text(metadata, "criticality")
    if criticality is not None and criticality not in CRITICALITIES:
        supported = ", ".join(sorted(CRITICALITIES))
        fail(f"{context}.criticality must be one of: {supported}")
    if presentation_role == "core":
        if criticality not in {None, "critical"}:
            fail(f"{context}.criticality must be critical when presentationRole is core")
        criticality = "critical"
    if criticality is not None:
        result["criticality"] = criticality
    return result


def service_status_metadata(
    metadata: dict[str, Any], context: str
) -> dict[str, str]:
    """Validate optional declared service intent.

    Missing status falls back to active in consumers for backward compatibility.
    """
    status = optional_text(metadata, "status")
    if status is None:
        return {}
    if status not in SERVICE_STATUSES:
        supported = ", ".join(sorted(SERVICE_STATUSES))
        fail(f"{context}.status must be one of: {supported}")
    return {"status": status}


def security_metadata(
    metadata: dict[str, Any], context: str
) -> dict[str, list[str]]:
    """Validate optional NIST CSF 2.0 security-function metadata."""

    raw = metadata.get("securityFunctions")
    if raw is None:
        return {}
    if not isinstance(raw, list) or not raw:
        fail(f"{context}.securityFunctions must be a non-empty list")

    values: list[str] = []
    for index, value in enumerate(raw):
        if not isinstance(value, str) or value not in SECURITY_FUNCTIONS:
            supported = ", ".join(sorted(SECURITY_FUNCTIONS))
            fail(
                f"{context}.securityFunctions[{index}] must be one of: {supported}"
            )
        if value in values:
            fail(f"{context}.securityFunctions must not contain duplicates")
        values.append(value)
    return {"securityFunctions": values}


def environment_metadata(
    metadata: dict[str, Any], context: str
) -> dict[str, list[dict[str, Any]]]:
    """Validate optional named deployment environments for a logical service."""

    raw = metadata.get("environments")
    if raw is None:
        return {}
    if not isinstance(raw, list) or not raw:
        fail(f"{context}.environments must be a non-empty list")

    environments: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for index, item in enumerate(raw):
        item_context = f"{context}.environments[{index}]"
        if not isinstance(item, dict):
            fail(f"{item_context} must be a mapping")
        name = optional_text(item, "name")
        url = optional_text(item, "url")
        if name is None or url is None:
            fail(f"{item_context} requires name and url")
        if name in seen_names:
            fail(f"{context}.environments contains duplicate name {name!r}")
        seen_names.add(name)

        environment: dict[str, Any] = {"name": name, "url": url}
        for key in ("external", "cloudflareTunnel"):
            value = item.get(key)
            if not isinstance(value, bool):
                fail(f"{item_context}.{key} must be a boolean")
            environment[key] = value
        environments.append(environment)

    return {"environments": environments}


def lifecycle_metadata(
    metadata: dict[str, Any], context: str
) -> dict[str, dict[str, Any]]:
    """Validate declarative lifecycle ordering/resume policy from ``x-nabla``."""

    raw = metadata.get("lifecycle")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        fail(f"{context}.lifecycle must be a mapping")

    phase = optional_text(raw, "phase")
    if phase not in LIFECYCLE_PHASES:
        supported = ", ".join(sorted(LIFECYCLE_PHASES))
        fail(f"{context}.lifecycle.phase must be one of: {supported}")

    priority = raw.get("priority")
    if isinstance(priority, bool) or not isinstance(priority, int):
        fail(f"{context}.lifecycle.priority must be an integer")
    if not 0 <= priority <= 1000:
        fail(f"{context}.lifecycle.priority must be between 0 and 1000")

    blocks_later_waves = raw.get("blocksLaterWaves", True)
    if not isinstance(blocks_later_waves, bool):
        fail(f"{context}.lifecycle.blocksLaterWaves must be a boolean")

    lifecycle: dict[str, Any] = {"phase": phase, "priority": priority}
    if not blocks_later_waves:
        lifecycle["blocksLaterWaves"] = False
    return {"lifecycle": lifecycle}


def runtime_binding(
    metadata: dict[str, Any], context: str
) -> dict[str, Any] | None:
    raw_runtime = metadata.get("runtime")
    if raw_runtime is None:
        return None
    if not isinstance(raw_runtime, dict):
        fail(f"{context}.runtime must be a mapping")
    provider = optional_text(raw_runtime, "provider")
    if provider not in RUNTIME_PROVIDERS:
        supported = ", ".join(sorted(RUNTIME_PROVIDERS))
        fail(f"{context}.runtime.provider must be one of: {supported}")
    binding: dict[str, Any] = {"provider": provider}
    for key in ("appId", "containerService"):
        value = optional_text(raw_runtime, key)
        if value is not None:
            binding[key] = value
    if provider == "truenas-app" and not (
        binding.get("appId") or binding.get("containerService")
    ):
        fail(
            f"{context}.runtime requires appId or containerService for provider truenas-app"
        )

    instances = raw_runtime.get("instances")
    if instances is not None:
        if not isinstance(instances, list) or not instances or not all(
            isinstance(item, str) and item.strip() for item in instances
        ):
            fail(f"{context}.runtime.instances must be a non-empty list of strings")
        normalized_instances = [item.strip() for item in instances]
        if len(set(normalized_instances)) != len(normalized_instances):
            fail(f"{context}.runtime.instances must not contain duplicates")
        binding["instances"] = normalized_instances
    if provider == "truenas-vm" and "instances" not in binding:
        fail(f"{context}.runtime requires instances for provider truenas-vm")
    return binding


def compose_network_membership(
    document: dict[str, Any],
    service_config: dict[str, Any],
    context: str,
) -> list[str]:
    """Return deterministic canonical Docker network names from Compose syntax."""
    raw = service_config.get("networks")
    if raw is None:
        return []
    if isinstance(raw, list):
        logical_names = raw
    elif isinstance(raw, dict):
        logical_names = list(raw)
    else:
        fail(f"{context.rsplit('.x-nabla', 1)[0]}.networks must be a list or mapping")

    top_level = document.get("networks", {})
    if top_level is None:
        top_level = {}
    if not isinstance(top_level, dict):
        fail("top-level Compose networks must be a mapping")

    canonical: set[str] = set()
    for index, logical in enumerate(logical_names):
        if not isinstance(logical, str) or not logical.strip():
            fail(
                f"{context.rsplit('.x-nabla', 1)[0]}.networks[{index}] must identify a non-empty network name"
            )
        logical_name = logical.strip()
        runtime_name = logical_name
        definition = top_level.get(logical_name)
        if definition is not None:
            if not isinstance(definition, dict):
                fail(f"top-level network {logical_name!r} must be a mapping or null")
            configured_name = definition.get("name")
            if configured_name is not None:
                if not isinstance(configured_name, str) or not configured_name.strip():
                    fail(f"top-level network {logical_name!r}.name must be a non-empty string")
                literal_name = configured_name.strip()
                if "${" not in literal_name:
                    runtime_name = literal_name
        canonical.add(runtime_name)
    return sorted(canonical)


def attach_compose_networks(
    node: dict[str, Any],
    service: dict[str, Any],
    *,
    document: dict[str, Any],
    service_config: dict[str, Any],
    context: str,
) -> None:
    """Attach authoritative Compose memberships to runtime metadata when present."""
    networks = compose_network_membership(document, service_config, context)
    if not networks:
        return
    for target in (node, service):
        runtime = target.get("runtime")
        if isinstance(runtime, dict):
            runtime["networks"] = networks


def topology_node(
    metadata: dict[str, Any], source_path: str, context: str
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "id": require_identifier(metadata.get("id"), f"{context}.id"),
        "name": optional_text(metadata, "name"),
        "kind": optional_text(metadata, "kind"),
        "category": optional_text(metadata, "category"),
        "sourcePath": optional_text(metadata, "sourcePath") or source_path,
    }
    if not node["name"] or not node["kind"] or not node["category"]:
        fail(f"{context} requires name, kind and category")
    for key in ("url", "internalUrl", "description"):
        value = optional_text(metadata, key)
        if value is not None:
            node[key] = value
    node.update(presentation_metadata(metadata, context))
    node.update(service_status_metadata(metadata, context))
    node.update(security_metadata(metadata, context))
    node.update(environment_metadata(metadata, context))
    node.update(lifecycle_metadata(metadata, context))
    runtime = runtime_binding(metadata, context)
    if runtime is not None:
        node["runtime"] = runtime
    monitoring = monitoring_metadata(metadata, context)
    if monitoring is not None:
        node["monitoring"] = monitoring
    return node


def monitoring_metadata(
    metadata: dict[str, Any], context: str
) -> dict[str, Any] | None:
    """Validate and export safe probe metadata from ``x-nabla.monitoring``."""
    raw = metadata.get("monitoring")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        fail(f"{context}.monitoring must be a mapping")

    probe_type = optional_text(raw, "type")
    if probe_type not in {"http", "port", "provider"}:
        fail(f"{context}.monitoring.type must be http, port or provider")
    result: dict[str, Any] = {"type": probe_type}

    for key in ("target", "url", "host"):
        value = optional_text(raw, key)
        if value is not None:
            result[key] = value

    port = raw.get("port")
    if port is not None:
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            fail(f"{context}.monitoring.port must be an integer between 1 and 65535")
        result["port"] = port

    conditions = raw.get("conditions")
    if conditions is not None:
        if not isinstance(conditions, list) or not all(
            isinstance(item, str) and item.strip() for item in conditions
        ):
            fail(f"{context}.monitoring.conditions must be a list of non-empty strings")
        result["conditions"] = [item.strip() for item in conditions]

    return result


def declared_service(
    metadata: dict[str, Any],
    source_path: str,
    compose_service: str,
    context: str,
) -> dict[str, Any]:
    node = topology_node(metadata, source_path, context)
    service: dict[str, Any] = {
        "id": node["id"],
        "name": node["name"],
        "kind": node["kind"],
        "category": node["category"],
        "sourcePath": node["sourcePath"],
        "composeService": compose_service,
    }
    for key in (
        "url",
        "internalUrl",
        "description",
        "presentationRole",
        "criticality",
        "status",
        "securityFunctions",
        "environments",
        "lifecycle",
        "monitoring",
    ):
        if key in node:
            service[key] = node[key]
    runtime = runtime_binding(metadata, context)
    if runtime is not None:
        service["runtime"] = runtime
    return service


def runtime_placement_relation(
    service: dict[str, Any], source_path: str
) -> dict[str, Any] | None:
    """Derive Docker placement from an authoritative Compose runtime binding."""
    runtime = service.get("runtime")
    if not isinstance(runtime, dict):
        return None
    if runtime.get("provider") != "truenas-app":
        return None
    identity_key = (
        "containerService"
        if runtime.get("containerService")
        else "appId"
        if runtime.get("appId")
        else None
    )
    if identity_key is None:
        return None
    return {
        "source": service["id"],
        "target": "docker",
        "type": "hostedBy",
        "strength": "required",
        "description": "Compose workload is hosted by the Docker runtime on TrueNAS.",
        "evidence": [
            f"{source_path}:{service['composeService']}.x-nabla.runtime.{identity_key}"
        ],
    }


def topology_relation(
    metadata: dict[str, Any],
    source: str,
    source_path: str,
    relation_index: int,
    context: str,
) -> dict[str, Any]:
    target = require_identifier(metadata.get("target"), f"{context}.target")
    relation_type = optional_text(metadata, "type")
    strength = optional_text(metadata, "strength")
    if relation_type is None:
        fail(f"{context}.type is required")
    if relation_type not in RELATION_TYPES:
        supported = ", ".join(sorted(RELATION_TYPES))
        fail(f"{context}.type must be one of: {supported}")
    if strength not in {"required", "optional"}:
        fail(f"{context}.strength must be required or optional")

    raw_evidence = metadata.get("evidence")
    if raw_evidence is None:
        evidence = [f"{source_path}:x-nabla.relations[{relation_index}]"]
    elif (
        isinstance(raw_evidence, list)
        and raw_evidence
        and all(isinstance(item, str) and item.strip() for item in raw_evidence)
    ):
        evidence = [item.strip() for item in raw_evidence]
    else:
        fail(f"{context}.evidence must be a non-empty list of strings")

    relation: dict[str, Any] = {
        "source": source,
        "target": target,
        "type": relation_type,
        "strength": strength,
    }
    description = optional_text(metadata, "description")
    if description is not None:
        relation["description"] = description
    relation["evidence"] = evidence
    return relation


def document_topology_relation(
    metadata: dict[str, Any],
    source_path: str,
    relation_index: int,
    context: str,
) -> dict[str, Any]:
    """Parse a top-level relation whose source is explicit in the document."""
    source = require_identifier(metadata.get("source"), f"{context}.source")
    return topology_relation(metadata, source, source_path, relation_index, context)


def add_unique(
    target: dict[Any, dict[str, Any]],
    key: Any,
    value: dict[str, Any],
    context: str,
    label: str,
) -> None:
    if key in target:
        fail(f"duplicate {label} {key!r} from {context}")
    target[key] = value


def load_static_topology(
    nodes: dict[str, dict[str, Any]],
    relations: dict[tuple[str, str, str], dict[str, Any]],
) -> None:
    data = read_json(STATIC_TOPOLOGY)
    raw_nodes = data.get("nodes", [])
    raw_relations = data.get("relations", [])
    if not isinstance(raw_nodes, list) or not isinstance(raw_relations, list):
        fail("catalog/service-topology.static.json must contain nodes and relations arrays")
    for index, node in enumerate(raw_nodes):
        if not isinstance(node, dict):
            fail(f"static node {index} must be an object")
        context = f"static node {index}"
        node_id = require_identifier(node.get("id"), f"{context}.id")
        normalized_node = dict(node)
        normalized_node.update(presentation_metadata(normalized_node, context))
        normalized_node.update(service_status_metadata(normalized_node, context))
        normalized_node.update(lifecycle_metadata(normalized_node, context))
        runtime = runtime_binding(normalized_node, context)
        if runtime is not None:
            normalized_node["runtime"] = runtime
        monitoring = monitoring_metadata(normalized_node, context)
        if monitoring is not None:
            normalized_node["monitoring"] = monitoring
        add_unique(
            nodes,
            node_id,
            normalized_node,
            context,
            "topology node",
        )
    for index, relation in enumerate(raw_relations):
        if not isinstance(relation, dict):
            fail(f"static relation {index} must be an object")
        source = require_identifier(
            relation.get("source"), f"static relation {index}.source"
        )
        target = require_identifier(
            relation.get("target"), f"static relation {index}.target"
        )
        relation_type = relation.get("type")
        if relation_type not in RELATION_TYPES:
            supported = ", ".join(sorted(RELATION_TYPES))
            fail(f"static relation {index}.type must be one of: {supported}")
        add_unique(
            relations,
            (source, target, relation_type),
            dict(relation),
            f"static relation {index}",
            "topology relation",
        )


def load_compose_extensions(
    nodes: dict[str, dict[str, Any]],
    relations: dict[tuple[str, str, str], dict[str, Any]],
    services: dict[str, dict[str, Any]],
) -> None:
    compose_paths = tracked_compose_paths()
    compose_path_set = set(compose_paths)
    states = operational_states(ROOT)

    def with_catalog_state(metadata: dict[str, Any], context: str) -> dict[str, Any]:
        # catalog-info.yaml est la seule autorité de l'état opérationnel.
        if "status" in metadata:
            fail(
                f"{context}.status is retired: declare "
                "albandrieu.com/operational-state in catalog-info.yaml"
            )
        state = states.get(str(metadata.get("id")))
        # active est la valeur implicite : l'omettre garde les sorties stables.
        return metadata if state in (None, "active") else {**metadata, "status": state}

    for relative_path in compose_paths:
        document = yaml.safe_load((ROOT / relative_path).read_text(encoding="utf-8"))
        if document is None:
            continue
        if not isinstance(document, dict):
            fail(f"{relative_path} must contain a YAML mapping")
        source_path = relative_path.as_posix()

        top_extension = document.get("x-nabla")
        if top_extension is not None:
            if not isinstance(top_extension, dict):
                fail(f"{source_path}: top-level x-nabla must be a mapping")
            overlay_of = top_extension.get("overlayOf")
            if overlay_of is not None:
                if not isinstance(overlay_of, str) or not overlay_of.strip():
                    fail(f"{source_path}: x-nabla.overlayOf must be a non-empty string")
                overlay_path = relative_path.parent / overlay_of
                if overlay_path not in compose_path_set:
                    fail(
                        f"{source_path}: x-nabla.overlayOf must reference a tracked "
                        "Compose definition in the same application"
                    )
            logical_nodes = top_extension.get("nodes", [])
            if not isinstance(logical_nodes, list):
                fail(f"{source_path}: x-nabla.nodes must be a list")
            for index, metadata in enumerate(logical_nodes):
                if not isinstance(metadata, dict):
                    fail(f"{source_path}: x-nabla.nodes[{index}] must be a mapping")
                context = f"{source_path}:x-nabla.nodes[{index}]"
                node = topology_node(
                    with_catalog_state(metadata, context), source_path, context
                )
                add_unique(nodes, node["id"], node, context, "topology node")

            document_relations = top_extension.get("relations", [])
            if not isinstance(document_relations, list):
                fail(f"{source_path}: x-nabla.relations must be a list")
            for index, metadata in enumerate(document_relations):
                if not isinstance(metadata, dict):
                    fail(f"{source_path}: x-nabla.relations[{index}] must be a mapping")
                context = f"{source_path}:x-nabla.relations[{index}]"
                relation = document_topology_relation(
                    metadata, source_path, index, context
                )
                key = (relation["source"], relation["target"], relation["type"])
                add_unique(relations, key, relation, context, "topology relation")

        compose_services = document.get("services", {})
        if not isinstance(compose_services, dict):
            fail(f"{source_path}: services must be a mapping")
        for service_name, service_config in compose_services.items():
            if not isinstance(service_config, dict):
                continue
            extension = service_config.get("x-nabla")
            if extension is None:
                continue
            if not isinstance(extension, dict):
                fail(f"{source_path}:{service_name}.x-nabla must be a mapping")
            context = f"{source_path}:{service_name}.x-nabla"
            extension = with_catalog_state(extension, context)
            node = topology_node(extension, source_path, context)
            service = declared_service(
                extension, source_path, str(service_name), context
            )
            attach_compose_networks(
                node,
                service,
                document=document,
                service_config=service_config,
                context=context,
            )
            add_unique(nodes, node["id"], node, context, "topology node")
            add_unique(
                services, service["id"], service, context, "declared service"
            )
            raw_relations = extension.get("relations", [])
            if not isinstance(raw_relations, list):
                fail(f"{context}.relations must be a list")
            for index, metadata in enumerate(raw_relations):
                if not isinstance(metadata, dict):
                    fail(f"{context}.relations[{index}] must be a mapping")
                relation = topology_relation(
                    metadata,
                    node["id"],
                    source_path,
                    index,
                    f"{context}.relations[{index}]",
                )
                key = (relation["source"], relation["target"], relation["type"])
                add_unique(
                    relations,
                    key,
                    relation,
                    f"{context}.relations[{index}]",
                    "topology relation",
                )

            placement = runtime_placement_relation(service, source_path)
            if placement is not None:
                key = (placement["source"], placement["target"], placement["type"])
                if key not in relations:
                    relations[key] = placement


def apply_service_icons(
    nodes: dict[str, dict[str, Any]], services: dict[str, dict[str, Any]]
) -> None:
    """Apply presentation metadata from the catalog overlay to generated contracts."""
    data = read_json(ICON_CATALOG)
    raw_icons = data.get("icons")
    if data.get("version") != 1 or not isinstance(raw_icons, dict):
        fail("catalog/service-icons.json must contain version 1 and an icons mapping")

    unknown_ids: list[str] = []
    for raw_id, raw_icon in raw_icons.items():
        service_id = require_identifier(raw_id, "service icon id")
        if not isinstance(raw_icon, str) or not raw_icon.strip():
            fail(f"service icon {service_id!r} must be a non-empty string")
        if service_id not in nodes:
            unknown_ids.append(service_id)
            continue
        icon = raw_icon.strip()
        nodes[service_id]["icon"] = icon
        if service_id in services:
            services[service_id]["icon"] = icon

    if unknown_ids:
        fail("service icon catalog references unknown nodes: " + ", ".join(sorted(unknown_ids)))


DEPENDENCY_RELATION_TYPES = {
    "dependsOn", "consumesApi", "storesIn", "authenticatesVia", "routesTo", "automates",
}


def add_backstage_dependencies(
    nodes: dict[str, dict[str, Any]],
    relations: dict[tuple[str, str, str], dict[str, Any]],
) -> None:
    """Dérive chaque spec.dependsOn Backstage en relation dependsOn obligatoire.

    Backstage est l'autorité des dépendances ; une relation x-nabla de
    dépendance déjà déclarée pour la même paire garde son type et sa force
    (ex. optional). hostedBy, observedBy… ne couvrent pas la dépendance.
    """
    declared = {
        (item["source"], item["target"])
        for item in relations.values()
        if item["type"] in DEPENDENCY_RELATION_TYPES
    }
    for source, target, path in backstage_dependencies(ROOT):
        if source in nodes and target in nodes and (source, target) not in declared:
            declared.add((source, target))
            relations[(source, target, "dependsOn")] = {
                "source": source,
                "target": target,
                "type": "dependsOn",
                "strength": "required",
                "evidence": [f"{path}:spec.dependsOn"],
            }


def catalog_revision(
    services: dict[str, dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    relations: dict[tuple[str, str, str], dict[str, Any]],
) -> str:
    """Hash the complete generated catalog so metadata changes get a new revision."""
    material = {
        "services": [services[key] for key in sorted(services)],
        "nodes": [nodes[key] for key in sorted(nodes)],
        "relations": [relations[key] for key in sorted(relations)],
    }
    canonical = json.dumps(material, separators=(",", ":"), sort_keys=True)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def generate_catalog() -> tuple[dict[str, Any], dict[str, Any]]:
    nodes: dict[str, dict[str, Any]] = {}
    relations: dict[tuple[str, str, str], dict[str, Any]] = {}
    services: dict[str, dict[str, Any]] = {}
    load_static_topology(nodes, relations)
    load_compose_extensions(nodes, relations, services)
    add_backstage_dependencies(nodes, relations)
    apply_service_icons(nodes, services)

    known_nodes = set(nodes)
    for relation in relations.values():
        if relation["source"] not in known_nodes or relation["target"] not in known_nodes:
            fail(
                "topology relation references an unknown node: "
                f"{relation['source']} -> {relation['target']}"
            )

    topology = {
        "$schema": "./service-topology.schema.json",
        "version": 1,
        "name": "Nabla homelab declared topology",
        "nodes": [nodes[node_id] for node_id in sorted(nodes)],
        "relations": [relations[key] for key in sorted(relations)],
    }
    service_catalog = {
        "$schema": "./services.schema.json",
        "version": 1,
        "catalogRevision": catalog_revision(services, nodes, relations),
        "topologyVersion": topology["version"],
        "name": "Nabla homelab declared services",
        "services": [services[service_id] for service_id in sorted(services)],
    }
    return topology, service_catalog


def render_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _identity(item: dict[str, Any], key: str) -> str:
    """Safe diagnostic identity; never display URLs, credentials or payloads."""
    if key == "relations":
        return " -> ".join(str(item.get(part, "?")) for part in ("source", "target", "type"))
    return str(item.get("id", "?"))


def _drift_categories(current: str, expected: str) -> list[str]:
    """Explain generated artifact drift using only counts and public entity IDs."""
    try:
        recorded = json.loads(current)
        generated = json.loads(expected)
    except (json.JSONDecodeError, TypeError):
        return ["tracked generated file is absent or not valid JSON"]

    if not isinstance(recorded, dict) or not isinstance(generated, dict):
        return ["tracked generated file root is not a JSON object"]

    findings: list[str] = []
    if recorded.get("catalogRevision") != generated.get("catalogRevision"):
        if "catalogRevision" in generated:
            findings.append("catalogRevision changed")
    for key in ("nodes", "relations", "services"):
        old, new = recorded.get(key), generated.get(key)
        if not isinstance(old, list) or not isinstance(new, list):
            continue
        old_index = {_identity(v, key): v for v in old if isinstance(v, dict)}
        new_index = {_identity(v, key): v for v in new if isinstance(v, dict)}
        added = sorted(new_index.keys() - old_index.keys())
        removed = sorted(old_index.keys() - new_index.keys())
        changed = sorted(
            name for name in old_index.keys() & new_index.keys()
            if old_index[name] != new_index[name]
        )
        if old != new:
            findings.append(
                f"{key}: recorded={len(old)} expected={len(new)} "
                f"added={len(added)} removed={len(removed)} changed={len(changed)}"
            )
            # Names/IDs only; never show any service value or its URL.
            for label, values in (("added", added), ("removed", removed), ("changed", changed)):
                if values:
                    findings.append(f"{key}.{label}_ids={','.join(values[:5])}"
                                    + (" (more omitted)" if len(values) > 5 else ""))
    if not findings:
        findings.append("metadata or deterministic serialization differs")
    return findings


def check_output(path: Path, expected: str) -> bool:
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    if current == expected:
        return True
    print(
        f"{path.relative_to(ROOT)} is stale; run python scripts/generate-service-topology.py",
        file=sys.stderr,
    )
    for detail in _drift_categories(current, expected):
        print(f"  topology_drift: {detail}", file=sys.stderr)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if generated inventory or topology is stale",
    )
    args = parser.parse_args()
    try:
        topology, services = generate_catalog()
        expected_topology = render_json(topology)
        expected_services = render_json(services)
    except (OSError, subprocess.CalledProcessError, ValueError, yaml.YAMLError) as exc:
        print(f"service catalog generation failed: {exc}", file=sys.stderr)
        return 1
    if args.check:
        topology_ok = check_output(OUTPUT_TOPOLOGY, expected_topology)
        services_ok = check_output(OUTPUT_SERVICES, expected_services)
        if not topology_ok or not services_ok:
            return 1
        print("declared service catalog and topology are synchronized")
        return 0
    OUTPUT_TOPOLOGY.write_text(expected_topology, encoding="utf-8")
    OUTPUT_SERVICES.write_text(expected_services, encoding="utf-8")
    print(f"wrote {OUTPUT_TOPOLOGY.relative_to(ROOT)}")
    print(f"wrote {OUTPUT_SERVICES.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
