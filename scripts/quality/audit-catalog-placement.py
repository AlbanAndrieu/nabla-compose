#!/usr/bin/env python3
"""Read declared physical placement from the existing V2 operator inventory.

No LAN, no new catalog schema, no infrastructure reads, no runtime claim.
Host node-to-Resource bindings are explicit operator inputs, not inferred names.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from nabla_ops.catalog_exports import catalog_revision  # noqa: E402


def declared_placement(
    catalog: dict[str, Any],
    crosswalk: dict[str, Any],
    inventory: dict[str, Any],
    hosts: dict[str, str],
) -> tuple[dict[str, dict[str, list[str]]], dict[str, dict[str, list[str]]]]:
    """Report one shortest hostedBy chain per explicit host for bound entities."""
    revision = catalog_revision(catalog["entities"])
    if (
        catalog.get("schemaVersion") != 2
        or catalog.get("model") != "backstage"
        or crosswalk.get("model") != "backstage-identity-crosswalk"
        or inventory.get("schemaVersion") != 2
        or inventory.get("model") != "backstage-operator-inventory"
        or any(artifact.get("catalogRevision") != revision for artifact in (catalog, crosswalk, inventory))
    ):
        raise ValueError("catalog artifacts are not revision-matched V2")
    refs = {entity["entityRef"]: entity["kind"] for entity in catalog["entities"]}
    if len(refs) != len(catalog["entities"]):
        raise ValueError("duplicate catalog entity reference")
    nodes = {node["id"] for node in inventory["nodes"]}
    if len(nodes) != len(inventory["nodes"]):
        raise ValueError("duplicate topology node")
    bindings = inventory["identityBindings"]
    compose = {}
    for item in crosswalk["mappings"]:
        if item["sourceType"] == "compose":
            if item["sourceId"] in compose or item["entityRef"] not in refs:
                raise ValueError("invalid or duplicate Compose binding")
            compose[item["sourceId"]] = item["entityRef"]
    expected = {}
    for service in inventory["services"]:
        source = f"{service['sourcePath']}#services/{service['composeService']}"
        if service["id"] in expected or source not in compose:
            raise ValueError("missing or duplicate service binding")
        expected[service["id"]] = compose[source]
    if bindings != expected or not set(bindings).issubset(nodes):
        raise ValueError("operator inventory does not match explicit Compose identities")

    parents: dict[str, set[str]] = defaultdict(set)
    children: dict[str, set[str]] = defaultdict(set)
    for relation in inventory["relations"]:
        if relation["type"] != "hostedBy":
            continue
        child, parent = relation["source"], relation["target"]
        if child not in nodes or parent not in nodes or not relation.get("evidence"):
            raise ValueError("hostedBy relation missing endpoint or evidence")
        parents[child].add(parent)
        children[parent].add(child)

    # Reject cycles rather than turn a placement graph into outage propagation.
    degrees = {node: len(parents[node]) for node in nodes}
    ready = deque(node for node, degree in degrees.items() if not degree)
    count = 0
    while ready:
        node = ready.popleft()
        count += 1
        for child in children[node]:
            degrees[child] -= 1
            if degrees[child] == 0:
                ready.append(child)
    if count != len(nodes):
        raise ValueError("cycle in hostedBy graph")

    if not hosts or len(set(hosts.values())) != len(hosts):
        raise ValueError("each physical Resource must be explicitly bound once")
    result = {}
    unbound = {}
    for node, ref in sorted(hosts.items()):
        if node not in nodes or refs.get(ref) != "Resource" or parents[node] or (node in bindings and bindings[node] != ref):
            raise ValueError("host binding must name an existing terminal topology node and Resource")
        paths = {node: [node]}
        queue = deque([node])
        while queue:
            parent = queue.popleft()
            for child in sorted(children[parent]):
                if child not in paths:
                    paths[child] = [child, *paths[parent]]
                    queue.append(child)
        result[ref] = {bindings[child]: paths[child] for child in sorted(paths) if child in bindings and child != node}
        unbound[ref] = {child: paths[child] for child in sorted(paths) if child not in bindings and child != node}
    return result, unbound


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-dir", type=Path, default=ROOT / "catalog/generated")
    parser.add_argument(
        "--host", action="append", required=True, metavar="NODE=RESOURCE_REF",
        help="operator-reviewed terminal node and canonical Resource mapping; repeat for multiple hosts",
    )
    parser.add_argument("--list", action="store_true", help="print declared chains for exact Compose-bound service refs")
    args = parser.parse_args()
    hosts = {}
    try:
        for host in args.host:
            node, sep, ref = host.partition("=")
            if not sep or not node or not ref or node in hosts:
                raise ValueError("invalid or repeated --host")
            hosts[node] = ref
        catalog, crosswalk, inventory = (
            json.loads((args.catalog_dir / filename).read_text(encoding="utf-8"))
            for filename in ("entities.json", "identity-map.json", "operator-inventory.json")
        )
        placement, unbound = declared_placement(catalog, crosswalk, inventory, hosts)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        # Keep malformed provider/catalog values out of the diagnostic.
        print(f"placement=NOT_VERIFIED ({type(exc).__name__})", file=sys.stderr)
        return 1
    print("placement=DECLARED_ONLY runtime=NOT_RUN")
    print(f"catalog_revision={catalog['catalogRevision']}")
    mapped: set[str] = set()
    for ref, chains in sorted(placement.items()):
        mapped.update(chains)
        print(f"{ref} declared_compose_bindings={len(chains)} operational_nodes_without_compose_binding={len(unbound[ref])}")
        if args.list:
            for service, path in sorted(chains.items()):
                print(f"  {service}: {' -> '.join(path)}")
            for node, path in sorted(unbound[ref].items()):
                print(f"  UNBOUND {node}: {' -> '.join(path)}")
    all_bindings = set(inventory["identityBindings"].values())
    print(f"bound_services_reaching_selected_hosts={len(mapped)} of {len(all_bindings)}")
    print(f"catalog_entities_without_compose_binding={len(catalog['entities']) - len(all_bindings)}")
    print(f"multi_host_bound_services={sum(sum(ref in chains for chains in placement.values()) > 1 for ref in mapped)}")
    print("unmapped_or_multi_host_declarations_require_review=yes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
