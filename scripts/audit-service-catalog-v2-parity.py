"""Audit catalog-v2 migration coverage without changing runtime state."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from nabla_ops.business_criticality import (  # noqa: E402
    business_continuity_coverage_errors,
    business_continuity_errors,
    business_criticality_inventory,
    effective_dependency_criticality_inventory,
)
from nabla_ops.catalog_v2 import (  # noqa: E402
    backstage_compose_dependency_duplicates,
    backstage_entity_ref,
    backstage_graph_errors,
    backstage_runtime_binding_errors,
    build_parity_report,
    compatibility_relation_debt,
    desired_exposure_errors,
    merged_legacy_rows,
    preparation_errors,
    route_intent_parity,
)
from nabla_ops.compose_paths import app_catalog_descriptors  # noqa: E402
from nabla_ops.compose_paths import tracked_compose_paths as discover_compose_paths  # noqa: E402

LEGACY_CATALOG = ROOT / "catalog" / "homelab-services.json"
EXPOSURE_OVERRIDES = ROOT / "catalog" / "homelab-exposure-overrides.json"
GENERATED_CATALOG = ROOT / "catalog" / "generated" / "operator-inventory.json"
GENERATED_ENTITIES = ROOT / "catalog" / "generated" / "entities.json"
BUSINESS_CRITICALITY_POLICY = ROOT / "catalog" / "business-criticality-policy.yaml"


def _tracked_compose_paths() -> list[Path]:
    """Return absolute Compose paths from the shared archive-aware discovery."""
    return [ROOT / path for path in discover_compose_paths(ROOT)]


def _backstage_entities() -> list[dict]:
    paths = [ROOT / "catalog" / "catalog-info.yaml"]
    paths.extend(app_catalog_descriptors(ROOT))
    result: list[dict] = []
    for path in paths:
        if not path.exists():
            continue
        for index, payload in enumerate(
            yaml.safe_load_all(path.read_text(encoding="utf-8"))
        ):
            if payload is None:
                continue
            if not isinstance(payload, dict):
                raise ValueError(
                    f"{path.relative_to(ROOT)} document {index} must be a mapping"
                )
            result.append(payload)
    return result


def _label_map(service: dict) -> dict[str, str]:
    raw = service.get("labels") or {}
    if isinstance(raw, dict):
        return {str(key): str(value) for key, value in raw.items()}
    result: dict[str, str] = {}
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and "=" in item:
                key, value = item.split("=", 1)
                result[key] = value
    return result


def _compose_entity_dependencies() -> list[dict]:
    result: list[dict] = []
    paths = _tracked_compose_paths()
    for path in paths:
        if not path.exists():
            continue
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        services = payload.get("services")
        if not isinstance(services, dict):
            continue

        refs: dict[str, str] = {}
        for service_name, service in services.items():
            if not isinstance(service, dict):
                continue
            entity_ref = _label_map(service).get(
                "com.albandrieu.nabla.entity-ref",
                "",
            ).strip()
            if entity_ref:
                refs[str(service_name)] = entity_ref

        for service_name, service in services.items():
            if not isinstance(service, dict):
                continue
            source_ref = refs.get(str(service_name))
            if not source_ref:
                continue
            raw = service.get("depends_on")
            if isinstance(raw, dict):
                targets = list(raw)
            elif isinstance(raw, list):
                targets = [str(value) for value in raw]
            else:
                continue
            for target_name in targets:
                target_ref = refs.get(str(target_name))
                if not target_ref:
                    continue
                result.append(
                    {
                        "sourcePath": path.relative_to(ROOT).as_posix(),
                        "sourceEntityRef": source_ref,
                        "targetEntityRef": target_ref,
                    }
                )
    return result


def _compose_entity_bindings() -> list[dict]:
    result: list[dict] = []
    paths = _tracked_compose_paths()
    for path in paths:
        if not path.exists():
            continue
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        services = payload.get("services")
        if not isinstance(services, dict):
            continue
        for service_name, service in services.items():
            if not isinstance(service, dict):
                continue
            entity_ref = _label_map(service).get(
                "com.albandrieu.nabla.entity-ref",
                "",
            ).strip()
            if not entity_ref:
                continue
            result.append(
                {
                    "sourcePath": path.relative_to(ROOT).as_posix(),
                    "composeService": str(service_name),
                    "entityRef": entity_ref,
                }
            )
    return result


def _compose_relation_bindings() -> list[dict]:
    result: list[dict] = []
    paths = _tracked_compose_paths()
    for path in paths:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        services = payload.get("services")
        if not isinstance(services, dict):
            continue
        for service_name, service in services.items():
            if not isinstance(service, dict):
                continue
            entity_ref = _label_map(service).get(
                "com.albandrieu.nabla.entity-ref",
                "",
            )
            metadata = service.get("x-nabla")
            relations = metadata.get("relations") if isinstance(metadata, dict) else None
            if not entity_ref or not isinstance(relations, list):
                continue
            result.append(
                {
                    "sourcePath": path.relative_to(ROOT).as_posix(),
                    "composeService": str(service_name),
                    "entityRef": entity_ref,
                    "relations": relations,
                }
            )
    return result


def _compose_exposure_bindings() -> list[dict]:
    result: list[dict] = []
    paths = [
        path
        for path in _tracked_compose_paths()
        if path.relative_to(ROOT).parts[:1] == ("apps",)
    ]
    for path in paths:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        services = payload.get("services")
        if not isinstance(services, dict):
            continue
        for service_name, service in services.items():
            if not isinstance(service, dict):
                continue
            metadata = service.get("x-nabla")
            exposure = metadata.get("exposure") if isinstance(metadata, dict) else None
            if exposure is None:
                continue

            named_ports: list[str] = []
            raw_ports = service.get("ports")
            if isinstance(raw_ports, list):
                for port in raw_ports:
                    if isinstance(port, dict):
                        name = str(port.get("name") or "").strip()
                        if name:
                            named_ports.append(name)

            result.append(
                {
                    "sourcePath": path.relative_to(ROOT).as_posix(),
                    "composeService": str(service_name),
                    "entityRef": _label_map(service).get(
                        "com.albandrieu.nabla.entity-ref",
                        "",
                    ),
                    "namedPorts": sorted(set(named_ports)),
                    "exposure": exposure,
                }
            )
    for path in [ROOT / "catalog" / "catalog-info.yaml", *app_catalog_descriptors(ROOT)]:
        for entity in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            exposure = ((entity or {}).get("x-nabla") or {}).get("exposure")
            if exposure is None:
                continue
            result.append(
                {
                    "sourcePath": path.relative_to(ROOT).as_posix(),
                    "composeService": entity["metadata"]["name"],
                    "entityRef": backstage_entity_ref(entity),
                    "namedPorts": [],
                    "exposure": exposure,
                }
            )
    return result


def _load_yaml_mapping(path: Path) -> dict:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.relative_to(ROOT)} must contain a YAML object")
    return payload


def _load(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.relative_to(ROOT)} must contain a JSON object")
    return payload


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail only on unclassified fields, malformed sources or orphan overrides",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the complete machine-readable parity inventory",
    )
    parser.add_argument(
        "--debt-json",
        action="store_true",
        help="print only the Backstage materialization debt inventory",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write the deterministic JSON report to this path",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        backstage_entities = _backstage_entities()
        report = build_parity_report(
            _load(LEGACY_CATALOG),
            _load(EXPOSURE_OVERRIDES),
            _load(GENERATED_CATALOG),
            backstage_entities,
        )
        report["errors"] = sorted(
            set(report["errors"]) | set(backstage_graph_errors(backstage_entities))
        )
        runtime_binding_errors = backstage_runtime_binding_errors(
            _load(GENERATED_CATALOG),
            backstage_entities,
            _compose_entity_bindings(),
        )
        report["errors"] = sorted(
            set(report["errors"]) | set(runtime_binding_errors)
        )
        report["summary"]["runtimeBindingErrors"] = len(runtime_binding_errors)
        compose_dependencies = _compose_entity_dependencies()
        dependency_duplicates = backstage_compose_dependency_duplicates(
            backstage_entities,
            compose_dependencies,
        )
        report["errors"] = sorted(
            set(report["errors"]) | set(dependency_duplicates)
        )
        report["summary"]["sameProjectDependencyDuplicates"] = len(
            dependency_duplicates
        )
        exposure_errors = desired_exposure_errors(
            backstage_entities,
            _compose_exposure_bindings(),
        )
        report["errors"] = sorted(set(report["errors"]) | set(exposure_errors))
        report["summary"]["desiredExposureSpecErrors"] = len(exposure_errors)
        route_mismatches = route_intent_parity(
            merged_legacy_rows(_load(LEGACY_CATALOG), _load(EXPOSURE_OVERRIDES)),
            _load(GENERATED_ENTITIES)["entities"],
        )
        report["routeIntentParityMismatches"] = route_mismatches
        report["summary"]["routeIntentParityMismatches"] = len(route_mismatches)
        report["errors"] = sorted(set(report["errors"]) | set(route_mismatches))

        business_policy = _load_yaml_mapping(BUSINESS_CRITICALITY_POLICY)
        business_inventory = business_criticality_inventory(
            backstage_entities,
            business_policy,
        )
        business_errors = business_continuity_errors(
            backstage_entities,
            business_policy,
        )
        business_coverage_errors = business_continuity_coverage_errors(
            backstage_entities,
            business_policy,
            compose_dependencies,
        )
        report["errors"] = sorted(
            set(report["errors"])
            | set(business_errors)
            | set(business_coverage_errors)
        )
        report["businessCriticality"] = business_inventory
        report["summary"]["businessCriticalityProfiles"] = len(business_inventory)
        report["summary"]["businessCriticalityErrors"] = len(business_errors)
        report["summary"]["businessCriticalityCoverageErrors"] = len(
            business_coverage_errors
        )
        report["summary"]["businessCriticalityByLevel"] = {
            level: sum(
                item["calculated"] == level
                for item in business_inventory
            )
            for level in ("critical", "high", "medium", "low")
        }

        if business_errors or business_coverage_errors:
            effective_inventory: list[dict] = []
        else:
            effective_inventory = effective_dependency_criticality_inventory(
                backstage_entities,
                business_policy,
            )
        report["effectiveDependencyCriticality"] = effective_inventory
        report["summary"]["effectiveDependencyCriticalityElevated"] = sum(
            item["elevatedByDependencies"]
            for item in effective_inventory
        )

        relation_debt = compatibility_relation_debt(
            backstage_entities,
            _compose_relation_bindings(),
        )
        report["compatibilityRelationDebt"] = relation_debt
        report["summary"]["compatibilityRelationDebt"] = len(relation_debt)
        if relation_debt:
            report["cutoverBlockers"].append(
                "legacy x-nabla relations still duplicate canonical Backstage dependencies"
            )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"error: catalog-v2 parity audit failed: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        output = args.output if args.output.is_absolute() else ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")

    if args.debt_json:
        summary = report["summary"]
        debt_payload = {
            "version": 1,
            "total": summary["backstageMaterializationDebt"],
            "byState": summary["backstageMaterializationDebtByState"],
            "byCriticality": summary["backstageMaterializationDebtByCriticality"],
            "services": report["backstageMaterializationDebt"],
        }
        print(json.dumps(debt_payload, indent=2, sort_keys=True))
    elif args.json:
        print(rendered, end="")
    else:
        summary = report["summary"]
        debt_by_criticality = json.dumps(
            summary["backstageMaterializationDebtByCriticality"],
            sort_keys=True,
            separators=(",", ":"),
        )
        print(
            "catalog-v2 preparation:"
            f" legacy={summary['legacyServices']}"
            f" overrides={summary['exposureOverrides']}"
            f" explicit-id={summary['explicitIdMatches']}"
            f" slug-debt={summary['legacySlugMatches']}"
            f" name-debt={summary['legacyNameMatches']}"
            f" unmapped={summary['unmappedServices']}"
            f" backstage={summary['backstageEntities']}"
            f" materialized={summary['backstageMaterializedEntries']}"
            f" backstage-debt={summary['backstageMaterializationDebt']}"
            f" backstage-debt-by-criticality={debt_by_criticality}"
            f" identity-ready={summary['identityReadyEntries']}"
            f" runtime-binding-errors={summary['runtimeBindingErrors']}"
            f" same-project-dependency-duplicates={summary['sameProjectDependencyDuplicates']}"
            f" relation-debt={summary['compatibilityRelationDebt']}"
            f" exposure-spec-errors={summary['desiredExposureSpecErrors']}"
            f" business-bia={summary['businessCriticalityProfiles']}"
            f" business-bia-errors={summary['businessCriticalityErrors']}"
            f" business-bia-coverage-errors={summary['businessCriticalityCoverageErrors']}"
            f" dependency-elevated={summary['effectiveDependencyCriticalityElevated']}"
            f" desired-exposure={summary['desiredExposureEntries']}"
        )
        if summary["identityDebt"]:
            print(
                "warning:"
                f" {summary['identityDebt']} legacy entries still require stable"
                " v2 identity review before destructive cutover",
                file=sys.stderr,
            )
        if summary["backstageMaterializationDebt"]:
            print(
                "warning:"
                f" {summary['backstageMaterializationDebt']} generated services"
                " still require Backstage materialization",
                file=sys.stderr,
            )
        if summary["compatibilityRelationDebt"]:
            print(
                "warning:"
                f" {summary['compatibilityRelationDebt']} legacy relation copies remain"
                " temporarily for v1 compatibility",
                file=sys.stderr,
            )

    errors = preparation_errors(report)
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1 if args.check else 0

    if args.check and not (args.json or args.debt_json):
        print("catalog-v2 preparation coverage: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
