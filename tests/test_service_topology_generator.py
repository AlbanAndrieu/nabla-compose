"""Focused tests for the declared service-topology generator contract."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate-service-topology.py"
SPEC = importlib.util.spec_from_file_location("generate_service_topology", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ServiceTopologyGeneratorTest(unittest.TestCase):
    def test_topology_refresh_recipe_is_opt_in_and_never_runs_on_truenas(self) -> None:
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        self.assertIn("topology-drift-check:", justfile)
        self.assertIn("topology-artifacts-refresh:", justfile)
        recipe = justfile.split("topology-artifacts-refresh:", 1)[1].split(
            "# Read-only Backstage", 1
        )[0]
        self.assertIn("$(id -u)", recipe)
        self.assertIn("$(pwd -P)", recipe)
        self.assertIn("/mnt/cpool/compose/nabla-compose", recipe)
        self.assertIn("git diff --quiet", recipe)
        self.assertIn("git branch --show-current", recipe)
        self.assertIn("scripts/generate-service-topology.py --check", recipe)
        self.assertIn("scripts/generate-service-consumers.py --check", recipe)
        self.assertIn("scripts/generate-catalog-v2-artifacts.py --check", recipe)
        self.assertNotIn("midclt ", recipe)
        self.assertNotIn("docker ", recipe)

    def test_gatus_config_permission_contract(self) -> None:
        # Generated Gatus config is not world-readable and the container
        # belongs to its owning TrueNAS apps group without DAC_OVERRIDE.
        text = (ROOT / "scripts" / "generate-service-consumers.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("if path == GATUS_OUTPUT:", text)
        self.assertIn("path.chmod(0o640)", text)
        compose = (ROOT / "apps" / "gatus" / "compose.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("group_add:", compose)
        self.assertIn("GATUS_CONFIG_GID:-568", compose)
        self.assertIn("no-new-privileges:true", compose)
        self.assertIn("cap_drop:", compose)

    def test_consumer_generator_error_handler_imports_subprocess(self) -> None:
        # Git failure must be reported, not masked by NameError.
        text = (ROOT / "scripts" / "generate-service-consumers.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("import subprocess", text)
        self.assertIn("subprocess.CalledProcessError", text)

    def test_generator_error_handler_imports_subprocess(self) -> None:
        # Previously a stale icon raised NameError in the exception handler.
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("import subprocess", source)
        self.assertNotIn('"openwebui-pipelines"', (ROOT / "catalog" / "service-icons.json").read_text(encoding="utf-8"))

    def test_tracked_compose_paths_include_root_suffix_variants(self) -> None:
        tracked = {path.as_posix() for path in MODULE.tracked_compose_paths()}
        self.assertIn("docker-compose-truenas.yml", tracked)
        self.assertIn("docker-compose-albandrieu.yml", tracked)
        self.assertIn("docker-compose.prod.yml", tracked)
        self.assertIn("compose.ai.yml", tracked)

    def test_shared_compose_discovery_supports_source_archives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "apps" / "demo").mkdir(parents=True)
            (root / "apps" / "demo" / "compose.yml").write_text(
                "services: {}\n",
                encoding="utf-8",
            )
            (root / "docker-compose.prod.yaml").write_text(
                "services: {}\n",
                encoding="utf-8",
            )
            (root / "not-compose.yml").write_text("value: true\n", encoding="utf-8")

            tracked = {
                path.as_posix() for path in MODULE.discover_compose_paths(root)
            }

        self.assertEqual(
            tracked,
            {"apps/demo/compose.yml", "docker-compose.prod.yaml"},
        )

    def test_hosted_by_is_a_supported_relation_type(self) -> None:
        relation = MODULE.topology_relation(
            {
                "target": "docker",
                "type": "hostedBy",
                "strength": "required",
                "description": "Workload is placed on the Docker runtime.",
            },
            "openwebui",
            "apps/openwebui/compose.yml",
            0,
            "fixture.relations[0]",
        )

        self.assertEqual(relation["source"], "openwebui")
        self.assertEqual(relation["target"], "docker")
        self.assertEqual(relation["type"], "hostedBy")
        self.assertEqual(relation["strength"], "required")
        self.assertTrue(relation["evidence"])

    def test_truenas_compose_runtime_derives_hosted_by_docker(self) -> None:
        relation = MODULE.runtime_placement_relation(
            {
                "id": "openwebui",
                "composeService": "openwebui",
                "runtime": {
                    "provider": "truenas-app",
                    "containerService": "openwebui",
                },
            },
            "apps/openwebui/compose.yml",
        )

        self.assertIsNotNone(relation)
        assert relation is not None
        self.assertEqual(
            (relation["source"], relation["target"], relation["type"]),
            ("openwebui", "docker", "hostedBy"),
        )
        self.assertEqual(relation["strength"], "required")
        self.assertEqual(
            relation["evidence"],
            [
                "apps/openwebui/compose.yml:"
                "openwebui.x-nabla.runtime.containerService"
            ],
        )

    def test_truenas_app_id_runtime_derives_hosted_by_docker(self) -> None:
        relation = MODULE.runtime_placement_relation(
            {
                "id": "native-app",
                "composeService": "native-app",
                "runtime": {"provider": "truenas-app", "appId": "native-app"},
            },
            "apps/native/compose.yml",
        )

        self.assertIsNotNone(relation)
        assert relation is not None
        self.assertEqual(
            (relation["source"], relation["target"], relation["type"]),
            ("native-app", "docker", "hostedBy"),
        )
        self.assertEqual(
            relation["evidence"],
            ["apps/native/compose.yml:native-app.x-nabla.runtime.appId"],
        )

    def test_document_level_relation_requires_explicit_source(self) -> None:
        relation = MODULE.document_topology_relation(
            {
                "source": "docker",
                "target": "truenas",
                "type": "hostedBy",
                "strength": "required",
            },
            "apps/homarr/compose.yml",
            0,
            "fixture.x-nabla.relations[0]",
        )

        self.assertEqual(
            (relation["source"], relation["target"], relation["type"]),
            ("docker", "truenas", "hostedBy"),
        )

    def test_undeclared_compose_helpers_do_not_become_catalog_nodes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            relative_path = Path("apps/fixture/compose.yml")
            compose_path = root / relative_path
            compose_path.parent.mkdir(parents=True)
            compose_path.write_text(
                """
services:
  declared:
    image: example/declared:latest
    x-nabla:
      id: declared
      name: Declared service
      kind: application
      category: test
      runtime:
        provider: truenas-app
        containerService: declared
  helper:
    image: example/helper:latest
    depends_on:
      - declared
""".lstrip(),
                encoding="utf-8",
            )

            nodes: dict[str, dict] = {}
            relations: dict[tuple[str, str, str], dict] = {}
            services: dict[str, dict] = {}
            with (
                patch.object(MODULE, "ROOT", root),
                patch.object(
                    MODULE,
                    "tracked_compose_paths",
                    return_value=[relative_path],
                ),
            ):
                MODULE.load_compose_extensions(nodes, relations, services)

        self.assertEqual(set(nodes), {"declared"})
        self.assertEqual(set(services), {"declared"})
        self.assertNotIn("helper", nodes)
        self.assertNotIn("helper", services)
        self.assertIn(("declared", "docker", "hostedBy"), relations)

    def test_backstage_topology_derives_node_fields_from_entity_metadata(self) -> None:
        descriptor = """
apiVersion: backstage.io/v1alpha1
kind: Resource
metadata:
  name: fixture
  title: Fixture service
  description: Described once, in Backstage.
  labels:
    albandrieu.com/operational-state: planned
    albandrieu.com/operational-criticality: high
spec:
  type: service
x-nabla:
  topology:
    kind: application
    category: test
    runtime:
      provider: external
  relations:
  - target: host
    type: hostedBy
    strength: required
""".lstrip()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "catalog").mkdir()
            catalog = root / "catalog" / "catalog-info.yaml"
            catalog.write_text(descriptor, encoding="utf-8")
            nodes: dict[str, dict] = {}
            relations: dict[tuple[str, str, str], dict] = {}
            with patch.object(MODULE, "ROOT", root):
                MODULE.load_backstage_topology(nodes, relations)
                # Le nom vient de metadata.title : le redéclarer est refusé.
                catalog.write_text(
                    descriptor.replace("    kind: application", "    name: Copy\n    kind: application"),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(ValueError, "must not redeclare Backstage fields: name"):
                    MODULE.load_backstage_topology({}, {})

        self.assertEqual(
            nodes["fixture"],
            {
                "id": "fixture",
                "name": "Fixture service",
                "kind": "application",
                "category": "test",
                "sourcePath": "catalog/catalog-info.yaml",
                "description": "Described once, in Backstage.",
                "criticality": "high",
                "status": "planned",
                "runtime": {"provider": "external"},
            },
        )
        relation = relations[("fixture", "host", "hostedBy")]
        self.assertEqual(relation["evidence"], ["catalog/catalog-info.yaml:x-nabla.relations[0]"])

    def test_each_tracked_app_compose_declares_a_catalog_service_or_overlay(self) -> None:
        missing: list[str] = []
        tracked = set(MODULE.tracked_compose_paths())

        for relative_path in tracked:
            if not relative_path.parts or relative_path.parts[0] != "apps":
                continue
            document = MODULE.yaml.safe_load(
                (ROOT / relative_path).read_text(encoding="utf-8")
            ) or {}
            services = document.get("services", {}) if isinstance(document, dict) else {}
            declared = isinstance(services, dict) and any(
                isinstance(service, dict)
                and isinstance(service.get("x-nabla"), dict)
                for service in services.values()
            )
            top_extension = document.get("x-nabla", {})
            overlay_of = (
                top_extension.get("overlayOf")
                if isinstance(top_extension, dict)
                else None
            )
            overlay = (
                isinstance(overlay_of, str)
                and relative_path.parent / overlay_of in tracked
            )
            if not declared and not overlay:
                missing.append(relative_path.as_posix())

        self.assertEqual(
            missing,
            [],
            "Every tracked apps/* Compose definition must declare at least one "
            "x-nabla catalog service or an explicit tracked overlayOf",
        )

    def test_presentation_role_and_criticality_propagate_to_service(self) -> None:
        metadata = {
            "id": "vaultwarden",
            "name": "Vaultwarden",
            "kind": "security-app",
            "category": "security",
            "presentationRole": "service",
            "criticality": "medium",
            "runtime": {
                "provider": "truenas-app",
                "containerService": "vaultwarden",
            },
        }

        node = MODULE.topology_node(
            metadata,
            "apps/vaultwarden/compose.yml",
            "fixture.x-nabla",
        )
        service = MODULE.declared_service(
            metadata,
            "apps/vaultwarden/compose.yml",
            "vaultwarden",
            "fixture.x-nabla",
        )

        self.assertEqual(node["presentationRole"], "service")
        self.assertEqual(node["criticality"], "medium")
        self.assertEqual(service["presentationRole"], "service")
        self.assertEqual(service["criticality"], "medium")

    def test_service_status_propagates_and_missing_status_is_backward_compatible(self) -> None:
        base = {
            "id": "fixture",
            "name": "Fixture",
            "kind": "application",
            "category": "test",
            "runtime": {
                "provider": "truenas-app",
                "containerService": "fixture",
            },
        }

        planned = {**base, "status": "planned"}
        node = MODULE.topology_node(
            planned, "apps/fixture/compose.yml", "fixture.x-nabla"
        )
        service = MODULE.declared_service(
            planned,
            "apps/fixture/compose.yml",
            "fixture",
            "fixture.x-nabla",
        )
        legacy = MODULE.topology_node(
            base, "apps/fixture/compose.yml", "fixture.x-nabla"
        )

        self.assertEqual(node["status"], "planned")
        self.assertEqual(service["status"], "planned")
        self.assertNotIn("status", legacy)

        with self.assertRaisesRegex(ValueError, "status must be one of"):
            MODULE.topology_node(
                {**base, "status": "retired"},
                "apps/fixture/compose.yml",
                "fixture.x-nabla",
            )

    def test_lifecycle_metadata_propagates_to_node_and_service(self) -> None:
        metadata = {
            "id": "docker-socket-proxy",
            "name": "Docker Socket Proxy",
            "kind": "security-proxy",
            "category": "infrastructure",
            "lifecycle": {"phase": "bootstrap-runtime", "priority": 0},
            "runtime": {
                "provider": "truenas-app",
                "containerService": "docker-socket-proxy",
            },
        }

        node = MODULE.topology_node(
            metadata,
            "docker-compose.yml",
            "fixture.x-nabla",
        )
        service = MODULE.declared_service(
            metadata,
            "docker-compose.yml",
            "docker-socket-proxy",
            "fixture.x-nabla",
        )

        expected = {"phase": "bootstrap-runtime", "priority": 0}
        self.assertEqual(node["lifecycle"], expected)
        self.assertEqual(service["lifecycle"], expected)

        non_blocking = {
            **metadata,
            "lifecycle": {
                "phase": "foundation",
                "priority": 10,
                "blocksLaterWaves": False,
            },
        }
        non_blocking_node = MODULE.topology_node(
            non_blocking,
            "apps/vaultwarden/compose.yml",
            "fixture.x-nabla",
        )
        self.assertEqual(
            non_blocking_node["lifecycle"],
            {
                "phase": "foundation",
                "priority": 10,
                "blocksLaterWaves": False,
            },
        )

    def test_invalid_lifecycle_metadata_is_rejected(self) -> None:
        base = {
            "id": "fixture",
            "name": "Fixture",
            "kind": "application",
            "category": "test",
        }

        with self.assertRaisesRegex(ValueError, "lifecycle.phase must be one of"):
            MODULE.topology_node(
                {
                    **base,
                    "lifecycle": {"phase": "magic", "priority": 10},
                },
                "apps/fixture/compose.yml",
                "fixture.x-nabla",
            )

        for invalid_priority in (True, "10", -1, 1001):
            with self.subTest(priority=invalid_priority):
                with self.assertRaisesRegex(ValueError, "lifecycle.priority"):
                    MODULE.topology_node(
                        {
                            **base,
                            "lifecycle": {
                                "phase": "applications",
                                "priority": invalid_priority,
                            },
                        },
                        "apps/fixture/compose.yml",
                        "fixture.x-nabla",
                    )

        with self.assertRaisesRegex(
            ValueError, "lifecycle.blocksLaterWaves must be a boolean"
        ):
            MODULE.topology_node(
                {
                    **base,
                    "lifecycle": {
                        "phase": "applications",
                        "priority": 50,
                        "blocksLaterWaves": "false",
                    },
                },
                "apps/fixture/compose.yml",
                "fixture.x-nabla",
            )

    def test_core_role_is_normalized_to_critical(self) -> None:
        metadata = {
            "id": "kubernetes",
            "name": "Kubernetes",
            "kind": "orchestrator",
            "category": "infrastructure",
            "presentationRole": "core",
        }

        node = MODULE.topology_node(
            metadata,
            "catalog/catalog-info.yaml",
            "fixture.x-nabla",
        )

        self.assertEqual(node["presentationRole"], "core")
        self.assertEqual(node["criticality"], "critical")

    def test_core_role_rejects_noncritical_criticality(self) -> None:
        metadata = {
            "id": "kubernetes",
            "name": "Kubernetes",
            "kind": "orchestrator",
            "category": "infrastructure",
            "presentationRole": "core",
            "criticality": "high",
        }

        with self.assertRaisesRegex(
            ValueError,
            "criticality must be critical when presentationRole is core",
        ):
            MODULE.topology_node(
                metadata,
                "catalog/catalog-info.yaml",
                "fixture.x-nabla",
            )

    def test_standard_is_not_a_valid_criticality(self) -> None:
        metadata = {
            "id": "fixture",
            "name": "Fixture",
            "kind": "application",
            "category": "test",
            "criticality": "standard",
        }

        with self.assertRaisesRegex(ValueError, "criticality must be one of"):
            MODULE.topology_node(
                metadata,
                "apps/fixture/compose.yml",
                "fixture.x-nabla",
            )

    def test_invalid_presentation_metadata_is_rejected(self) -> None:
        base = {
            "id": "fixture",
            "name": "Fixture",
            "kind": "application",
            "category": "test",
        }

        with self.assertRaisesRegex(ValueError, "presentationRole must be one of"):
            MODULE.topology_node(
                {**base, "presentationRole": "dashboard-only"},
                "apps/fixture/compose.yml",
                "fixture.x-nabla",
            )

        with self.assertRaisesRegex(ValueError, "criticality must be one of"):
            MODULE.topology_node(
                {**base, "criticality": "catastrophic"},
                "apps/fixture/compose.yml",
                "fixture.x-nabla",
            )

    def test_security_functions_propagate_to_node_and_service(self) -> None:
        metadata = {
            "id": "security-fixture",
            "name": "Security fixture",
            "kind": "security-control",
            "category": "security",
            "securityFunctions": ["protect", "detect", "respond"],
            "runtime": {
                "provider": "truenas-app",
                "containerService": "security-fixture",
            },
        }

        node = MODULE.topology_node(
            metadata,
            "apps/security-fixture/compose.yml",
            "fixture.x-nabla",
        )
        service = MODULE.declared_service(
            metadata,
            "apps/security-fixture/compose.yml",
            "security-fixture",
            "fixture.x-nabla",
        )

        expected = ["protect", "detect", "respond"]
        self.assertEqual(node["securityFunctions"], expected)
        self.assertEqual(service["securityFunctions"], expected)

    def test_invalid_security_function_is_rejected(self) -> None:
        metadata = {
            "id": "security-fixture",
            "name": "Security fixture",
            "kind": "security-control",
            "category": "security",
            "securityFunctions": ["protect", "prevent"],
        }

        with self.assertRaisesRegex(ValueError, r"securityFunctions\[1\] must be one of"):
            MODULE.topology_node(
                metadata,
                "apps/security-fixture/compose.yml",
                "fixture.x-nabla",
            )

    def test_security_functions_require_non_empty_unique_list(self) -> None:
        base = {
            "id": "security-fixture",
            "name": "Security fixture",
            "kind": "security-control",
            "category": "security",
        }

        for invalid in ("protect", []):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(
                    ValueError,
                    "securityFunctions must be a non-empty list",
                ):
                    MODULE.topology_node(
                        {**base, "securityFunctions": invalid},
                        "apps/security-fixture/compose.yml",
                        "fixture.x-nabla",
                    )

        with self.assertRaisesRegex(
            ValueError,
            "securityFunctions must not contain duplicates",
        ):
            MODULE.topology_node(
                {**base, "securityFunctions": ["detect", "detect"]},
                "apps/security-fixture/compose.yml",
                "fixture.x-nabla",
            )

    def test_truenas_vm_runtime_requires_explicit_instances(self) -> None:
        metadata = {
            "id": "talos",
            "name": "Talos Linux",
            "kind": "kubernetes-os",
            "category": "infrastructure",
            "runtime": {
                "provider": "truenas-vm",
                "instances": ["taloscp01", "taloswk01", "taloswk02"],
            },
            "monitoring": {
                "type": "provider",
                "target": "truenas:vm.query",
            },
        }

        node = MODULE.topology_node(
            metadata,
            "catalog/catalog-info.yaml",
            "fixture",
        )

        self.assertEqual(node["runtime"]["provider"], "truenas-vm")
        self.assertEqual(
            node["runtime"]["instances"],
            ["taloscp01", "taloswk01", "taloswk02"],
        )
        self.assertEqual(node["monitoring"]["type"], "provider")

    def test_truenas_vm_runtime_rejects_missing_instances(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires instances"):
            MODULE.topology_node(
                {
                    "id": "talos",
                    "name": "Talos Linux",
                    "kind": "kubernetes-os",
                    "category": "infrastructure",
                    "runtime": {"provider": "truenas-vm"},
                },
                "catalog/catalog-info.yaml",
                "fixture",
            )

    def test_kubernetes_runtime_keeps_namespace_and_workload(self) -> None:
        node = MODULE.topology_node(
            {
                "id": "keycloak",
                "name": "Keycloak",
                "kind": "identity-provider",
                "category": "security",
                "runtime": {
                    "provider": "kubernetes",
                    "namespace": "keycloak",
                    "workload": "keycloak",
                },
            },
            "apps/keycloak/compose.yml",
            "fixture",
        )

        self.assertEqual(
            node["runtime"],
            {"provider": "kubernetes", "namespace": "keycloak", "workload": "keycloak"},
        )

    def test_kubernetes_runtime_rejects_missing_workload(self) -> None:
        with self.assertRaisesRegex(ValueError, "requires namespace and workload"):
            MODULE.topology_node(
                {
                    "id": "keycloak",
                    "name": "Keycloak",
                    "kind": "identity-provider",
                    "category": "security",
                    "runtime": {"provider": "kubernetes", "namespace": "keycloak"},
                },
                "apps/keycloak/compose.yml",
                "fixture",
            )

    def test_unknown_relation_type_is_rejected_before_generation(self) -> None:
        with self.assertRaisesRegex(ValueError, "type must be one of"):
            MODULE.topology_relation(
                {
                    "target": "docker",
                    "type": "inventedByUI",
                    "strength": "required",
                },
                "openwebui",
                "apps/openwebui/compose.yml",
                0,
                "fixture.relations[0]",
            )


if __name__ == "__main__":
    unittest.main()
