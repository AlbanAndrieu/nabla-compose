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
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from nabla_ops.private_io import read_private_bytes  # noqa: E402

ENTITIES = ROOT / "catalog/generated/entities.json"
LAN_PREFIX = 24
DEVICE_ROLES = {"virtualization-platform": "nas", "firewall-router": "firewall", "host": "workstation",
                "iot-gateway": "iot", "iot-device": "iot"}
STATUS = {"active": "active", "disabled": "offline", "planned": "planned", "retired": "decommissioning"}


def is_local_mac(mac: str) -> bool:
    """Bit U/L du premier octet : MAC administrée localement (pont, interface virtuelle)."""
    return bool(int(mac[:2], 16) & 0x02)


def macs_by_ip(text: str) -> dict[str, dict[str, str]]:
    """Lit un TSV privé `name<TAB>ip<TAB>mac` (couples revus, PAIR_MATCH) et l'indexe par IP.

    Les MAC réelles restent hors du dépôt. Une IP à deux MAC dont une seule est administrée
    localement est un pont et sa carte membre (TrueNAS : br0 sur enp10s0, 21/12) : l'IP va à
    la MAC du pont, la MAC constructeur à l'interface membre. Tout autre cas reste ambigu et
    est écarté plutôt que tranché par le nom.
    """
    lines = text.splitlines()
    if not lines or lines[0] != "name\tip\tmac":
        raise ValueError("TSV MAC : en-tête name/ip/mac attendu")
    seen: dict[str, set[str]] = {}
    for line in lines[1:]:
        _, ip, mac = line.split("\t")
        if not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac := mac.lower().replace("-", ":")):
            raise ValueError(f"TSV MAC : MAC invalide pour {ip}")
        seen.setdefault(ip, set()).add(mac)
    result: dict[str, dict[str, str]] = {}
    for ip, found in seen.items():
        local = [m for m in found if is_local_mac(m)]
        if len(found) == 1:
            result[ip] = {"mac": next(iter(found))}
        elif len(found) == 2 and len(local) == 1:
            result[ip] = {"mac": local[0], "member_mac": next(iter(found - set(local)))}
    return result


def plan(entities: dict, vms: list[dict] | None = None, macs: dict[str, dict[str, str]] | None = None) -> dict:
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
            "mac": (macs or {}).get(ip, {}).get("mac") if ip else None,
            "entity_ref": f"resource:default/{name}",
        }
        if kind == "virtual-machine":
            # Grappe NetBox = hôte de la relation hostedBy (taloswkws : libvirt de la workstation).
            hosts = [r["target"] for r in (entity.get("x-nabla") or {}).get("relations", [])
                     if r.get("type") == "hostedBy"]
            machines.append({**row, "cluster": hosts[0] if hosts else "truenas", **capacity.get(name, {})})
        elif kind in DEVICE_ROLES:
            # Sans adresse vérifiée (Freebox, pfSense retiré) : appareil importé sans IP.
            member = (macs or {}).get(ip, {}).get("member_mac") if ip else None
            devices.append({**row, "role": DEVICE_ROLES[kind], **({"member_mac": member} if member else {})})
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
from dcim.models import Site, Manufacturer, DeviceType, DeviceRole, Device, Interface, MACAddress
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

def assign_mac(mac, iface):
    # NetBox ≥ 4.2 : la MAC est un objet MACAddress, désignée principale sur l'interface.
    if not mac:
        return
    ct = ContentType.objects.get_for_model(iface)
    obj = upsert(MACAddress, {"mac_address": mac}, assigned_object_type=ct, assigned_object_id=iface.pk)
    obj.tags.add(tag)
    if iface.primary_mac_address_id != obj.pk:
        iface.primary_mac_address = obj; iface.save(); changes.append(("update:primary_mac_address", type(iface).__name__, str(iface)))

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
        member_mac = row.get("member_mac")
        # Sans MAC fournie (pas de --mac-tsv), le type existant est conservé : un import
        # sans TSV ne doit pas défaire le pont posé par un import avec TSV.
        known = None if row.get("mac") else Interface.objects.filter(device=dev, name="lan").first()
        iface = known or upsert(Interface, {"device": dev, "name": "lan"}, type="bridge" if member_mac else "other")
        assign_ip(row["ip"], iface, dev)
        assign_mac(row.get("mac"), iface)
        if member_mac:
            # Carte physique membre du pont : porte la MAC constructeur, pas l'IP.
            member = upsert(Interface, {"device": dev, "name": "lan-member"}, type="other", bridge=iface)
            assign_mac(member_mac, member)
    clusters = {}
    for row in PLAN["vms"]:
        name = row["cluster"]
        if name not in clusters:
            ctype = upsert(ClusterType, {"slug": f"{name}-vm"}, name=f"{name}-vm")
            clusters[name] = upsert(Cluster, {"name": name}, type=ctype, scope=site, status="active")
        values = {"cluster": clusters[name], "site": site, "status": row["status"],
                  "description": row["entity_ref"], "comments": note}
        if "vcpus" in row:
            values.update(vcpus=row["vcpus"], memory=row["memory_mib"])
        vm = upsert(VirtualMachine, {"name": row["name"]}, **values)
        vm.tags.add(tag)
        iface = upsert(VMInterface, {"virtual_machine": vm, "name": "eth0"})
        assign_ip(row["ip"], iface, vm)
        assign_mac(row.get("mac"), iface)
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
    parser.add_argument("--mac-tsv", type=Path, help="TSV privé 0600 name/ip/mac des couples revus")
    parser.add_argument("--ssh", default="truenas")
    parser.add_argument("--container", default="netbox")
    parser.add_argument("--print-plan", action="store_true")
    args = parser.parse_args()
    vms = json.loads(args.vm_query.read_text()) if args.vm_query else None
    macs = macs_by_ip(read_private_bytes(args.mac_tsv, 64 * 1024).decode("utf-8")) if args.mac_tsv else None
    data = plan(json.loads(ENTITIES.read_text()), vms, macs)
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
