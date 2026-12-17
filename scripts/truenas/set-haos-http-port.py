#!/usr/bin/env python3
"""Fixe le port HTTP de Home Assistant OS (VM TrueNAS) via qemu-guest-agent (H19).

Exécuté en root sur TrueNAS (``sudo python3 set-haos-http-port.py``) :

- défaut (lecture seule) : affiche le port de ``.storage/http`` et celui du Supervisor ;
- ``--apply`` : sauvegarde ``.storage/http``, arrête Core, fixe ``server_port`` et
  ``ha core options --port``, redémarre Core.

Le Core doit être arrêté pendant l'édition, sinon il réécrit le fichier à l'arrêt.
Retour arrière : ``--port 80 --apply`` ou restauration de la sauvegarde ``http.bak-*``.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import time

SOCK = "qemu+unix:///system?socket=/run/truenas_libvirt/libvirt-sock"
STORAGE = "/mnt/data/supervisor/homeassistant/.storage/http"


class HaosError(RuntimeError):
    """Échec assaini."""


def guest(domain: str, *argv: str, timeout: int = 180) -> str:
    def agent(payload: dict) -> dict:
        out = subprocess.run(
            ["virsh", "-c", SOCK, "qemu-agent-command", domain, json.dumps(payload)],
            check=True, capture_output=True, text=True, timeout=60).stdout
        return json.loads(out)["return"]

    pid = agent({"execute": "guest-exec", "arguments": {
        "path": argv[0], "arg": list(argv[1:]), "capture-output": True}})["pid"]
    for _ in range(timeout):
        status = agent({"execute": "guest-exec-status", "arguments": {"pid": pid}})
        if status.get("exited"):
            break
        time.sleep(1)
    else:
        raise HaosError(f"commande invitée trop longue : {argv[0]}")
    out = base64.b64decode(status.get("out-data", "")).decode(errors="replace")
    if status.get("exitcode") != 0:
        err = base64.b64decode(status.get("err-data", "")).decode(errors="replace")
        raise HaosError(f"{' '.join(argv[:3])} : code {status.get('exitcode')} {err[:200]}")
    return out


def storage_port(domain: str) -> int:
    data = json.loads(guest(domain, "cat", STORAGE))
    return int(data["data"]["stable"].get("server_port", 8123))


def supervisor_port(domain: str) -> int:
    info = json.loads(guest(domain, "docker", "exec", "hassio_cli",
                            "ha", "core", "info", "--raw-json"))
    return int(info["data"]["port"])


def apply(domain: str, port: int) -> None:
    current = storage_port(domain)
    stamp = time.strftime("%Y%m%d%H%M%S", time.gmtime())
    guest(domain, "cp", "-p", STORAGE, f"{STORAGE}.bak-{stamp}")
    guest(domain, "docker", "exec", "hassio_cli", "ha", "core", "stop")
    # Remplacement ciblé de la seule clé server_port, le reste du JSON intact.
    guest(domain, "sed", "-i", "-E",
          rf's/"server_port": *{current}([,}}])/"server_port": {port}\1/', STORAGE)
    if storage_port(domain) != port:
        raise HaosError("server_port non modifié ; restaurer la sauvegarde avant de redémarrer")
    guest(domain, "docker", "exec", "hassio_cli", "ha", "core", "options", "--port", str(port))
    guest(domain, "docker", "exec", "hassio_cli", "ha", "core", "start", timeout=900)
    print(f"APPLIED: server_port {current} -> {port}, sauvegarde http.bak-{stamp}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--domain", default="5", help="id ou nom libvirt de la VM haos")
    parser.add_argument("--port", type=int, default=8123)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w-]+", args.domain) or not 1 <= args.port <= 65535:
        print("FAIL: domaine ou port invalide", file=sys.stderr)
        return 2
    try:
        if args.apply:
            apply(args.domain, args.port)
        print(f"STATE: storage={storage_port(args.domain)} "
              f"supervisor={supervisor_port(args.domain)} cible={args.port}")
    except (HaosError, subprocess.SubprocessError, KeyError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
