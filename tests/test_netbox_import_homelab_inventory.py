"""Contrat hors ligne de l'import NetBox depuis le catalogue V2 (H18)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/netbox/import-homelab-inventory.py"
spec = importlib.util.spec_from_file_location("netbox_import", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def entity(name, kind, ip=None, state="active"):
    annotations = {"albandrieu.com/lan-address": ip} if ip else {}
    return {"kind": "Resource", "metadata": {"name": name, "annotations": annotations,
            "labels": {"albandrieu.com/operational-state": state}}, "spec": {"type": kind}}


CATALOG = {"catalogRevision": "sha256:x", "entities": [
    entity("truenas", "virtualization-platform", "172.17.0.24"),
    entity("fw", "firewall-router", "172.17.0.1", "disabled"),
    entity("vm1", "virtual-machine", "172.17.0.50"),
    entity("talos", "host-platform"),
    entity("docker", "service"),
    entity("box", "firewall-router"),
]}


def test_plan_maps_devices_vms_status_and_capacity():
    vms = [{"name": "vm1", "vcpus": 1, "cores": 4, "threads": 1, "memory": 6144}]
    data = mod.plan(CATALOG, vms)
    assert [(d["name"], d["role"], d["status"], d["ip"]) for d in data["devices"]] == [
        ("box", "firewall", "active", None), ("fw", "firewall", "offline", "172.17.0.1/24"),
        ("truenas", "nas", "active", "172.17.0.24/24")]
    assert data["vms"] == [{"name": "vm1", "status": "active", "ip": "172.17.0.50/24",
                            "entity_ref": "resource:default/vm1", "vcpus": 4, "memory_mib": 6144}]


def test_plan_without_capture_does_not_invent_capacity():
    assert "vcpus" not in mod.plan(CATALOG)["vms"][0]


def test_unknown_state_is_refused():
    bad = {"entities": [entity("truenas", "virtualization-platform", "172.17.0.24", "zombie")]}
    with pytest.raises(ValueError, match="inconnu"):
        mod.plan(bad)


def test_duplicate_names_are_refused():
    dup = {"entities": [entity("x", "virtualization-platform", "172.17.0.2"), entity("x", "virtual-machine")]}
    with pytest.raises(ValueError, match="double"):
        mod.plan(dup)


def test_check_mode_rolls_back_and_program_compiles():
    source = mod.program(mod.plan(CATALOG), apply=False)
    compile(source, "netbox-import", "exec")
    assert "APPLY = False" in source
    assert "transaction.set_rollback(True)" in source
    assert "Token" not in source


def test_upsert_accepts_a_field_named_model():
    # DeviceType a un champ « model » : il ne doit pas entrer en collision avec upsert.
    source = mod.DJANGO_PROGRAM.split("with transaction.atomic():")[0]
    calls = []

    class Manager:
        def get_or_create(self, **kw):
            calls.append(kw)
            return type("Obj", (), {"model": kw["defaults"]["model"]})(), True

    class DeviceType:
        objects = Manager()

    namespace = {"changes": []}
    exec("\n".join(line for line in source.splitlines() if not line.startswith(("from ", "import "))), namespace)
    namespace["upsert"](DeviceType, {"slug": "generic"}, model="generic")
    assert calls[0]["defaults"] == {"model": "generic"}


def test_catalog_without_any_lan_address_is_refused():
    with pytest.raises(ValueError):
        mod.plan({"entities": [entity("box", "firewall-router")]})


def test_program_releases_a_primary_ip_held_by_another_device():
    assert "holder.primary_ip4 = None" in mod.DJANGO_PROGRAM
