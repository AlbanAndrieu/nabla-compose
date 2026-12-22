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
    # Sans TSV privé, aucune MAC n'est inventée.
    assert data["vms"] == [{"name": "vm1", "status": "active", "ip": "172.17.0.50/24", "mac": None,
                            "entity_ref": "resource:default/vm1", "cluster": "truenas",
                            "vcpus": 4, "memory_mib": 6144}]


def test_vm_cluster_follows_its_hosted_by_relation():
    # taloswkws tourne sous libvirt sur la workstation, pas dans la grappe TrueNAS.
    ws = entity("talos-worker-ws", "virtual-machine", "172.17.0.53")
    ws["x-nabla"] = {"relations": [{"type": "partOf", "target": "kubernetes"},
                                   {"type": "hostedBy", "target": "workstation"}]}
    data = mod.plan({**CATALOG, "entities": CATALOG["entities"] + [ws]})
    assert {v["name"]: v["cluster"] for v in data["vms"]} == {
        "talos-worker-ws": "workstation", "vm1": "truenas"}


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


def test_mac_joined_by_ip_and_ambiguous_ip_dropped():
    macs = mod.macs_by_ip("name\tip\tmac\nfreenas\t172.17.0.24\tAA-BB-CC-00-00-01\n"
                          "br0\t172.17.0.24\taa:bb:cc:00:00:02\nvm\t172.17.0.50\t02:00:00:00:10:01\n")
    # Deux MAC administrées localement : aucun pont identifiable, IP écartée.
    assert macs == {"172.17.0.50": {"mac": "02:00:00:00:10:01"}}
    rows = {r["name"]: r for r in (lambda p: p["devices"] + p["vms"])(mod.plan(CATALOG, macs=macs))}
    assert rows["vm1"]["mac"] == "02:00:00:00:10:01"
    assert rows["truenas"]["mac"] is None
    assert "primary_mac_address" in mod.DJANGO_PROGRAM


def test_bridge_mac_carries_the_ip_and_physical_mac_becomes_a_member():
    macs = mod.macs_by_ip("name\tip\tmac\nfreenas\t172.17.0.24\t00:1b:21:00:00:01\n"
                          "br0\t172.17.0.24\t5e:00:00:00:00:02\n")
    assert macs == {"172.17.0.24": {"mac": "5e:00:00:00:00:02", "member_mac": "00:1b:21:00:00:01"}}
    truenas = next(r for r in mod.plan(CATALOG, macs=macs)["devices"] if r["name"] == "truenas")
    assert (truenas["mac"], truenas["member_mac"]) == ("5e:00:00:00:00:02", "00:1b:21:00:00:01")
    assert 'type="bridge"' in mod.DJANGO_PROGRAM and "bridge=iface" in mod.DJANGO_PROGRAM
    # Sans MAC, l'interface existante n'est pas réécrite (type pont préservé).
    assert 'None if row.get("mac") else Interface.objects.filter(device=dev, name="lan").first()' in mod.DJANGO_PROGRAM


def test_three_macs_on_one_ip_stay_ambiguous():
    macs = mod.macs_by_ip("name\tip\tmac\na\t172.17.0.24\t00:1b:21:00:00:01\n"
                          "b\t172.17.0.24\t5e:00:00:00:00:02\nc\t172.17.0.24\t00:1b:21:00:00:03\n")
    assert macs == {}


@pytest.mark.parametrize("text", ["ip\tmac\n", "name\tip\tmac\nx\t172.17.0.5\tnot-a-mac\n"])
def test_mac_tsv_refuses_bad_header_or_mac(text):
    with pytest.raises(ValueError):
        mod.macs_by_ip(text)


def test_program_releases_a_primary_ip_held_by_another_device():
    assert "holder.primary_ip4 = None" in mod.DJANGO_PROGRAM


def test_iot_objects_become_iot_devices():
    # Objets IoT entrés au catalogue le 22/12/2026 : appareils NetBox de rôle iot avec leur IP.
    data = mod.plan({"entities": [entity("truenas", "virtualization-platform", "172.17.0.24"),
                                  entity("link-somfy", "iot-gateway", "172.17.0.63"),
                                  entity("roborock", "iot-device", "172.17.0.45")]})
    roles = {d["name"]: (d["role"], d["ip"]) for d in data["devices"]}
    assert roles["link-somfy"] == ("iot", "172.17.0.63/24")
    assert roles["roborock"] == ("iot", "172.17.0.45/24")
