from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from nabla_ops.catalog_exports import (  # noqa: E402
    build_standard_artifacts,
    catalog_revision,
    cyclonedx_projection,
    load_backstage_entities,
    identity_mapping_projection,
    operator_inventory_projection,
)


class CatalogV2ExportTests(unittest.TestCase):
    def _fixture(self, root: Path) -> list[Path]:
        descriptor = root / "catalog-info.yaml"
        descriptor.write_text(
            """apiVersion: backstage.io/v1alpha1
kind: Resource
metadata:
  name: database
  title: Database
spec:
  type: database
  owner: group:default/nabla-platform
---
apiVersion: backstage.io/v1alpha1
kind: Component
metadata:
  name: api
  title: API
spec:
  type: service
  lifecycle: production
  owner: group:default/nabla-platform
  dependsOn:
    - resource:default/database
""",
            encoding="utf-8",
        )
        return [descriptor]

    def test_artifacts_share_one_catalog_revision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            artifacts = build_standard_artifacts(self._fixture(Path(tmp)))

        entities = artifacts["entities.json"]
        cdx = artifacts["homelab.cdx.json"]
        self.assertEqual(entities["schemaVersion"], 2)
        self.assertEqual(cdx["specVersion"], "1.7")
        self.assertEqual(
            cdx["metadata"]["properties"][0]["value"],
            entities["catalogRevision"],
        )

    def test_cyclonedx_preserves_resolved_dependency_graph(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entities = load_backstage_entities(self._fixture(Path(tmp)))
        cdx = cyclonedx_projection(entities)
        dependencies = {item["ref"]: item["dependsOn"] for item in cdx["dependencies"]}
        self.assertEqual(
            dependencies["component:default/api"],
            ["resource:default/database"],
        )
        self.assertEqual(dependencies["resource:default/database"], [])

    def test_route_intent_is_projected_on_the_owning_entity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            descriptor = self._fixture(root)[0]
            descriptor.write_text(
                descriptor.read_text(encoding="utf-8")
                + """---
apiVersion: backstage.io/v1alpha1
kind: Resource
metadata:
  name: truenas
  annotations:
    albandrieu.com/lan-address: 10.0.0.2
spec:
  type: host
  owner: group:default/nabla-platform
x-nabla:
  exposure:
    - name: admin
      protocol: HTTPS
      visibility: lan
      gatewayRef: resource:default/truenas
      backend: https://10.0.0.2:7000
  probePolicy:
    rank: 1
""",
                encoding="utf-8",
            )
            compose = root / "apps" / "api" / "compose.yml"
            compose.parent.mkdir(parents=True)
            compose.write_text(
                """name: api
x-nabla:
  deploymentUnit:
    probePolicy:
      rank: 0
      primaryEndpoint: component:default/api
services:
  api:
    profiles: [api]
    labels:
      com.albandrieu.nabla.entity-ref: component:default/api
    ports:
      - name: web
        target: 8080
        published: "${API_PORT:-8091}"
        app_protocol: http
    x-nabla:
      runtime:
        provider: truenas-app
        appId: api-app
        containerService: api
      exposure:
        - name: public
          hostnames: [api.example.test]
          protocol: HTTPS
          visibility: public
          gatewayRef: resource:default/truenas
          backendPort: web
          access:
            required: true
        - name: db
          entityRef: resource:default/database
          protocol: TCP
          visibility: lan
          gatewayRef: resource:default/truenas
          backend: tcp://10.0.0.2:5432
""",
                encoding="utf-8",
            )
            artifacts = build_standard_artifacts([descriptor], [compose], root)

        by_ref = {
            entity["entityRef"]: entity.get("x-nabla")
            for entity in artifacts["entities.json"]["entities"]
        }
        api = by_ref["component:default/api"]
        # No host_ip: the backend lives on the default deployment host.
        self.assertEqual(
            api["exposure"][0]["backend"],
            {"appProtocol": "http", "host": "10.0.0.2", "port": 8091},
        )
        self.assertEqual(api["probePolicy"], {"deploymentUnit": "api", "position": 0, "rank": 0})
        self.assertEqual(
            api["runtime"],
            {
                "provider": "truenas-app",
                "appId": "api-app",
                "containerService": "api",
                "composeProfiles": ["api"],
                "source": "apps/api/compose.yml#services/api",
            },
        )
        self.assertNotIn("runtime", by_ref["resource:default/database"])
        self.assertEqual(by_ref["resource:default/database"]["exposure"][0]["backend"]["port"], 5432)
        self.assertEqual(by_ref["resource:default/truenas"]["probePolicy"], {"position": 0, "rank": 1})
        self.assertEqual(
            by_ref["resource:default/truenas"]["exposure"][0]["source"], "catalog-info.yaml"
        )

    def test_one_entity_cannot_have_two_runtime_bindings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            descriptor = self._fixture(root)[0]
            compose = root / "apps" / "api" / "compose.yml"
            compose.parent.mkdir(parents=True)
            service = """    labels:
      com.albandrieu.nabla.entity-ref: component:default/api
    x-nabla:
      runtime:
        provider: truenas-app
        containerService: {name}
"""
            compose.write_text(
                "services:\n  api:\n" + service.format(name="api")
                + "  worker:\n" + service.format(name="worker"),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "runtime bound by"):
                build_standard_artifacts([descriptor], [compose], root)

    def test_compose_image_and_lts_policy_are_projected_on_the_runtime_entity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            descriptor = self._fixture(root)[0]
            compose = root / "apps" / "api" / "compose.yml"
            compose.parent.mkdir(parents=True)

            def write(image: str, policy: str = "      releasePolicy:\n        ltsProduct: redis\n") -> None:
                compose.write_text(
                    "services:\n  api:\n"
                    f"    image: {image}\n"
                    "    labels:\n      com.albandrieu.nabla.entity-ref: component:default/api\n"
                    "    x-nabla:\n      runtime:\n        provider: truenas-app\n        containerService: api\n"
                    + policy,
                    encoding="utf-8",
                )

            write("redis:${REDIS_TAG:-8.12.1}")
            entities = build_standard_artifacts([descriptor], [compose], root)["entities.json"]["entities"]
            api = next(e for e in entities if e["entityRef"] == "component:default/api")["x-nabla"]
            # Verbatim: the consumer resolves the default or reports UNKNOWN, the producer never guesses.
            self.assertEqual(api["runtime"]["image"], "redis:${REDIS_TAG:-8.12.1}")
            self.assertEqual(api["releasePolicy"], {"ltsProduct": "redis"})
            for image in ("redis:latest", "redis", "redis:${REDIS_TAG:-stable}"):
                with self.subTest(image=image):
                    write(image)
                    with self.assertRaisesRegex(ValueError, "pinned image"):
                        build_standard_artifacts([descriptor], [compose], root)
            write("redis@sha256:" + "a" * 64)
            build_standard_artifacts([descriptor], [compose], root)
            write("redis:8.12.1", "      releasePolicy:\n        ltsProduct: Redis LTS\n")
            with self.assertRaisesRegex(ValueError, "endoflife.date slug"):
                build_standard_artifacts([descriptor], [compose], root)

    def test_interpolated_image_upgrade_changes_all_four_revisions(self) -> None:
        # Renovate #900: an image-only update must invalidate every projection,
        # even when topology and identity bindings remain unchanged.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            descriptor = self._fixture(root)[0]
            compose = root / "apps" / "api" / "compose.yml"
            compose.parent.mkdir(parents=True)
            source_id = "apps/api/compose.yml#services/api"
            topology = {"version": 1, "name": "fixture", "nodes": [], "relations": []}
            declarations = {"catalogRevision": "native", "services": [
                {"id": "api", "sourcePath": "apps/api/compose.yml", "composeService": "api"},
            ]}

            def generate(image: str) -> dict:
                compose.write_text(
                    "services:\n  api:\n"
                    f"    image: {image}\n"
                    "    labels:\n      com.albandrieu.nabla.entity-ref: component:default/api\n"
                    "    x-nabla:\n      runtime:\n        provider: truenas-app\n        containerService: api\n",
                    encoding="utf-8",
                )
                artifacts = build_standard_artifacts([descriptor], [compose], root)
                catalog = artifacts["entities.json"]
                crosswalk = identity_mapping_projection(
                    catalog["entities"], [compose], root / "gatus.yml", root
                )
                artifacts["identity-map.json"] = crosswalk
                artifacts["operator-inventory.json"] = operator_inventory_projection(
                    catalog, crosswalk, topology, declarations
                )
                return artifacts

            old = generate("${API_IMAGE:-example/api:v0.9.0@sha256:" + "a" * 64 + "}")
            image = "${API_IMAGE:-example/api:v1.0.0@sha256:" + "b" * 64 + "}"
            new = generate(image)
            self.assertEqual(new, generate(image))

        revision = new["entities.json"]["catalogRevision"]
        self.assertNotEqual(revision, old["entities.json"]["catalogRevision"])
        for name in ("identity-map.json", "operator-inventory.json"):
            self.assertEqual(new[name]["catalogRevision"], revision)
            self.assertNotEqual(new[name]["catalogRevision"], old[name]["catalogRevision"])
        cdx = new["homelab.cdx.json"]
        self.assertEqual(cdx["metadata"]["properties"][0]["value"], revision)
        self.assertNotEqual(cdx["serialNumber"], old["homelab.cdx.json"]["serialNumber"])
        self.assertEqual(cdx["dependencies"], old["homelab.cdx.json"]["dependencies"])
        self.assertEqual(new["identity-map.json"]["mappings"], old["identity-map.json"]["mappings"])
        self.assertEqual(new["identity-map.json"]["mappings"][0]["sourceId"], source_id)
        self.assertEqual(new["operator-inventory.json"]["identityBindings"], {"api": "component:default/api"})
        self.assertEqual(new["operator-inventory.json"]["operatorRevision"], "native")
        api = next(e for e in new["entities.json"]["entities"] if e["entityRef"] == "component:default/api")
        self.assertEqual(api["x-nabla"]["runtime"]["image"], image)

    def test_generated_catalog_declares_lts_products_for_identifiable_images(self) -> None:
        # Décision du 20/12/2026 : la comparaison LTS couvre chaque image ayant un produit endoflife.date.
        entities = json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))["entities"]
        declared = {
            entity["entityRef"]: entity["x-nabla"]["releasePolicy"]["ltsProduct"]
            for entity in entities if (entity.get("x-nabla") or {}).get("releasePolicy")
        }
        expected = {
            "component:default/apisix": "apache-apisix",
            "component:default/bitcoind": "bitcoin-core",
            "component:default/clamav": "clamav",
            "component:default/dependency-track-api": "dependency-track",
            "component:default/graylog": "graylog",
            "component:default/hello-nginx": "nginx",
            "component:default/honeypot": "php",
            "component:default/keycloak": "keycloak",
            "component:default/nexus": "nexus",
            "component:default/postgresbackup": "postgresql",
            "component:default/sonarqube": "sonarqube-community",
            "component:default/squid": "squid",
            "resource:default/clickhouse": "clickhouse",
            "resource:default/influxdb": "influxdb",
            "resource:default/mongo": "mongodb",
            "resource:default/neo4j-security": "neo4j",
        }
        self.assertEqual({ref: declared.get(ref) for ref in expected}, expected)
        self.assertGreaterEqual(len(declared), 23)

    def test_generated_runtime_matches_every_legacy_service_binding(self) -> None:
        # P2.1.f : entities.json porte la jointure runtime de l'ex-services.json.
        legacy = json.loads((ROOT / "catalog/generated/operator-inventory.json").read_text(encoding="utf-8"))
        entities = json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))
        identity = json.loads((ROOT / "catalog/generated/identity-map.json").read_text(encoding="utf-8"))
        ref_by_source = {
            item["sourceId"]: item["entityRef"]
            for item in identity["mappings"] if item["sourceType"] == "compose"
        }
        runtime_by_ref = {
            entity["entityRef"]: entity.get("x-nabla", {}).get("runtime")
            for entity in entities["entities"]
        }
        checked = 0
        for row in legacy["services"]:
            if "runtime" not in row:
                continue
            ref = ref_by_source[f"{row['sourcePath']}#services/{row['composeService']}"]
            expected = {key: row["runtime"][key] for key in ("provider", "appId", "containerService", "namespace", "workload") if key in row["runtime"]}
            projected = dict(runtime_by_ref[ref] or {})
            projected.pop("source", None)
            projected.pop("composeProfiles", None)  # services.json keeps it out until Sample accepts it.
            projected.pop("image", None)  # V2-only: Sample /api/homelab/versions reads it, services.json never had it.
            self.assertEqual(projected, expected, ref)
            checked += 1
        self.assertGreater(checked, 100)

    def test_sentry_edge_runtime_is_bound_to_exact_truenas_app(self) -> None:
        # H17: the service name "nginx" is reused by multiple Apps, so a
        # containerService-only match creates a false binding_conflict in Sample.
        source = yaml.safe_load(
            (ROOT / "apps/sentry/compose.yml").read_text(encoding="utf-8")
        )
        service = source["services"]["nginx"]
        self.assertEqual(
            service["labels"]["com.albandrieu.nabla.entity-ref"],
            "component:default/sentry-edge",
        )
        self.assertEqual(
            service["x-nabla"]["runtime"],
            {
                "provider": "truenas-app",
                "appId": "sentry",
                "containerService": "nginx",
            },
        )
        exported = json.loads(
            (ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8")
        )
        edge = next(
            item for item in exported["entities"]
            if item["entityRef"] == "component:default/sentry-edge"
        )
        binding = edge["x-nabla"]["runtime"]
        self.assertEqual(binding["appId"], "sentry")
        self.assertEqual(binding["containerService"], "nginx")
        self.assertEqual(
            binding["source"], "apps/sentry/compose.yml#services/nginx"
        )

    def test_revision_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entities = load_backstage_entities(self._fixture(Path(tmp)))
        self.assertEqual(catalog_revision(entities), catalog_revision(list(reversed(entities))))

    def test_organizational_entities_are_not_software_services(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            files = self._fixture(Path(tmp))
            with files[0].open("a", encoding="utf-8") as stream:
                stream.write(
                    "\n---\napiVersion: backstage.io/v1alpha1\n"
                    "kind: System\nmetadata:\n  name: homelab\n"
                    "spec:\n  owner: group:default/nabla-platform\n"
                )
            entities = load_backstage_entities(files)
        cdx = cyclonedx_projection(entities)
        refs = {entry["bom-ref"] for entry in cdx["services"]}
        self.assertEqual(refs, {"component:default/api", "resource:default/database"})
        self.assertNotIn("system:default/homelab", refs)
        self.assertEqual(
            {entry["ref"] for entry in cdx["dependencies"]}, refs
        )

    def test_explicit_native_identity_crosswalk_and_unresolved_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entities = load_backstage_entities(self._fixture(root))
            compose = root / "apps" / "demo" / "compose.yml"
            compose.parent.mkdir(parents=True)
            compose.write_text(
                "services:\n  api:\n    labels:\n"
                "      com.albandrieu.nabla.entity-ref: component:default/api\n"
                "    x-nabla:\n      id: legacy-api\n"
                "  ignored:\n    image: example.invalid/ignored\n",
                encoding="utf-8",
            )
            gatus = root / "config" / "monitoring" / "gatus-endpoints.yml"
            gatus.parent.mkdir(parents=True)
            gatus.write_text(
                "endpoints:\n  - name: API\n    extra-labels:\n"
                "      nabla_monitor_id: api-health\n"
                "      nabla_service_id: api\n"
                "  - name: Unknown\n    extra-labels:\n"
                "      nabla_monitor_id: missing-probe\n"
                "      nabla_service_id: missing\n",
                encoding="utf-8",
            )
            result = identity_mapping_projection(entities, [compose], gatus, root)
        binding = {(e["sourceType"], e["sourceId"]): e["entityRef"]
                   for e in result["mappings"]}
        self.assertEqual(
            binding[("compose", "apps/demo/compose.yml#services/api")],
            "component:default/api",
        )
        self.assertEqual(binding[("gatus", "api-health")], "component:default/api")
        self.assertEqual(
            binding[("legacy-service-id", "legacy-api")], "component:default/api"
        )
        self.assertEqual(result["unresolved"][0]["sourceId"], "missing-probe")
        self.assertEqual(result["catalogRevision"], catalog_revision(entities))



if __name__ == "__main__":
    unittest.main()


class OperatorInventoryTests(unittest.TestCase):
    def test_native_graph_and_bindings_are_preserved_exactly(self) -> None:
        def read(path: str) -> dict:
            return json.loads((ROOT / path).read_text(encoding="utf-8"))

        catalog = read("catalog/generated/entities.json")
        crosswalk = read("catalog/generated/identity-map.json")
        import runpy

        topology, declarations = runpy.run_path(
            str(ROOT / "scripts/generate-service-topology.py")
        )["generate_catalog"]()
        expected = operator_inventory_projection(catalog, crosswalk, topology, declarations)
        generated = read("catalog/generated/operator-inventory.json")
        self.assertEqual(generated, expected)
        self.assertEqual(generated["catalogRevision"], catalog["catalogRevision"])
        self.assertEqual(generated["nodes"], topology["nodes"])
        self.assertEqual(generated["relations"], topology["relations"])
        self.assertEqual(generated["services"], declarations["services"])
        self.assertEqual(
            set(generated["identityBindings"]),
            {row["id"] for row in declarations["services"]},
        )

    def test_revision_mismatch_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "revision-matched"):
            operator_inventory_projection(
                {"schemaVersion": 2, "catalogRevision": "current"},
                {"catalogRevision": "old"},
                {},
                {},
            )
