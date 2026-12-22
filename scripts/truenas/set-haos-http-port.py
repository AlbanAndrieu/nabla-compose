#!/usr/bin/env python3
"""Converge la config HTTP de Home Assistant OS (VM TrueNAS) via qemu-guest-agent (H19).

Exécuté en root sur TrueNAS (``sudo python3 set-haos-http-port.py``) :

- défaut (lecture seule, code 1 en cas d'écart) : affiche le port, le proxy inverse
  de ``.storage/http`` et le port du Supervisor ;
- ``--apply`` : si écart, sauvegarde ``.storage/http``, arrête Core, fixe
  ``server_port``, ``use_x_forwarded_for`` et ``trusted_proxies``, puis
  ``ha core options --port`` et redémarre Core.

Depuis HA 2026.8, la config ``http`` vit dans ``.storage/http`` (réglée dans l'UI) ;
un bloc ``http:`` de ``configuration.yaml`` n'est importé qu'une fois puis ignoré.
Le Core doit être arrêté pendant l'édition, sinon il réécrit le fichier à l'arrêt.
Retour arrière : restaurer la sauvegarde ``http.bak-*`` Core arrêté.
"""

from __future__ import annotations

import argparse
import base64
from ipaddress import ip_network
import json
import re
import subprocess
import sys
import time

SOCK = "qemu+unix:///system?socket=/run/truenas_libvirt/libvirt-sock"
STORAGE = "/mnt/data/supervisor/homeassistant/.storage/http"
# Hôte TrueNAS : cloudflared (tunnel ha.albandrieu.com) et Traefik, sortie NAT du pont Docker.
DEFAULT_PROXIES = ("172.17.0.24",)


class HaosError(RuntimeError):
    """Échec assaini."""


def guest(domain: str, *argv: str, timeout: int = 180, stdin: str | None = None) -> str:
    def agent(payload: dict) -> dict:
        out = subprocess.run(
            ["virsh", "-c", SOCK, "qemu-agent-command", domain, json.dumps(payload)],
            check=True, capture_output=True, text=True, timeout=60).stdout
        return json.loads(out)["return"]

    arguments = {"path": argv[0], "arg": list(argv[1:]), "capture-output": True}
    if stdin is not None:
        arguments["input-data"] = base64.b64encode(stdin.encode()).decode()
    pid = agent({"execute": "guest-exec", "arguments": arguments})["pid"]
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


def read_storage(domain: str) -> dict:
    return json.loads(guest(domain, "cat", STORAGE))


def wanted(port: int, proxies: list[str]) -> dict:
    return {"server_port": port, "use_x_forwarded_for": bool(proxies), "trusted_proxies": proxies}


def drift(doc: dict, target: dict) -> dict:
    """Clés de ``stable`` qui diffèrent de la cible ; refuse un ``pending`` non confirmé."""
    if doc["data"].get("pending") is not None:
        raise HaosError("config http en attente (pending) : la confirmer ou l'annuler dans l'UI")
    stable = doc["data"]["stable"]
    return {k: v for k, v in target.items() if stable.get(k) != v}


def supervisor_port(domain: str) -> int:
    info = json.loads(guest(domain, "docker", "exec", "hassio_cli",
                            "ha", "core", "info", "--raw-json"))
    return int(info["data"]["port"])


def apply(domain: str, port: int, proxies: list[str]) -> None:
    target = wanted(port, proxies)
    if not drift(read_storage(domain), target) and supervisor_port(domain) == port:
        print("UNCHANGED")
        return
    stamp = time.strftime("%Y%m%d%H%M%S", time.gmtime())
    guest(domain, "docker", "exec", "hassio_cli", "ha", "core", "stop")
    # Relu et sauvegardé Core arrêté : il réécrit le fichier en s'arrêtant.
    guest(domain, "cp", "-p", STORAGE, f"{STORAGE}.bak-{stamp}")
    doc = read_storage(domain)
    changes = drift(doc, target)
    doc["data"]["stable"].update(target)
    # Réécriture en place : garde le mode 0600 du fichier ; les autres clés sont intactes.
    guest(domain, "sh", "-c", 'cat > "$1"', "sh", STORAGE, stdin=json.dumps(doc, indent=2))
    if drift(read_storage(domain), target):
        raise HaosError(f"http non modifié ; restaurer http.bak-{stamp} avant de redémarrer")
    guest(domain, "docker", "exec", "hassio_cli", "ha", "core", "options", "--port", str(port))
    guest(domain, "docker", "exec", "hassio_cli", "ha", "core", "start", timeout=900)
    print(f"APPLIED: {sorted(changes)}, sauvegarde http.bak-{stamp}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--domain", default="5", help="id ou nom libvirt de la VM haos")
    parser.add_argument("--port", type=int, default=8123)
    parser.add_argument("--trusted-proxy", action="append", dest="proxies", metavar="IP|CIDR",
                        help=f"proxy inverse autorisé, répétable (défaut : {DEFAULT_PROXIES[0]})")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w-]+", args.domain) or not 1 <= args.port <= 65535:
        print("FAIL: domaine ou port invalide", file=sys.stderr)
        return 2
    try:
        # Même forme que HA (str(ip_network)) pour que la relecture soit idempotente.
        proxies = [str(ip_network(p)) for p in args.proxies or DEFAULT_PROXIES]
        if args.apply:
            apply(args.domain, args.port, proxies)
        doc = read_storage(args.domain)
        gaps = drift(doc, wanted(args.port, proxies))
        supervisor = supervisor_port(args.domain)
        print(f"STATE: storage={doc['data']['stable'].get('server_port')} supervisor={supervisor} "
              f"cible={args.port} proxies={','.join(proxies)} "
              f"ecarts={','.join(sorted(gaps)) or 'aucun'}")
    except (HaosError, subprocess.SubprocessError, KeyError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    return 0 if not gaps and supervisor == args.port else 1


if __name__ == "__main__":
    raise SystemExit(main())
