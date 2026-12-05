#!/usr/bin/env python3
"""Fresh HAOS on TrueNAS 26/27: verified image, dedicated zvol, no old data import."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import lzma
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RELEASE = "18.4"
ASSET = f"haos_ova-{RELEASE}.qcow2.xz"
BASE = f"https://github.com/home-assistant/operating-system/releases/download/{RELEASE}"
SIGNER = (
    "https://github.com/home-assistant/operating-system/"
    f".github/workflows/build.yaml@refs/tags/{RELEASE}"
)
ISSUER = "https://token.actions.githubusercontent.com"
NAME = "haos"
POOL = "cpool"
ZVOL = f"{POOL}/haos-disk0"
DISK = f"/dev/zvol/{ZVOL}"
MARKER = "Nabla HAOS fresh install (H19)"
LEGACY = ("home-assistant", "homeassistant")
GIB = 1024**3
DISK_BYTES = 64 * GIB
MEMORY_MIB = 4096
RESERVE_MIB = 2048
# Never assign a radio by inference. Explicit VID:PID, verified unique.
USB_PATTERN = re.compile(r"[0-9a-f]{4}:[0-9a-f]{4}")


def run(*args: str, timeout: int = 120) -> str:
    """Bounded subprocess, no shell and no credential/log disclosure."""
    try:
        return subprocess.run(
            args, check=True, capture_output=True, text=True, timeout=timeout,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        # A timed-out job may still be running. Do not retry mutations.
        raise RuntimeError(f"{args[0]} {args[1]}: {type(exc).__name__}; inspect before retrying") from exc


def api(method: str, *args: object, job: bool = False, timeout: int = 120):
    command = ["midclt", "call"]
    if job:
        command.append("-j")
    try:
        result = run(*command, method, *(json.dumps(arg) for arg in args), timeout=timeout)
    except RuntimeError as exc:
        raise RuntimeError(f"{method}: request not confirmed; inspect middleware jobs and inventory") from exc
    result = result.strip()
    if not result:
        return None
    try:
        return json.loads(result)
    except ValueError:
        # midclt prints scalar string results unquoted (system.version) and job
        # (-j) results as Python repr (True/False/None) on stdout, progress on
        # stderr; neither is JSON.
        return {"True": True, "False": False, "None": None}.get(result, result)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def checksum_for_asset(content: str) -> str:
    matches = []
    for line in content.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(?:\./)?" + re.escape(ASSET), line)
        if match:
            matches.append(match.group(1).lower())
    require(len(matches) == 1, "signed SHA256SUMS must identify exactly one OVA asset")
    return matches[0]


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare_image(directory: Path) -> None:
    """Workstation only: authenticate upstream release, never install host tools."""
    require(shutil.which("cosign") is not None, "cosign is required on the workstation")
    require(shutil.which("curl") is not None, "curl is required")
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in ("SHA256SUMS", "SHA256SUMS.sigstore.json", ASSET):
        run("curl", "--fail", "--silent", "--show-error", "--location",
            "--proto", "=https", "--proto-redir", "=https", "--tlsv1.2",
            "--max-time", "1800", "--output", str(directory / name),
            f"{BASE}/{name}", timeout=1850)
    run("cosign", "verify-blob", "--bundle", str(directory / "SHA256SUMS.sigstore.json"),
        "--certificate-identity", SIGNER, "--certificate-oidc-issuer", ISSUER,
        str(directory / "SHA256SUMS"), timeout=180)
    expected = checksum_for_asset((directory / "SHA256SUMS").read_text())
    require(sha256(directory / ASSET) == expected, "HAOS image digest mismatch")
    print(f"VERIFIED image={directory / ASSET}\nsha256={expected}")


def objects(payload, label: str) -> list[dict]:
    require(isinstance(payload, list) and all(isinstance(row, dict) for row in payload),
            f"unexpected {label} inventory")
    return payload


def unique(rows: list[dict], field: str, value: str) -> dict | None:
    matches = [row for row in rows if row.get(field) == value]
    require(len(matches) <= 1, f"ambiguous {field}={value}")
    return matches[0] if matches else None


def vm_state(vm: dict) -> str:
    state = vm.get("status", {}).get("state")
    require(state in ("RUNNING", "STOPPED"), "HAOS VM state unsafe or unknown")
    return state


def vm_inventory() -> list[dict]:
    return objects(api("vm.query"), "VM")


def app_states() -> dict[str, str]:
    rows = objects(api("app.query"), "App")
    states = {}
    for name in LEGACY:
        row = unique(rows, "id", name)
        state = row.get("state") if row else "ABSENT"
        require(state in ("RUNNING", "STOPPED", "ABSENT"),
                f"legacy App {name} has unsafe state: {state}")
        states[name] = state
    return states


def dataset(name: str) -> dict | None:
    return unique(objects(api("pool.dataset.query", [["id", "=", name]]), "dataset"), "id", name)


def device_attrs(vm: dict) -> list[dict]:
    return [dev["attributes"] for dev in objects(vm.get("devices"), "VM device")]


def pair(attrs: dict) -> str:
    data = attrs.get("usb") or attrs
    a, b = data.get("vendor_id"), data.get("product_id")
    if not isinstance(a, str) or not isinstance(b, str):
        return ""
    return f"{a.lower().removeprefix('0x')}:{b.lower().removeprefix('0x')}"


def resolve_usb(selection: list[str], vms: list[dict], target: dict | None,
                *, check_available: bool = True) -> list[dict]:
    if not selection:
        return []
    choices = api("vm.device.usb_passthrough_choices")
    require(isinstance(choices, dict), "unexpected USB choices")
    selection = [item.lower() for item in selection]
    require(len(selection) == len(set(selection)), "duplicate USB selection")
    result = []
    for requested in selection:
        require(bool(USB_PATTERN.fullmatch(requested)), "USB selection must be VID:PID")
        matched = [(key, val) for key, val in choices.items()
                   if isinstance(val, dict) and pair(val.get("capability", {})) == requested]
        require(len(matched) == 1, f"USB {requested}: not present or ambiguous")
        key, val = matched[0]
        for vm in vms:
            if target and vm["id"] == target["id"]:
                continue
            require(not any(pair(attr) == requested or attr.get("device") == key
                            for attr in device_attrs(vm) if attr.get("dtype") == "USB"),
                    f"USB {requested} already assigned to another VM")
        if target and any(pair(attr) == requested or attr.get("device") == key
                          for attr in device_attrs(target) if attr.get("dtype") == "USB"):
            continue
        if check_available:
            require(val.get("available") is True, f"USB {requested} unavailable")
        vendor, product = requested.split(":")
        result.append({"dtype": "USB", "controller_type": "nec-xhci",
                       "usb": {"vendor_id": f"0x{vendor}", "product_id": f"0x{product}"}})
    return result


def zvol_comment(volume: dict) -> str | None:
    # 27 nests the dataset user comment under user_properties; 26 exposed it top-level.
    source = volume.get("user_properties") or {}
    comment = source.get("comments") or volume.get("comments") or {}
    return comment.get("parsed") if isinstance(comment, dict) else None


def verify_existing(vm: dict, bridge: str, volume: dict | None) -> None:
    require(vm.get("description") == MARKER, "existing HAOS VM is not owned by this deployment")
    require(volume is not None and volume.get("type") == "VOLUME",
            "existing HAOS VM disk missing")
    require(zvol_comment(volume) == MARKER
            and volume.get("volsize", {}).get("parsed") == DISK_BYTES, "HAOS zvol ownership/size drift")
    expected = {"memory": MEMORY_MIB, "vcpus": 1, "cores": 2, "threads": 1,
                "bootloader": "UEFI", "enable_secure_boot": False}
    require(all(vm.get(key) == value for key, value in expected.items()), "HAOS VM configuration drift")
    attrs = device_attrs(vm)
    disks = [a for a in attrs if a.get("dtype") in ("DISK", "RAW", "CDROM")]
    nics = [a for a in attrs if a.get("dtype") == "NIC"]
    require(len(disks) == 1 and disks[0].get("dtype") == "DISK"
            and disks[0].get("path") == DISK and disks[0].get("type") == "VIRTIO",
            "HAOS VM disk drift/incomplete import; no overwrite")
    require(len(nics) == 1 and nics[0].get("nic_attach") == bridge
            and nics[0].get("type") == "VIRTIO", "HAOS VM NIC drift")
    require(all(a.get("dtype") in ("DISK", "NIC", "USB") for a in attrs),
            "unexpected HAOS VM device")


def preflight(bridge: str, usb: list[str]):
    require(platform.machine() == "x86_64", "HAOS OVA requires x86-64")
    version = api("system.version")
    require(isinstance(version, str) and re.search(r"(?:^|-)2[67]\.0(?:\.|-)", version) is not None,
            "this deployment was written for TrueNAS 26.0/27.0; review API on other versions")
    interface = unique(objects(api("interface.query"), "interface"), "name", bridge)
    require(interface is not None and interface.get("type") == "BRIDGE",
            "existing LAN bridge required; no network modification")
    parent = dataset(POOL)
    require(parent is not None and parent.get("type") == "FILESYSTEM"
            and parent.get("locked") is False, "cpool unavailable or locked")
    vms = vm_inventory()
    vm = unique(vms, "name", NAME)
    volume = dataset(ZVOL)
    for other in vms:
        if vm and other["id"] == vm["id"]:
            continue
        require(not any(a.get("path") == DISK for a in device_attrs(other)),
                "HAOS disk appears attached to another VM")
    states = app_states()
    if vm:
        verify_existing(vm, bridge, volume)
        vm_state(vm)
    else:
        require(volume is None, "orphan/existing HAOS zvol: refuse to overwrite; review manually")
        require(shutil.disk_usage(f"/mnt/{POOL}").free >= DISK_BYTES + 8 * GIB,
                "need 64 GiB zvol plus 8 GiB staging/headroom on cpool")
    radios = resolve_usb(usb, vms, vm, check_available=False)
    require(not (vm and vm_state(vm) == "RUNNING" and radios),
            "new USB attachment requires HAOS stopped; use --park and retry")
    return vm, states, radios


def create_device(vid: int, attributes: dict, order: int) -> None:
    api("vm.device.create", {"vm": vid, "order": order, "attributes": attributes})


def fresh_vm(image: Path, expected: str, bridge: str) -> dict:
    require(image.is_file() and image.name == ASSET, f"image must be {ASSET}")
    require(bool(re.fullmatch(r"[a-f0-9]{64}", expected)), "verified SHA256 required")
    # Private staging under an existing pool. No paths to legacy HA data.
    tmp = Path(tempfile.mkdtemp(prefix="haos-import-", dir=f"/mnt/{POOL}"))
    importing = imported = False
    try:
        staged = tmp / ASSET
        shutil.copyfile(image, staged)
        require(sha256(staged) == expected, "HAOS digest mismatch; no middleware writes")
        qcow = staged.with_suffix("")
        with lzma.open(staged, "rb") as src, qcow.open("xb") as dst:
            total = 0
            while chunk := src.read(4 * 1024**2):
                total += len(chunk)
                require(total <= 8 * GIB, "unexpectedly large decompressed image")
                dst.write(chunk)
        size = api("vm.device.virtual_size", {"path": str(qcow)})
        require(type(size) is int and 0 < size <= DISK_BYTES, "invalid image virtual size")
        require(dataset(ZVOL) is None and unique(vm_inventory(), "name", NAME) is None,
                "HAOS target changed since preflight")
        api("pool.dataset.create", {"name": ZVOL, "type": "VOLUME", "volsize": DISK_BYTES,
                                    "volblocksize": "16K", "compression": "LZ4",
                                    "sparse": False, "comments": MARKER})
        # The only image import. Never call convert on a pre-existing zvol.
        importing = True
        require(api("vm.device.convert", {"source": str(qcow), "destination": DISK},
                    job=True, timeout=1800) is True, "image import not confirmed")
        imported = True
    finally:
        if not importing or imported:
            shutil.rmtree(tmp)
        else:
            print(f"WARN: private import staging retained at {tmp}; inspect conversion job before cleanup")
    vm = api("vm.create", {"name": NAME, "description": MARKER,
                           "memory": MEMORY_MIB, "vcpus": 1, "cores": 2, "threads": 1,
                           "cpu_mode": "HOST-PASSTHROUGH", "bootloader": "UEFI",
                           "enable_secure_boot": False, "ensure_display_device": False,
                           "autostart": False, "time": "UTC", "shutdown_timeout": 180,
                           "suspend_on_snapshot": True})
    vid = vm["id"]
    create_device(vid, {"dtype": "DISK", "path": DISK, "type": "VIRTIO"}, 1000)
    create_device(vid, {"dtype": "NIC", "nic_attach": bridge, "type": "VIRTIO"}, 1001)
    vm = unique(vm_inventory(), "name", NAME)
    require(vm is not None, "HAOS VM not confirmed")
    verify_existing(vm, bridge, dataset(ZVOL))
    return vm


def available_mib() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    raise RuntimeError("MemAvailable unavailable")


def observe_state(wanted: str) -> dict:
    for _ in range(12):
        vm = unique(vm_inventory(), "name", NAME)
        if vm is not None and vm_state(vm) == wanted:
            return vm
        time.sleep(5)
    raise RuntimeError(f"VM state not confirmed as {wanted}; inspect, do not force/retry")


def stop_legacy() -> None:
    for name, state in app_states().items():
        if state == "RUNNING":
            print(f"STOP legacy App {name}; keep all data", flush=True)
            api("app.stop", name, job=True, timeout=600)
    require(all(state in ("STOPPED", "ABSENT") for state in app_states().values()),
            "legacy Home Assistant still active; refuse HAOS start")


def apply(bridge: str, usb: list[str], image: Path | None, expected: str | None) -> None:
    vm, _, radios = preflight(bridge, usb)
    if vm is None:
        require(image is not None and expected is not None,
                "fresh deployment needs --image and verified --sha256 from --prepare-image")
        fresh_vm(image, expected, bridge)
    # Only stop legacy after the verified image and VM devices exist.
    stop_legacy()
    vm = unique(vm_inventory(), "name", NAME)
    require(vm is not None, "HAOS VM missing after legacy stop")
    verify_existing(vm, bridge, dataset(ZVOL))
    if vm_state(vm) == "STOPPED":
        # Re-read radio availability after legacy App releases its USB.
        radios = resolve_usb(usb, vm_inventory(), vm)
        for index, attributes in enumerate(radios, 1100 + len(device_attrs(vm))):
            create_device(vm["id"], attributes, index)
        require(available_mib() >= MEMORY_MIB + RESERVE_MIB,
                "insufficient available RAM (4 GiB VM + 2 GiB reserve); free resources and retry")
        require(all(state in ("STOPPED", "ABSENT") for state in app_states().values()),
                "legacy Home Assistant restarted; no HAOS start")
        api("vm.start", vm["id"], {"overcommit": False}, timeout=180)
        vm = observe_state("RUNNING")
    require(all(state in ("STOPPED", "ABSENT") for state in app_states().values()),
            "legacy App unexpectedly active")
    if vm.get("autostart") is not True:
        api("vm.update", vm["id"], {"autostart": True})
    current = observe_state("RUNNING")
    verify_existing(current, bridge, dataset(ZVOL))
    require(current.get("autostart") is True, "autostart not confirmed")
    print("DEPLOYED: HAOS VM RUNNING, autostart=true; guest/onboarding/USB NOT_VERIFIED")
    print("Onboard fresh at http://homeassistant.local:8123 or DHCP VM address; no restore.")


def park(bridge: str) -> None:
    vm, _, _ = preflight(bridge, [])
    require(vm is not None, "HAOS VM not found")
    if vm.get("autostart") is True:
        api("vm.update", vm["id"], {"autostart": False})
    if vm_state(vm) == "RUNNING":
        api("vm.stop", vm["id"], {"force": False, "force_after_timeout": False},
            job=True, timeout=240)
    result = observe_state("STOPPED")
    require(result.get("autostart") is False, "autostart not disabled")
    print("HAOS parked; no data deleted and no legacy App restarted")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="read-only preflight (default)")
    modes.add_argument("--apply", action="store_true", help="create/start the new HAOS VM")
    modes.add_argument("--park", action="store_true", help="gracefully stop HAOS and disable autostart")
    modes.add_argument("--prepare-image", type=Path, help="workstation: download and verify signed OVA into new directory")
    parser.add_argument("--bridge", default="br0", help="existing LAN bridge")
    parser.add_argument("--image", type=Path, help="verified compressed OVA copied to NAS")
    parser.add_argument("--sha256", help="digest output by --prepare-image, via trusted channel")
    parser.add_argument("--usb", action="append", default=[], metavar="VID:PID", help="explicit unique radio USB ID; repeatable")
    args = parser.parse_args()
    try:
        if args.prepare_image:
            prepare_image(args.prepare_image)
            return 0
        require(os.geteuid() == 0 and shutil.which("midclt") is not None,
                "run locally on TrueNAS as root")
        if args.apply or args.park:
            require(os.getenv("NABLA_RUNTIME_CHANGE_APPROVED") == "yes",
                    "set NABLA_RUNTIME_CHANGE_APPROVED=yes after reviewed --check")
        if args.apply or args.park:
            from operational_profile_state import legacy_mutation
            with legacy_mutation():
                # Serialize our own write operations; no lock creation in --check.
                fd = os.open("/run/lock/nabla-haos.lock",
                             os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "w") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if args.apply:
                        apply(args.bridge, args.usb, args.image, args.sha256)
                    else:
                        park(args.bridge)
        else:
            vm, states, radios = preflight(args.bridge, args.usb)
            print(f"HAOS: {vm_state(vm) if vm else 'ABSENT'}; legacy={states}; USB pending={len(radios)}")
            print(f"RAM available={available_mib()} MiB, target={MEMORY_MIB}, reserve={RESERVE_MIB}")
            if args.image or args.sha256:
                require(args.image is not None and args.sha256 is not None
                        and args.image.name == ASSET and sha256(args.image) == args.sha256,
                        "image/verified digest mismatch")
            print("PASS read-only preflight; guest and radios NOT_VERIFIED; writes=0")
        return 0
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        print(f"FAIL: {exc}; no automatic deletion/rollback. Review state before retrying.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
