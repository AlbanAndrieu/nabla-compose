#!/usr/bin/env python3
"""Importe l'inventaire hôtes/VMs du catalogue V2 dans NetBox (H18).

Source canonique : catalog/generated/entities.json (Resources avec adresse LAN,
VMs TrueNAS). La capacité des VMs vient d'une capture `vm.query` (JSON) quand
elle est fournie, jamais recopiée dans le catalogue.

Exécution : le plan est calculé ici (pur, testé), puis un programme Django est
envoyé sur l'entrée standard de `manage.py shell` dans le conteneur NetBox,
via SSH. Aucun jeton API n'est créé ni lu. Idempotent (get_or_create, étiquette
`catalog-v2`). `--check` (défaut) exécute dans une transaction annulée et
affiche ce qui serait créé/modifié ; `--apply` valide.

    python3 scripts/netbox/import-homelab-inventory.py [--vm-query vms.json] [--apply]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTITIES = ROOT / "catalog/generated/entities.json"
LAN_PREFIX = 24
DEVICE_ROLES = {"virtualization-platform": "nas", "firewall-router": "firewall", "host": "workstation"}
STATUS = {"active": "active", "disabled": "offline", "planned": "planned", "retired": "decommissioning"}


def plan(entities: dict, vms: list[dict] | None = None) -> dict:
    """Projette les entités V2 en appareils et VMs NetBox (sans effet de bord)."""
    capacity = {}
    for vm in vms or []:
        capacity[vm["name"]] = {
            "vcpus": vm["vcpus"] * vm["cores"] * vm["threads"],
            "memory_mib": vm["memory"],
        }
    devices, machines = [], []
    for entity in entities["entities"]:
        meta, spec = entity.get("metadata", {}), entity.get("spec", {}) or {}
        name, kind = meta.get("name"), spec.get("type")
        ip = (meta.get("annotations") or {}).get("albandrieu.com/lan-address")
        state = (meta.get("labels") or {}).get("albandrieu.com/operational-state", "active")
        if state not in STATUS:
            raise ValueError(f"{name}: état opérationnel inconnu {state!r}")
        row = {
            "name": name,
            "status": STATUS[state],
            "ip": f"{ip}/{LAN_PREFIX}" if ip else None,
            "entity_ref": f"resource:default/{name}",
        }
        if kind == "virtual-machine":
            machines.append({**row, **capacity.get(name, {})})
        elif kind in DEVICE_ROLES:
            # Sans adresse vérifiée (Freebox, pfSense retiré) : appareil importé sans IP.
            devices.append({**row, "role": DEVICE_ROLES[kind]})
    if not any(d["ip"] for d in devices):
        raise ValueError("aucun appareil avec adresse LAN dans le catalogue")
    names = [r["name"] for r in devices + machines]
    if len(names) != len(set(names)):
        raise ValueError("nom en double entre appareils et VMs")
    return {
        "catalogRevision": entities.get("catalogRevision"),
        "devices": sorted(devices, key=lambda r: r["name"]),
        "vms": sorted(machines, key=lambda r: r["name"]),
    }


# Exécuté dans `manage.py shell` ; reçoit PLAN et APPLY en tête.
DJANGO_PROGRAM = r'''
from django.db import transaction
from django.contrib.contenttypes.models import ContentType
from dcim.models import Site, Manufacturer, DeviceType, DeviceRole, Device, Interface
from virtualization.models import ClusterType, Cluster, VirtualMachine, VMInterface
from ipam.models import IPAddress
from extras.models import Tag

changes = []

def upsert(cls, lookup, /, **values):
    # cls positionnel : DeviceType a un champ « model » qui entrerait en collision.
    obj, created = cls.objects.get_or_create(**lookup, defaults=values)
    dirty = [k for k, v in values.items() if getattr(obj, k) != v]
    for k in dirty:
        setattr(obj, k, values[k])
    if dirty:
        obj.full_clean(); obj.save()
    if created or dirty:
        changes.append(("create" if created else "update:" + ",".join(dirty), cls.__name__, str(obj)))
    return obj

def assign_ip(address, iface, owner):
    if not address:
        return
    ct = ContentType.objects.get_for_model(iface)
    # Adresse reprise par un autre équipement (pfSense → R7000, 20/12) : NetBox refuse de
    # réattribuer une IP principale, on la libère d'abord chez l'ancien porteur.
    previous = IPAddress.objects.filter(address=address).first()
    if previous and previous.assigned_object is not None and previous.assigned_object != iface:
        holder = previous.assigned_object.parent_object
        if holder.primary_ip4_id == previous.pk:
            holder.primary_ip4 = None; holder.save()
            changes.append(("update:primary_ip4=None", type(holder).__name__, str(holder)))
    ip = upsert(IPAddress, {"address": address}, assigned_object_type=ct, assigned_object_id=iface.pk,
                status="active", description=owner.description)
    ip.tags.add(tag)
    if owner.primary_ip4_id != ip.pk:
        owner.primary_ip4 = ip; owner.save(); changes.append(("update:primary_ip4", type(owner).__name__, str(owner)))

with transaction.atomic():
    tag = upsert(Tag, {"slug": "catalog-v2"}, name="catalog-v2", description="Importé du catalogue V2 nabla-compose")
    site = upsert(Site, {"slug": "homelab"}, name="homelab", status="active")
    maker = upsert(Manufacturer, {"slug": "generic"}, name="generic")
    dtype = upsert(DeviceType, {"slug": "generic"}, manufacturer=maker, model="generic")
    note = "catalogRevision " + str(PLAN["catalogRevision"])
    for row in PLAN["devices"]:
        role = upsert(DeviceRole, {"slug": row["role"]}, name=row["role"])
        dev = upsert(Device, {"name": row["name"], "site": site}, device_type=dtype, role=role,
                     status=row["status"], description=row["entity_ref"], comments=note)
        dev.tags.add(tag)
        assign_ip(row["ip"], upsert(Interface, {"device": dev, "name": "lan"}, type="other"), dev)
    ctype = upsert(ClusterType, {"slug": "truenas-vm"}, name="truenas-vm")
    cluster = upsert(Cluster, {"name": "truenas"}, type=ctype, scope=site, status="active")
    for row in PLAN["vms"]:
        values = {"cluster": cluster, "site": site, "status": row["status"],
                  "description": row["entity_ref"], "comments": note}
        if "vcpus" in row:
            values.update(vcpus=row["vcpus"], memory=row["memory_mib"])
        vm = upsert(VirtualMachine, {"name": row["name"]}, **values)
        vm.tags.add(tag)
        assign_ip(row["ip"], upsert(VMInterface, {"virtual_machine": vm, "name": "eth0"}), vm)
    for change in changes:
        print("CHANGE", *change)
    print("RESULT", "apply" if APPLY else "check", len(changes), "changement(s)")
    if not APPLY:
        transaction.set_rollback(True)
'''


def program(plan_data: dict, apply: bool) -> str:
    return f"PLAN = {json.dumps(plan_data)!r}\nimport json; PLAN = json.loads(PLAN)\nAPPLY = {apply!r}\n" + DJANGO_PROGRAM


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--vm-query", type=Path, help="capture JSON de midclt vm.query")
    parser.add_argument("--ssh", default="truenas")
    parser.add_argument("--container", default="netbox")
    parser.add_argument("--print-plan", action="store_true")
    args = parser.parse_args()
    vms = json.loads(args.vm_query.read_text()) if args.vm_query else None
    data = plan(json.loads(ENTITIES.read_text()), vms)
    if args.print_plan:
        print(json.dumps(data, indent=2))
        return 0
    command = ["ssh", "-o", "BatchMode=yes", args.ssh, "sudo", "-n", "docker", "exec", "-i", args.container,
               "/opt/netbox/venv/bin/python", "/opt/netbox/netbox/manage.py", "shell", "--no-imports"]
    result = subprocess.run(command, input=program(data, args.apply), text=True, capture_output=True, timeout=300)
    out = [line for line in result.stdout.splitlines() if line.startswith(("CHANGE", "RESULT"))]
    print("\n".join(out))
    if result.returncode != 0 or not any(line.startswith("RESULT") for line in out):
        print(result.stderr[-2000:], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
