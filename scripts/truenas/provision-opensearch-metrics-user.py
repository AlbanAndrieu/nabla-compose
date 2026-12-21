#!/usr/bin/env python3
"""Compte de supervision en lecture seule pour l'OpenSearch d'OpenRAG.

Décision du propriétaire (21/12/2026) : opensearch-exporter lit OpenSearch avec un
compte dédié `nabla-metrics`, jamais avec `admin`. Le script crée le rôle minimal,
l'utilisateur et le mapping (`--apply`), puis prouve le moindre privilège :
lecture des métriques autorisée, recherche et API de sécurité refusées.

Usage sur TrueNAS (root, secrets matérialisés depuis Vaultwarden) :
  sudo python3 scripts/truenas/provision-opensearch-metrics-user.py --check
  sudo python3 scripts/truenas/provision-opensearch-metrics-user.py --apply

Aucune valeur secrète n'est affichée ni passée en argument de commande.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import ssl
import stat
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

USER = "nabla-metrics"
ROLE = "nabla_metrics_readonly"
# Ce que lit elasticsearch-exporter avec --es.all --es.indices : santé et stats
# cluster/nœuds, stats d'index et alias. Aucune action de données ni d'écriture.
ROLE_BODY = {
    "description": "Read-only metrics for opensearch-exporter (nabla-compose)",
    "cluster_permissions": ["cluster_monitor"],
    "index_permissions": [
        {
            "index_patterns": ["*"],
            "allowed_actions": ["indices_monitor", "indices:admin/aliases/get"],
        }
    ],
}
# Le mot de passe admin vit aujourd'hui dans .env (constat du 21/12) ; .env.secrets est la cible.
ADMIN_ENVS = (
    Path("/mnt/cpool/secrets/runtime/opensearch/.env.secrets"),
    Path("/mnt/cpool/secrets/runtime/opensearch/.env"),
)
METRICS_ENV = Path("/mnt/cpool/secrets/runtime/opensearch-exporter/.env.secrets")
SAFE_MODES = {0o600, 0o400, 0o640}

Request = Callable[[str, str, tuple[str, str], dict | None], int]


def read_secret(path: Path, key: str, *, require_root_owner: bool = True) -> str:
    """Lit une seule clé non vide d'un fichier privé ; l'erreur ne cite jamais la valeur."""
    try:
        info = path.lstat()
    except OSError:
        raise ValueError(f"{path} absent") from None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"{path} n'est pas un fichier régulier")
    if stat.S_IMODE(info.st_mode) not in SAFE_MODES or (require_root_owner and info.st_uid != 0):
        raise ValueError(f"{path} : propriétaire ou mode non sûr (attendu root, 0600/0400/0640)")
    values = [
        line.split("=", 1)[1].strip().strip('"').strip("'")
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.split("=", 1)[0].strip() == key and "=" in line
    ]
    if len(values) != 1 or not values[0]:
        raise ValueError(f"{key} absente, vide ou dupliquée dans {path}")
    return values[0]


def first_present(paths: tuple[Path, ...]) -> Path:
    """Premier fichier existant ; read_secret contrôle ensuite propriétaire et mode."""
    for path in paths:
        if path.exists() or path.is_symlink():
            return path
    raise ValueError("aucun fichier secret OpenSearch admin dans " + ", ".join(map(str, paths)))


def http_request(base_url: str, *, verify_tls: bool) -> Request:
    context = ssl.create_default_context()
    if not verify_tls:
        # shortcut: certificat auto-signé de l'instance locale ; n'accepter que 127.0.0.1.
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    def send(method: str, path: str, auth: tuple[str, str], body: dict | None) -> int:
        token = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base_url + path, data=data, method=method)
        req.add_header("Authorization", "Basic " + token)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=15, context=context) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            return exc.code

    return send


def provision(request: Request, admin: tuple[str, str], metrics: tuple[str, str], *, apply: bool) -> list[str]:
    """Renvoie la liste des écarts ; vide = compte présent et moindre privilège prouvé."""
    api = "/_plugins/_security/api"
    if apply:
        for path, body in (
            (f"{api}/roles/{ROLE}", ROLE_BODY),
            (f"{api}/internalusers/{USER}", {"password": metrics[1], "description": "opensearch-exporter"}),
            (f"{api}/rolesmapping/{ROLE}", {"users": [USER]}),
        ):
            status = request("PUT", path, admin, body)
            if status not in (200, 201):
                return [f"PUT {path} -> HTTP {status}"]
            print(f"APPLIED {path.removeprefix(api)} HTTP {status}")
    problems = []
    for path in (f"{api}/roles/{ROLE}", f"{api}/internalusers/{USER}", f"{api}/rolesmapping/{ROLE}"):
        status = request("GET", path, admin, None)
        print(f"ADMIN GET {path.removeprefix(api)} HTTP {status}")
        if status != 200:
            problems.append(f"{path.removeprefix(api)} absent (HTTP {status})")
    # Preuves sous l'identité de l'exporter : positives puis négatives, sans mutation.
    for method, path, expected in (
        ("GET", "/_cluster/health", 200),
        ("GET", "/_nodes/stats", 200),
        ("GET", "/_all/_stats", 200),
        ("GET", "/_search?size=0", 403),
        ("GET", f"{api}/internalusers", 403),
    ):
        status = request(method, path, metrics, None)
        print(f"METRICS {method} {path} HTTP {status} (attendu {expected})")
        if status != expected:
            problems.append(f"{method} {path} -> HTTP {status}, attendu {expected}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="lecture seule (défaut)")
    mode.add_argument("--apply", action="store_true", help="crée ou met à jour rôle, utilisateur et mapping")
    parser.add_argument("--url", default="https://127.0.0.1:9200")
    args = parser.parse_args(argv)
    if args.url != "https://127.0.0.1:9200":
        print("BLOCKED: seule l'instance locale https://127.0.0.1:9200 est prise en charge", file=sys.stderr)
        return 2
    if os.geteuid() != 0:
        print("BLOCKED: lancer en root sur TrueNAS pour lire les secrets runtime", file=sys.stderr)
        return 2
    try:
        admin = ("admin", read_secret(first_present(ADMIN_ENVS), "OPENSEARCH_PASSWORD"))
        metrics = (USER, read_secret(METRICS_ENV, "ES_PASSWORD"))
    except ValueError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2
    problems = provision(http_request(args.url, verify_tls=False), admin, metrics, apply=args.apply)
    for problem in problems:
        print(f"FAIL: {problem}")
    print("RESULT=" + ("PASS" if not problems else "FAIL"))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
